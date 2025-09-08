import os
import yaml
import datetime
from typing import Dict, Any, Optional
from pathlib import Path
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class LLMProviderConfig(BaseModel):
    """LLM提供商配置"""
    base_url: str
    default_model: str
    max_tokens: int = 4096
    temperature: float = 0.3
    timeout: int = 60


class SecurityConfig(BaseModel):
    """安全配置"""
    allowed_hash_types: list[str] = Field(default_factory=lambda: ["md5", "sha1", "sha256", "sha512", "ntlm"])
    max_password_length: int = 16
    min_password_length: int = 1
    max_concurrent_sessions: int = 5
    max_session_duration: int = 7200  # seconds
    max_keyspace_size: int = 1000000000


class AgentConfig(BaseModel):
    """Agent配置"""
    max_iterations: int = 10
    timeout_per_iteration: int = 300
    retry_attempts: int = 3
    reasoning_depth: str = "detailed"


class AppSettings(BaseSettings):
    """应用设置"""
    
    # LLM配置
    default_llm_provider: str = "deepseek"
    deepseek_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    
    # Hashcat配置
    hashcat_path: str = "hashcat"
    
    # Web配置
    web_host: str = "0.0.0.0"
    web_port: int = 5000
    web_debug: bool = False
    
    # 日志配置
    log_level: str = "INFO"
    log_file: str = "logs/ai_agent.log"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


class ConfigManager:
    """配置管理器"""
    
    def __init__(self, config_dir: str = "config"):
        self.config_dir = Path(config_dir)
        self.app_settings = AppSettings()
        self._ai_config = None
    
    @property
    def ai_config(self) -> Dict[str, Any]:
        """获取AI配置"""
        if self._ai_config is None:
            self._load_ai_config()
        return self._ai_config
    
    def _load_ai_config(self):
        """加载AI配置文件"""
        config_file = self.config_dir / "ai_config.yaml"
        
        if config_file.exists():
            with open(config_file, 'r', encoding='utf-8') as f:
                self._ai_config = yaml.safe_load(f)
        else:
            # 使用默认配置
            self._ai_config = self._get_default_ai_config()
    
    def _get_default_ai_config(self) -> Dict[str, Any]:
        """获取默认AI配置"""
        return {
            "llm": {
                "default_provider": "deepseek",
                "providers": {
                    "deepseek": {
                        "base_url": "https://api.deepseek.com",
                        "default_model": "deepseek-chat",
                        "max_tokens": 4096,
                        "temperature": 0.3,
                        "timeout": 60
                    },
                    "openai": {
                        "base_url": "https://api.openai.com/v1", 
                        "default_model": "gpt-4-1106-preview",
                        "max_tokens": 4096,
                        "temperature": 0.3,
                        "timeout": 60
                    },
                    "anthropic": {
                        "base_url": "https://api.anthropic.com",
                        "default_model": "claude-3-sonnet-20240229",
                        "max_tokens": 4096,
                        "temperature": 0.3,
                        "timeout": 60
                    }
                }
            },
            "agents": {
                "cracking_agent": {
                    "max_iterations": 10,
                    "timeout_per_iteration": 300,
                    "retry_attempts": 3,
                    "reasoning_depth": "detailed"
                }
            },
            "security": {
                "allowed_hash_types": ["md5", "sha1", "sha256", "sha512", "ntlm", "bcrypt"],
                "max_password_length": 16,
                "min_password_length": 1,
                "max_concurrent_sessions": 5,
                "max_session_duration": 7200,
                "max_keyspace_size": 1000000000
            },
            "tools": {
                "hashcat": {
                    "path": "hashcat",
                    "timeout": 3600,
                    "temp_dir": "/tmp/hashcat_agent"
                }
            }
        }
    
    def get_llm_config(self, provider: str) -> LLMProviderConfig:
        """获取LLM提供商配置"""
        providers = self.ai_config.get("llm", {}).get("providers", {})
        config = providers.get(provider, {})
        
        if not config:
            raise ValueError(f"Unsupported LLM provider: {provider}")
        
        return LLMProviderConfig(**config)
    
    def get_security_config(self) -> SecurityConfig:
        """获取安全配置"""
        security_config = self.ai_config.get("security", {})
        return SecurityConfig(**security_config)
    
    def get_agent_config(self) -> AgentConfig:
        """获取Agent配置"""
        agent_config = self.ai_config.get("agents", {}).get("cracking_agent", {})
        return AgentConfig(**agent_config)
    
    def get_api_key(self, provider: str) -> Optional[str]:
        """获取API密钥"""
        if provider == "deepseek":
            return self.app_settings.deepseek_api_key
        elif provider == "openai":
            return self.app_settings.openai_api_key
        elif provider == "anthropic":
            return self.app_settings.anthropic_api_key
        else:
            return None
    
    def validate_hash_type(self, hash_type: str) -> bool:
        """验证哈希类型是否支持"""
        security_config = self.get_security_config()
        return hash_type.lower() in security_config.allowed_hash_types
    
    def validate_password_length(self, length: int) -> bool:
        """验证密码长度是否在允许范围内"""
        security_config = self.get_security_config()
        return security_config.min_password_length <= length <= security_config.max_password_length
    
    def save_api_config(self, provider: str, api_key: str, model: Optional[str] = None):
        """保存API配置到本地文件"""
        config_file = self.config_dir / "user_config.yaml"
        
        # 确保目录存在
        self.config_dir.mkdir(parents=True, exist_ok=True)
        
        # 加载现有配置
        user_config = {}
        if config_file.exists():
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    user_config = yaml.safe_load(f) or {}
            except Exception:
                user_config = {}
        
        # 更新配置
        if 'api_keys' not in user_config:
            user_config['api_keys'] = {}
        
        user_config['api_keys'][provider] = {
            'api_key': api_key,
            'model': model,
            'last_updated': datetime.datetime.now().isoformat()
        }
        
        # 保存配置
        try:
            with open(config_file, 'w', encoding='utf-8') as f:
                yaml.dump(user_config, f, default_flow_style=False, allow_unicode=True)
        except Exception as e:
            raise RuntimeError(f"Failed to save configuration: {e}")
    
    def load_saved_api_config(self) -> Dict[str, Dict[str, str]]:
        """加载保存的API配置"""
        config_file = self.config_dir / "user_config.yaml"
        
        if not config_file.exists():
            return {}
        
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                user_config = yaml.safe_load(f) or {}
                return user_config.get('api_keys', {})
        except Exception:
            return {}
    
    def get_saved_api_key(self, provider: str) -> Optional[Dict[str, str]]:
        """获取保存的API密钥和模型配置"""
        saved_config = self.load_saved_api_config()
        return saved_config.get(provider)


# 全局配置实例
config_manager = ConfigManager()