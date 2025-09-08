import asyncio
import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Any
from loguru import logger
from pydantic import BaseModel

from ..llm.llm_client import BaseLLMClient, LLMClientFactory, LLMProvider
from ..tools.hashcat_tools import create_hashcat_tools


def serialize_for_json(obj):
    """递归地将对象转换为JSON可序列化的格式"""
    if hasattr(obj, 'model_dump'):  # Pydantic models
        return obj.model_dump()
    elif isinstance(obj, dict):
        return {k: serialize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [serialize_for_json(item) for item in obj]
    elif isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    else:
        return str(obj)  # Convert other types to string


class CrackingSession(BaseModel):
    """破解会话模型"""
    session_id: str
    hash_value: str
    start_time: datetime
    status: str = "active"  # active, completed, failed
    result: Optional[str] = None
    attempts: List[Dict[str, Any]] = []
    ai_reasoning: List[str] = []


class IntelligentCrackingAgent:
    """智能密码破解Agent - 使用LLM进行决策"""
    
    def __init__(
        self,
        llm_provider: LLMProvider = LLMProvider.DEEPSEEK,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        hashcat_path: str = "hashcat"
    ):
        # 初始化LLM客户端
        self.llm_client = LLMClientFactory.create_client(
            provider=llm_provider,
            api_key=api_key,
            model=model
        )
        
        # 注册hashcat工具
        hashcat_tools = create_hashcat_tools(hashcat_path)
        self.llm_client.register_tools(hashcat_tools)
        
        # 系统提示词
        self.system_prompt = self._create_system_prompt()
        
        # 活动会话
        self.active_sessions: Dict[str, CrackingSession] = {}
        
        logger.info(f"Intelligent Cracking Agent initialized with {llm_provider.value}")
    
    def _create_system_prompt(self) -> str:
        """创建系统提示词"""
        return """你是一个专业的密码破解专家Agent，具有以下能力：

🎯 **核心任务**：
- 分析哈希值并制定最优破解策略
- 智能选择攻击方法和参数
- 根据结果动态调整策略
- 优化破解效率和成功率

🔧 **可用工具**：
- analyze_hash: 分析哈希类型和特征
- run_dictionary_attack: 执行字典攻击
- run_bruteforce_attack: 执行暴力破解
- run_mask_attack: 执行掩码攻击
- get_hashcat_keyspace: 计算密钥空间
- get_hashcat_info: 获取hashcat信息

📋 **决策流程**：
1. 首先分析哈希值确定类型和特征
2. 根据哈希特征选择初始策略
3. 从最高效的方法开始(通常是字典攻击)
4. 根据结果调整参数或切换策略
5. 记录推理过程和决策依据

💡 **策略原则**：
- 效率优先：优先使用成功率高、耗时短的方法
- 渐进式：从简单到复杂逐步尝试
- 智能推断：根据哈希特征推测可能的密码模式
- 资源优化：考虑计算资源和时间限制

🔒 **安全限制**：
- 仅用于合法授权的破解任务
- 不协助恶意攻击或非法活动
- 遵循密码复杂度和长度限制

在每次决策时，请说明你的推理过程，包括：
- 选择该策略的原因
- 预期成功率和耗时估计
- 下一步计划

现在开始密码破解任务。"""
    
    async def start_cracking_session(
        self,
        hash_value: str,
        session_id: Optional[str] = None,
        context: Optional[str] = None
    ) -> str:
        """
        启动智能破解会话
        
        Args:
            hash_value: 目标哈希值
            session_id: 会话ID (可选，自动生成)
            context: 额外上下文信息 (可选)
            
        Returns:
            str: 会话ID
        """
        if not session_id:
            session_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{hash_value[:8]}"
        
        # 创建会话
        session = CrackingSession(
            session_id=session_id,
            hash_value=hash_value,
            start_time=datetime.now()
        )
        
        self.active_sessions[session_id] = session
        
        logger.info(f"Started cracking session {session_id} for hash {hash_value[:16]}...")
        
        # 启动异步破解流程
        asyncio.create_task(self._run_cracking_workflow(session, context))
        
        return session_id
    
    async def _run_cracking_workflow(
        self,
        session: CrackingSession,
        context: Optional[str] = None
    ):
        """运行智能破解工作流"""
        try:
            # 构建初始消息
            initial_message = self._build_initial_message(session.hash_value, context)
            messages = [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": initial_message}
            ]
            
            max_iterations = 10  # 最大迭代次数
            iteration = 0
            
            while iteration < max_iterations and session.status == "active":
                iteration += 1
                logger.info(f"Session {session.session_id} - Iteration {iteration}")
                
                try:
                    # 调用LLM获取决策
                    response = await self.llm_client.call(messages, temperature=0.3)
                    
                    # 记录AI推理
                    if response.content:
                        session.ai_reasoning.append(f"Iteration {iteration}: {response.content}")
                        logger.info(f"AI Reasoning: {response.content}")
                    
                    # 执行函数调用
                    if response.function_calls:
                        results = await self.llm_client.execute_function_calls(response.function_calls)
                        
                        # 处理结果
                        for result in results:
                            session.attempts.append({
                                "iteration": iteration,
                                "function": result["function_name"],
                                "success": result["success"],
                                "result": result.get("result"),
                                "error": result.get("error"),
                                "timestamp": datetime.now().isoformat()
                            })
                            
                            # 检查是否破解成功
                            if result["success"] and result.get("result"):
                                cracking_result = result["result"]
                                if isinstance(cracking_result, dict) and cracking_result.get("success"):
                                    # 破解成功！
                                    session.result = cracking_result.get("plaintext")
                                    session.status = "completed"
                                    logger.success(f"Hash cracked! Password: {session.result}")
                                    return
                        
                        # 将结果添加到对话中
                        messages.append({"role": "assistant", "content": response.content})
                        messages.append({
                            "role": "user",
                            "content": f"工具执行结果: {json.dumps(serialize_for_json(results), ensure_ascii=False, indent=2)}\n\n请分析结果并决定下一步行动。"
                        })
                        
                    else:
                        # 没有函数调用，可能是总结或需要更多信息
                        messages.append({"role": "assistant", "content": response.content})
                        
                        # 如果AI表示完成或失败，结束会话
                        if any(keyword in response.content.lower() 
                              for keyword in ["完成", "失败", "无法破解", "结束", "finished", "failed"]):
                            session.status = "failed"
                            break
                    
                    # 避免过于频繁的调用
                    await asyncio.sleep(1)
                    
                except Exception as e:
                    logger.error(f"Error in iteration {iteration}: {e}")
                    session.attempts.append({
                        "iteration": iteration,
                        "error": str(e),
                        "timestamp": datetime.now().isoformat()
                    })
                    break
            
            # 如果达到最大迭代次数仍未成功
            if session.status == "active":
                session.status = "failed"
                session.ai_reasoning.append("达到最大迭代次数，停止破解尝试")
            
        except Exception as e:
            logger.error(f"Cracking workflow failed: {e}")
            session.status = "failed"
        
        finally:
            logger.info(f"Session {session.session_id} completed with status: {session.status}")
    
    def _build_initial_message(self, hash_value: str, context: Optional[str] = None) -> str:
        """构建初始消息"""
        message = f"""请帮我破解以下哈希值：
        
🎯 **目标哈希**: {hash_value}

📝 **任务要求**：
1. 首先分析哈希值的类型和特征
2. 制定合适的破解策略
3. 按优先级执行不同的攻击方法
4. 根据结果调整策略直到成功或确定无法破解

"""
        
        if context:
            message += f"""
🔍 **额外上下文**: {context}
"""
        
        message += """
请开始分析并执行破解任务。记住要说明你的决策思路！"""
        
        return message
    
    async def get_session_status(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取会话状态"""
        if session_id not in self.active_sessions:
            return None
        
        session = self.active_sessions[session_id]
        
        return {
            "session_id": session.session_id,
            "hash_value": session.hash_value,
            "status": session.status,
            "start_time": session.start_time.isoformat(),
            "result": session.result,
            "attempts_count": len(session.attempts),
            "ai_reasoning": session.ai_reasoning[-3:],  # 最近3条推理
            "latest_attempt": session.attempts[-1] if session.attempts else None
        }
    
    async def list_active_sessions(self) -> List[Dict[str, Any]]:
        """列出所有活动会话"""
        sessions = []
        for session_id, session in self.active_sessions.items():
            sessions.append({
                "session_id": session_id,
                "hash_value": session.hash_value[:16] + "...",
                "status": session.status,
                "start_time": session.start_time.isoformat(),
                "attempts_count": len(session.attempts),
                "has_result": session.result is not None
            })
        return sessions
    
    async def stop_session(self, session_id: str) -> bool:
        """停止破解会话"""
        if session_id in self.active_sessions:
            session = self.active_sessions[session_id]
            if session.status == "active":
                session.status = "stopped"
                logger.info(f"Stopped cracking session {session_id}")
                return True
        return False
    
    async def get_session_details(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取会话详细信息"""
        if session_id not in self.active_sessions:
            return None
        
        session = self.active_sessions[session_id]
        
        return {
            "session_id": session.session_id,
            "hash_value": session.hash_value,
            "status": session.status,
            "start_time": session.start_time.isoformat(),
            "result": session.result,
            "attempts": session.attempts,
            "ai_reasoning": session.ai_reasoning
        }


class PasswordExpertAgent:
    """密码分析专家Agent"""
    
    def __init__(self, llm_client: BaseLLMClient):
        self.llm_client = llm_client
        self.expert_prompt = """你是一个密码安全专家，具有以下专业能力：

🧠 **专业领域**：
- 密码模式识别和分析
- 哈希算法特征识别
- 密码破解策略制定
- 安全性评估

📊 **分析能力**：
- 根据哈希特征推断可能的密码模式
- 评估不同攻击方法的成功概率
- 推荐最优的字符集和长度范围
- 分析密码复杂度和强度

💡 **知识库**：
- 常见密码模式 (数字、字母、混合)
- 弱密码特征和常见错误
- 行业标准和最佳实践
- 不同哈希算法的特点

请基于你的专业知识回答问题和提供建议。"""
    
    async def analyze_password_patterns(self, hash_value: str, context: str = "") -> Dict[str, Any]:
        """分析密码可能的模式"""
        messages = [
            {"role": "system", "content": self.expert_prompt},
            {"role": "user", "content": f"""请分析哈希值 {hash_value} 可能对应的密码模式。
            
上下文信息: {context}

请提供：
1. 哈希类型判断
2. 可能的密码模式 (纯数字、字母数字、包含特殊字符等)
3. 推荐的破解策略优先级
4. 预估的破解难度和时间
5. 建议的字符集和长度范围"""}
        ]
        
        response = await self.llm_client.call(messages, temperature=0.3)
        
        return {
            "analysis": response.content,
            "timestamp": datetime.now().isoformat()
        }


# 使用示例
async def main():
    """主函数示例"""
    # 设置API密钥
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        logger.error("请设置DEEPSEEK_API_KEY环境变量")
        return
    
    # 创建智能破解Agent
    agent = IntelligentCrackingAgent(
        llm_provider=LLMProvider.DEEPSEEK,
        api_key=api_key,
        hashcat_path="hashcat"
    )
    
    # 示例哈希值 (MD5 of "password123")
    test_hash = "482c811da5d5b4bc6d497ffa98491e38"
    
    # 启动破解会话
    session_id = await agent.start_cracking_session(
        hash_value=test_hash,
        context="这可能是一个简单的密码，包含常见单词和数字"
    )
    
    print(f"Started cracking session: {session_id}")
    
    # 监控进度
    for _ in range(60):  # 最多等待60秒
        await asyncio.sleep(1)
        status = await agent.get_session_status(session_id)
        if status:
            print(f"Status: {status['status']}")
            if status['status'] in ['completed', 'failed']:
                if status['result']:
                    print(f"Password found: {status['result']}")
                else:
                    print("Password not found")
                break


if __name__ == "__main__":
    asyncio.run(main())