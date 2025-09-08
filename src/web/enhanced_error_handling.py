"""
增强的错误处理和验证模块
"""

import functools
import traceback
from typing import Any, Dict, Optional, Callable
from flask import jsonify, request
from loguru import logger

from src.utils.exceptions import (
    AIHashCatException, 
    LLMConfigurationError, 
    LLMAPIError,
    HashcatError, 
    HashAnalysisError, 
    SessionError,
    ValidationError, 
    SecurityError
)


def handle_api_errors(f: Callable) -> Callable:
    """API错误处理装饰器"""
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except ValidationError as e:
            logger.warning(f"验证错误: {str(e)}")
            return jsonify({
                'success': False,
                'error': f'输入验证失败: {str(e)}',
                'error_type': 'validation'
            }), 400
        except SecurityError as e:
            logger.error(f"安全错误: {str(e)}")
            return jsonify({
                'success': False,
                'error': f'安全限制: {str(e)}',
                'error_type': 'security'
            }), 403
        except LLMConfigurationError as e:
            logger.error(f"LLM配置错误: {str(e)}")
            return jsonify({
                'success': False,
                'error': f'AI配置错误: {str(e)}',
                'error_type': 'llm_config'
            }), 400
        except LLMAPIError as e:
            logger.error(f"LLM API错误: {str(e)}")
            return jsonify({
                'success': False,
                'error': f'AI服务错误: {str(e)}',
                'error_type': 'llm_api'
            }), 502
        except HashcatError as e:
            logger.error(f"Hashcat错误: {str(e)}")
            return jsonify({
                'success': False,
                'error': f'密码破解工具错误: {str(e)}',
                'error_type': 'hashcat'
            }), 500
        except HashAnalysisError as e:
            logger.error(f"哈希分析错误: {str(e)}")
            return jsonify({
                'success': False,
                'error': f'哈希分析失败: {str(e)}',
                'error_type': 'hash_analysis'
            }), 400
        except SessionError as e:
            logger.error(f"会话错误: {str(e)}")
            return jsonify({
                'success': False,
                'error': f'会话处理错误: {str(e)}',
                'error_type': 'session'
            }), 500
        except AIHashCatException as e:
            logger.error(f"系统错误: {str(e)}")
            return jsonify({
                'success': False,
                'error': f'系统内部错误: {str(e)}',
                'error_type': 'system'
            }), 500
        except Exception as e:
            logger.error(f"未预期的错误: {str(e)}\n{traceback.format_exc()}")
            return jsonify({
                'success': False,
                'error': '服务器内部错误，请稍后重试',
                'error_type': 'internal'
            }), 500
    
    return decorated_function


class InputValidator:
    """输入验证工具类"""
    
    @staticmethod
    def validate_hash_value(hash_value: str) -> str:
        """验证哈希值格式"""
        if not hash_value:
            raise ValidationError("哈希值不能为空")
        
        hash_value = hash_value.strip().lower()
        
        # 检查是否只包含十六进制字符
        if not all(c in '0123456789abcdef' for c in hash_value):
            raise ValidationError("哈希值只能包含十六进制字符(0-9, a-f)")
        
        # 检查长度是否合理
        valid_lengths = [32, 40, 56, 64, 96, 128]  # MD5, SHA1, SHA224, SHA256, SHA384, SHA512等
        if len(hash_value) not in valid_lengths:
            raise ValidationError(f"哈希值长度不正确，当前长度: {len(hash_value)}，支持的长度: {valid_lengths}")
        
        return hash_value
    
    @staticmethod
    def validate_api_key(api_key: str) -> str:
        """验证API密钥格式"""
        if not api_key:
            raise ValidationError("API密钥不能为空")
        
        api_key = api_key.strip()
        
        if len(api_key) < 10:
            raise ValidationError("API密钥长度过短")
        
        if len(api_key) > 200:
            raise ValidationError("API密钥长度过长")
        
        return api_key
    
    @staticmethod
    def validate_provider(provider: str) -> str:
        """验证LLM提供商"""
        if not provider:
            raise ValidationError("AI提供商不能为空")
        
        valid_providers = ['deepseek', 'openai', 'anthropic', 'local']
        if provider not in valid_providers:
            raise ValidationError(f"不支持的AI提供商: {provider}，支持的提供商: {valid_providers}")
        
        return provider
    
    @staticmethod
    def validate_model_name(model_name: Optional[str]) -> Optional[str]:
        """验证模型名称"""
        if not model_name:
            return None
        
        model_name = model_name.strip()
        
        if len(model_name) > 100:
            raise ValidationError("模型名称过长")
        
        # 检查是否包含不安全字符
        unsafe_chars = ['<', '>', '"', "'", '&', '\n', '\r', '\t']
        if any(char in model_name for char in unsafe_chars):
            raise ValidationError("模型名称包含不安全字符")
        
        return model_name
    
    @staticmethod
    def validate_context(context: Optional[str]) -> Optional[str]:
        """验证上下文信息"""
        if not context:
            return None
        
        context = context.strip()
        
        if len(context) > 500:
            raise ValidationError("上下文信息过长，最多500字符")
        
        return context
    
    @staticmethod
    def validate_session_id(session_id: str) -> str:
        """验证会话ID格式"""
        if not session_id:
            raise ValidationError("会话ID不能为空")
        
        # UUID格式验证
        import re
        uuid_pattern = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.IGNORECASE)
        if not uuid_pattern.match(session_id):
            raise ValidationError("会话ID格式不正确")
        
        return session_id


class SecurityChecker:
    """安全检查工具类"""
    
    @staticmethod
    def check_rate_limit(client_ip: str) -> bool:
        """检查请求频率限制（简化版本）"""
        # 这里应该实现真正的频率限制逻辑
        # 例如使用Redis存储请求计数
        return True
    
    @staticmethod
    def validate_request_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """验证请求数据安全性"""
        if not isinstance(data, dict):
            raise SecurityError("请求数据格式错误")
        
        # 检查数据大小
        import sys
        data_size = sys.getsizeof(str(data))
        if data_size > 10000:  # 10KB限制
            raise SecurityError("请求数据过大")
        
        # 检查是否包含潜在的恶意内容
        dangerous_patterns = ['<script', 'javascript:', 'eval(', 'exec(']
        data_str = str(data).lower()
        
        for pattern in dangerous_patterns:
            if pattern in data_str:
                raise SecurityError(f"请求包含潜在的恶意内容: {pattern}")
        
        return data
    
    @staticmethod
    def log_security_event(event_type: str, details: str, client_ip: Optional[str] = None):
        """记录安全事件"""
        client_ip = client_ip or request.remote_addr if request else 'unknown'
        logger.warning(f"安全事件 [{event_type}] 来自 {client_ip}: {details}")


def validate_json_input(*required_fields):
    """JSON输入验证装饰器"""
    def decorator(f: Callable) -> Callable:
        @functools.wraps(f)
        def decorated_function(*args, **kwargs):
            if not request.is_json:
                raise ValidationError("请求必须是JSON格式")
            
            data = request.get_json()
            if not data:
                raise ValidationError("请求体不能为空")
            
            # 安全检查
            SecurityChecker.validate_request_data(data)
            
            # 检查必需字段
            for field in required_fields:
                if field not in data or data[field] is None:
                    raise ValidationError(f"缺少必需字段: {field}")
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def log_request_response(f: Callable) -> Callable:
    """请求响应日志装饰器"""
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        client_ip = request.remote_addr
        method = request.method
        path = request.path
        
        logger.info(f"请求 [{method}] {path} 来自 {client_ip}")
        
        try:
            response = f(*args, **kwargs)
            logger.info(f"响应 [{method}] {path} - 成功")
            return response
        except Exception as e:
            logger.error(f"响应 [{method}] {path} - 错误: {str(e)}")
            raise
    
    return decorated_function