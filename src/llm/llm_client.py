import os
import json
import asyncio
from typing import List, Dict, Any, Optional, Callable
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
import openai
import anthropic
import requests
from loguru import logger
from pydantic import BaseModel


class LLMProvider(Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    DEEPSEEK = "deepseek"
    LOCAL = "local"


@dataclass
class FunctionCall:
    name: str
    arguments: Dict[str, Any]


@dataclass
class LLMResponse:
    content: str
    function_calls: List[FunctionCall]
    usage: Dict[str, Any]
    model: str


class ToolFunction(BaseModel):
    """定义可供LLM调用的工具函数"""
    name: str
    description: str
    parameters: Dict[str, Any]
    function: Callable


class BaseLLMClient(ABC):
    """LLM客户端基类"""
    
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model
        self.tools: Dict[str, ToolFunction] = {}
    
    def register_tool(self, tool: ToolFunction):
        """注册工具函数"""
        self.tools[tool.name] = tool
        logger.info(f"Registered tool: {tool.name}")
    
    def register_tools(self, tools: List[ToolFunction]):
        """批量注册工具函数"""
        for tool in tools:
            self.register_tool(tool)
    
    @abstractmethod
    async def call(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> LLMResponse:
        """调用LLM"""
        pass
    
    async def execute_function_calls(self, function_calls: List[FunctionCall]) -> List[Dict[str, Any]]:
        """执行函数调用"""
        results = []
        
        for func_call in function_calls:
            if func_call.name not in self.tools:
                logger.error(f"Unknown function: {func_call.name}")
                results.append({
                    "function_name": func_call.name,
                    "success": False,
                    "error": f"Unknown function: {func_call.name}"
                })
                continue
            
            try:
                tool = self.tools[func_call.name]
                result = await tool.function(**func_call.arguments)
                results.append({
                    "function_name": func_call.name,
                    "success": True,
                    "result": result
                })
                logger.info(f"Executed function {func_call.name} successfully")
                
            except Exception as e:
                logger.error(f"Error executing function {func_call.name}: {e}")
                results.append({
                    "function_name": func_call.name,
                    "success": False,
                    "error": str(e)
                })
        
        return results
    
    async def generate_response(self, prompt: str, messages: List[Dict[str, str]] = None) -> str:
        """生成响应（便捷方法）"""
        if messages is None:
            messages = []
        
        # 添加用户消息
        messages.append({"role": "user", "content": prompt})
        
        # 调用LLM
        response = await self.call(messages)
        
        # 返回内容
        return response.content


class OpenAIClient(BaseLLMClient):
    """OpenAI GPT客户端"""
    
    def __init__(self, api_key: str, model: str = "gpt-4-1106-preview"):
        super().__init__(api_key, model)
        self.client = openai.AsyncOpenAI(api_key=api_key)
    
    async def call(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> LLMResponse:
        try:
            # 构建工具定义
            tools = []
            for tool_name, tool in self.tools.items():
                tools.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters
                    }
                })
            
            kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature
            }
            
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"
            
            response = await self.client.chat.completions.create(**kwargs)
            
            # 解析响应
            message = response.choices[0].message
            content = message.content or ""
            
            function_calls = []
            if message.tool_calls:
                for tool_call in message.tool_calls:
                    function_calls.append(FunctionCall(
                        name=tool_call.function.name,
                        arguments=json.loads(tool_call.function.arguments)
                    ))
            
            return LLMResponse(
                content=content,
                function_calls=function_calls,
                usage=response.usage.model_dump() if response.usage else {},
                model=response.model
            )
            
        except Exception as e:
            logger.error(f"OpenAI API call failed: {e}")
            raise


class AnthropicClient(BaseLLMClient):
    """Anthropic Claude客户端"""
    
    def __init__(self, api_key: str, model: str = "claude-3-sonnet-20240229"):
        super().__init__(api_key, model)
        self.client = anthropic.AsyncAnthropic(api_key=api_key)
    
    async def call(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> LLMResponse:
        try:
            # 构建工具定义
            tools = []
            for tool_name, tool in self.tools.items():
                tools.append({
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.parameters
                })
            
            kwargs = {
                "model": self.model,
                "max_tokens": 4096,
                "temperature": temperature,
                "messages": messages
            }
            
            if tools:
                kwargs["tools"] = tools
            
            response = await self.client.messages.create(**kwargs)
            
            # 解析响应
            content = ""
            function_calls = []
            
            for content_block in response.content:
                if content_block.type == "text":
                    content += content_block.text
                elif content_block.type == "tool_use":
                    function_calls.append(FunctionCall(
                        name=content_block.name,
                        arguments=content_block.input
                    ))
            
            return LLMResponse(
                content=content,
                function_calls=function_calls,
                usage=response.usage.model_dump() if hasattr(response, 'usage') else {},
                model=response.model
            )
            
        except Exception as e:
            logger.error(f"Anthropic API call failed: {e}")
            raise


class DeepSeekClient(BaseLLMClient):
    """DeepSeek客户端"""
    
    def __init__(self, api_key: str, model: str = "deepseek-chat", base_url: str = "https://api.deepseek.com"):
        super().__init__(api_key, model)
        
        # Create a custom HTTP client that explicitly ignores proxies
        import httpx
        
        # Create transport that ignores proxy settings
        transport = httpx.AsyncHTTPTransport(proxy=None)
        http_client = httpx.AsyncClient(transport=transport)
        
        # Create OpenAI client with the custom HTTP client
        self.client = openai.AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            http_client=http_client
        )
    
    async def call(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> LLMResponse:
        try:
            # 构建工具定义
            tools = []
            for tool_name, tool in self.tools.items():
                tools.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters
                    }
                })
            
            kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature
            }
            
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"
            
            response = await self.client.chat.completions.create(**kwargs)
            
            # 解析响应
            message = response.choices[0].message
            content = message.content or ""
            
            function_calls = []
            if message.tool_calls:
                for tool_call in message.tool_calls:
                    function_calls.append(FunctionCall(
                        name=tool_call.function.name,
                        arguments=json.loads(tool_call.function.arguments)
                    ))
            
            return LLMResponse(
                content=content,
                function_calls=function_calls,
                usage=response.usage.model_dump() if response.usage else {},
                model=response.model
            )
            
        except Exception as e:
            logger.error(f"DeepSeek API call failed: {e}")
            raise


class LocalLLMClient(BaseLLMClient):
    """本地LLM客户端 (如Ollama)"""
    
    def __init__(self, model: str = "llama2", base_url: str = "http://localhost:11434"):
        super().__init__("", model)
        self.base_url = base_url.rstrip('/')
    
    async def call(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> LLMResponse:
        try:
            # 简单的本地调用实现
            prompt = "\n".join([f"{msg['role']}: {msg['content']}" for msg in messages])
            
            # 添加工具说明
            if self.tools:
                tool_descriptions = "\n\nAvailable tools:\n"
                for tool_name, tool in self.tools.items():
                    tool_descriptions += f"- {tool.name}: {tool.description}\n"
                prompt += tool_descriptions
            
            async with asyncio.timeout(60):  # 60秒超时
                response = requests.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": temperature
                        }
                    }
                )
            
            if response.status_code == 200:
                result = response.json()
                content = result.get("response", "")
                
                # 简单的函数调用解析 (需要根据具体模型调整)
                function_calls = self._parse_function_calls(content)
                
                return LLMResponse(
                    content=content,
                    function_calls=function_calls,
                    usage={"total_tokens": len(content.split())},
                    model=self.model
                )
            else:
                raise Exception(f"Local LLM request failed: {response.status_code}")
                
        except Exception as e:
            logger.error(f"Local LLM call failed: {e}")
            raise
    
    def _parse_function_calls(self, content: str) -> List[FunctionCall]:
        """简单的函数调用解析"""
        function_calls = []
        # 这里可以实现更复杂的解析逻辑
        # 例如查找特定的模式如 FUNCTION_CALL: function_name(args)
        return function_calls


class LLMClientFactory:
    """LLM客户端工厂"""
    
    @staticmethod
    def create_client(
        provider: LLMProvider,
        api_key: str = None,
        model: str = None,
        base_url: str = None
    ) -> BaseLLMClient:
        """创建LLM客户端"""
        
        if provider == LLMProvider.OPENAI:
            api_key = api_key or os.getenv("OPENAI_API_KEY")
            model = model or "gpt-4-1106-preview"
            if not api_key:
                raise ValueError("OpenAI API key is required")
            return OpenAIClient(api_key, model)
        
        elif provider == LLMProvider.ANTHROPIC:
            api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
            model = model or "claude-3-sonnet-20240229"
            if not api_key:
                raise ValueError("Anthropic API key is required")
            return AnthropicClient(api_key, model)
        
        elif provider == LLMProvider.DEEPSEEK:
            api_key = api_key or os.getenv("DEEPSEEK_API_KEY")
            model = model or "deepseek-chat"
            base_url = base_url or "https://api.deepseek.com"
            if not api_key:
                raise ValueError("DeepSeek API key is required")
            return DeepSeekClient(api_key, model, base_url)
        
        elif provider == LLMProvider.LOCAL:
            model = model or "llama2"
            base_url = base_url or "http://localhost:11434"
            return LocalLLMClient(model, base_url)
        
        else:
            raise ValueError(f"Unsupported LLM provider: {provider}")


# 使用示例
async def example_usage():
    # 创建DeepSeek客户端
    client = LLMClientFactory.create_client(
        LLMProvider.DEEPSEEK,
        api_key="your-deepseek-api-key"
    )
    
    # 注册工具函数
    def sample_tool(param1: str, param2: int) -> str:
        return f"Processed {param1} with value {param2}"
    
    tool = ToolFunction(
        name="sample_tool",
        description="A sample tool function",
        parameters={
            "type": "object",
            "properties": {
                "param1": {"type": "string", "description": "String parameter"},
                "param2": {"type": "integer", "description": "Integer parameter"}
            },
            "required": ["param1", "param2"]
        },
        function=sample_tool
    )
    
    client.register_tool(tool)
    
    # 调用LLM
    messages = [
        {"role": "user", "content": "Please call the sample_tool with param1='test' and param2=42"}
    ]
    
    response = await client.call(messages)
    
    # 执行函数调用
    if response.function_calls:
        results = await client.execute_function_calls(response.function_calls)
        print("Function call results:", results)
    
    print("LLM response:", response.content)


if __name__ == "__main__":
    asyncio.run(example_usage())