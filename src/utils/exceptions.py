"""
自定义异常类
"""


class AIHashCatException(Exception):
    """基础异常类"""
    pass


class LLMConfigurationError(AIHashCatException):
    """LLM配置错误"""
    pass


class LLMAPIError(AIHashCatException):
    """LLM API调用错误"""
    pass


class HashcatError(AIHashCatException):
    """Hashcat执行错误"""
    pass


class HashAnalysisError(AIHashCatException):
    """哈希分析错误"""
    pass


class SessionError(AIHashCatException):
    """会话错误"""
    pass


class ValidationError(AIHashCatException):
    """验证错误"""
    pass


class SecurityError(AIHashCatException):
    """安全限制错误"""
    pass