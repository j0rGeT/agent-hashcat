"""
AI HashCat Agent 系统 Web 应用
增强版本 - 包含完整的错误处理和验证
"""

import os
import uuid
import asyncio
import re
from datetime import datetime
from typing import Dict, Any, Optional, List

from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from flask_socketio import SocketIO, emit
from loguru import logger

from src.utils.config import config_manager
from src.llm.llm_client import LLMClientFactory, LLMProvider
from src.agents.cracking_agent import IntelligentCrackingAgent
from src.tools.hashcat_tools import HashcatTools
from src.utils.exceptions import AIHashCatException, LLMAPIError, HashAnalysisError, LLMConfigurationError, \
    SecurityError, SessionError
from src.web.enhanced_error_handling import (
    handle_api_errors, 
    InputValidator, 
    SecurityChecker,
    validate_json_input,
    log_request_response
)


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


def extract_password_from_ai_reasoning(ai_reasoning):
    """从AI推理过程中提取可能的密码"""
    from loguru import logger
    
    if not ai_reasoning or not isinstance(ai_reasoning, list):
        logger.warning("AI推理数据为空或格式不正确")
        return None
    
    logger.info(f"开始从AI推理中提取密码，共{len(ai_reasoning)}条推理记录")
    
    # 常见的密码表述模式 - 更宽泛的匹配
    password_patterns = [
        r'密码是[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'password[\s:：]*is[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'破解结果[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'found[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'原始密码[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'明文密码[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'plaintext[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'原文[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'结果[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'答案[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        # 添加更多可能的模式
        r'猜测.*密码.*是[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'可能.*密码[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'cracked[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        r'decoded[\s:：]*["\']?([^\s"\'\\n\\r]{1,50})["\']?',
        # 匹配 hash:password 格式
        r'[a-f0-9]{16,}[\s:：]+([^\s"\'\\n\\r]{1,50})',
        # 匹配引号中的内容（当包含成功指标时）
        r'["\']([a-zA-Z0-9]{3,20})["\']',
        # 简单的单词匹配（在包含成功指标的行中）
        r'(?:成功|破解|found|success).*?[\s:：]([a-zA-Z0-9]{3,20})(?:\s|$|\.)',
    ]
    
    # 从最新的推理步骤开始检查
    for i, reasoning in enumerate(reversed(ai_reasoning)):
        if not isinstance(reasoning, str):
            logger.debug(f"推理记录[{len(ai_reasoning)-1-i}]不是字符串，跳过: {type(reasoning)}")
            continue
        
        logger.debug(f"推理记录[{len(ai_reasoning)-1-i}]: {reasoning[:200]}...")
        reasoning_lower = reasoning.lower()
        
        # 检查是否包含成功的表述
        success_indicators = ['成功', '破解', 'success', 'cracked', 'found', '找到', '密码是', 'password is', 'plaintext', '明文', '原文']
        found_indicator = None
        for indicator in success_indicators:
            if indicator in reasoning_lower:
                found_indicator = indicator
                break
        
        if found_indicator:
            logger.info(f"在推理记录[{len(ai_reasoning)-1-i}]中发现成功指标: {found_indicator}")
            
            # 尝试提取密码
            for j, pattern in enumerate(password_patterns):
                try:
                    matches = re.findall(pattern, reasoning, re.IGNORECASE | re.MULTILINE)
                    if matches:
                        logger.debug(f"模式[{j}]匹配成功: {pattern} -> {matches}")
                        for match in matches:
                            password = match.strip()
                            # 验证密码合理性（长度、字符等）
                            if 1 <= len(password) <= 50 and password.lower() not in ['', 'none', 'null', 'unknown', 'password', '密码']:
                                logger.success(f"成功提取密码: '{password}' (使用模式[{j}])")
                                return password
                            else:
                                logger.debug(f"密码'{password}'未通过验证: 长度={len(password)}")
                except Exception as e:
                    logger.error(f"正则匹配模式[{j}]出错: {e}")
        else:
            logger.debug(f"推理记录[{len(ai_reasoning)-1-i}]中未发现成功指标")
    
    logger.warning("未能从AI推理中提取到有效密码")
    
    return None


class AIHashCatWebApp:
    """AI HashCat Web 应用主类"""
    
    def __init__(self):
        self.app = Flask(__name__, template_folder='../../web/templates', static_folder='../../web/static')
        self.app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
        
        # 启用CORS
        CORS(self.app, origins=["http://localhost:*", "http://127.0.0.1:*"])
        
        # 初始化SocketIO
        self.socketio = SocketIO(self.app, cors_allowed_origins="*", async_mode='threading')
        
        # 应用状态
        self.llm_client = None
        self.hashcat_tools = None
        self.cracking_agent = None
        self.active_sessions: Dict[str, Dict] = {}
        
        # 设置路由和事件处理器
        self.setup_routes()
        self.setup_socket_events()
        
        logger.info("AI HashCat Web应用初始化完成")
    
    def setup_routes(self):
        """设置Web路由"""
        
        @self.app.route('/')
        def index():
            """主页"""
            return render_template('ai_index.html')
        
        @self.app.route('/api/config', methods=['POST'])
        @handle_api_errors
        @validate_json_input('provider', 'api_key')
        @log_request_response
        def configure_ai():
            """配置AI服务"""
            data = request.get_json()
            
            # 验证输入
            provider_str = InputValidator.validate_provider(data['provider'])
            api_key = InputValidator.validate_api_key(data['api_key'])
            model_name = InputValidator.validate_model_name(data.get('model'))
            
            # 将字符串转换为LLMProvider枚举
            provider = LLMProvider(provider_str)
            
            # 检查安全限制
            if not SecurityChecker.check_rate_limit(request.remote_addr):
                SecurityChecker.log_security_event('rate_limit_exceeded', f'AI配置请求过频繁', request.remote_addr)
                raise SecurityError('请求过于频繁，请稍后再试')
            
            try:

                # 创建LLM客户端
                self.llm_client = LLMClientFactory.create_client(
                    provider=provider,
                    api_key=api_key,
                    model=model_name
                )

                
                # 测试连接
                test_response = asyncio.run(self.llm_client.generate_response("测试连接", []))
                if not test_response:
                    raise LLMAPIError("AI服务连接测试失败")
                
                # 初始化工具和代理
                self.hashcat_tools = HashcatTools()
                # 使用已配置的LLM客户端信息创建破解代理
                self.cracking_agent = IntelligentCrackingAgent(
                    llm_provider=provider,
                    api_key=api_key,
                    model=model_name
                )
                
                # 保存配置到本地
                try:
                    config_manager.save_api_config(
                        provider=provider.value,
                        api_key=api_key,
                        model=model_name
                    )
                    logger.info("API配置已保存到本地")
                except Exception as e:
                    logger.warning(f"保存配置失败: {e}")
                
                logger.info(f"AI配置成功 - 提供商: {provider}, 模型: {model_name or '默认'}")
                
                return jsonify({
                    'success': True,
                    'message': 'AI配置成功并已保存',
                    'provider': provider.value,  # 使用枚举的值而不是枚举对象
                    'model': model_name or '默认模型'
                })
                
            except Exception as e:
                logger.error(f"AI配置失败: {str(e)}")
                raise LLMConfigurationError(f"AI配置失败: {str(e)}")
        
        @self.app.route('/api/config', methods=['GET'])
        @handle_api_errors
        @log_request_response
        def get_saved_config():
            """获取保存的配置"""
            try:
                saved_config = config_manager.load_saved_api_config()
                
                # 隐藏API密钥的敏感部分
                safe_config = {}
                for provider, config in saved_config.items():
                    if 'api_key' in config and config['api_key']:
                        # 只显示前4位和后4位，中间用*替代
                        key = config['api_key']
                        if len(key) > 8:
                            masked_key = key[:4] + '*' * (len(key) - 8) + key[-4:]
                        else:
                            masked_key = '*' * len(key)
                        
                        safe_config[provider] = {
                            'has_api_key': True,
                            'api_key_preview': masked_key,
                            'model': config.get('model'),
                            'last_updated': config.get('last_updated')
                        }
                    else:
                        safe_config[provider] = {
                            'has_api_key': False,
                            'api_key_preview': None,
                            'model': config.get('model'),
                            'last_updated': config.get('last_updated')
                        }
                
                return jsonify({
                    'success': True,
                    'saved_configs': safe_config
                })
            except Exception as e:
                logger.error(f"获取保存配置失败: {e}")
                return jsonify({
                    'success': False,
                    'saved_configs': {}
                })
        
        @self.app.route('/api/config/load', methods=['POST'])
        @handle_api_errors
        @log_request_response
        def load_saved_config():
            """使用保存的配置"""
            data = request.get_json()
            provider = data.get('provider')
            
            if not provider:
                raise ValidationError("Missing provider")
            
            # 获取保存的配置
            saved_config = config_manager.get_saved_api_key(provider)
            if not saved_config or not saved_config.get('api_key'):
                raise ValidationError(f"No saved configuration for provider: {provider}")
            
            try:
                # 转换提供商名称到枚举
                provider_enum = LLMProvider(provider)
                api_key = saved_config['api_key']
                model_name = saved_config.get('model')

                # 创建LLM客户端
                self.llm_client = LLMClientFactory.create_client(
                    provider=provider_enum,
                    api_key=api_key,
                    model=model_name
                )
                
                # 测试连接
                test_response = asyncio.run(self.llm_client.generate_response("测试连接", []))
                if not test_response:
                    raise LLMAPIError("AI服务连接测试失败")
                
                # 初始化工具和代理
                self.hashcat_tools = HashcatTools()
                self.cracking_agent = IntelligentCrackingAgent(
                    llm_provider=provider_enum,
                    api_key=api_key,
                    model=model_name
                )
                
                logger.info(f"使用保存的配置成功 - 提供商: {provider}, 模型: {model_name or '默认'}")
                
                return jsonify({
                    'success': True,
                    'message': '已使用保存的配置',
                    'provider': provider_enum.value,
                    'model': model_name or '默认模型'
                })
                
            except Exception as e:
                logger.error(f"使用保存配置失败: {str(e)}")
                raise LLMConfigurationError(f"使用保存配置失败: {str(e)}")
        
        @self.app.route('/api/analyze', methods=['POST'])
        @handle_api_errors
        @validate_json_input('hash_value')
        @log_request_response
        def analyze_hash():
            """分析哈希值"""
            if not self.llm_client:
                raise LLMConfigurationError("请先配置AI服务")
            
            data = request.get_json()
            
            # 验证输入
            hash_value = InputValidator.validate_hash_value(data['hash_value'])
            context = InputValidator.validate_context(data.get('context'))
            
            try:
                # 执行分析
                analysis_result = asyncio.run(
                    self.hashcat_tools.analyze_hash(hash_value)
                )
                
                # AI增强分析
                ai_analysis = asyncio.run(
                    self._get_ai_analysis(hash_value, analysis_result, context)
                )
                
                logger.info(f"哈希分析完成: {hash_value[:16]}...")
                
                response_data = {
                    'success': True,
                    'analysis': ai_analysis,
                    'hash_info': {
                        'type': analysis_result.hash_type,
                        'mode': analysis_result.hash_mode,
                        'length': len(hash_value)
                    },
                    'timestamp': datetime.now().isoformat()
                }
                
                return jsonify(serialize_for_json(response_data))
                
            except Exception as e:
                logger.error(f"哈希分析失败: {str(e)}")
                raise HashAnalysisError(f"分析失败: {str(e)}")
        
        @self.app.route('/api/crack', methods=['POST'])
        @handle_api_errors
        @validate_json_input('hash_value')
        @log_request_response
        def start_cracking():
            """开始AI破解会话"""
            if not self.cracking_agent:
                raise LLMConfigurationError("请先配置AI服务")
            
            data = request.get_json()
            
            # 验证输入
            hash_value = InputValidator.validate_hash_value(data['hash_value'])
            context = InputValidator.validate_context(data.get('context'))
            
            # 检查并发会话限制
            security_config = config_manager.get_security_config()
            if len(self.active_sessions) >= security_config.max_concurrent_sessions:
                raise SecurityError(f"超过最大并发会话数限制: {security_config.max_concurrent_sessions}")
            
            # 创建会话
            session_id = str(uuid.uuid4())
            session_data = {
                'session_id': session_id,
                'hash_value': hash_value,
                'context': context,
                'status': 'active',
                'start_time': datetime.now().isoformat(),
                'attempts_count': 0,
                'attempts': [],
                'ai_reasoning': [],
                'has_result': False,
                'result': None,
                'end_time': None
            }
            
            self.active_sessions[session_id] = session_data
            
            try:
                # 异步启动破解任务
                self.socketio.start_background_task(
                    target=self._run_cracking_session,
                    session_id=session_id,
                    hash_value=hash_value,
                    context=context
                )
                
                logger.info(f"破解会话已启动: {session_id}")
                
                return jsonify({
                    'success': True,
                    'message': 'AI破解会话已启动',
                    'session_id': session_id
                })
                
            except Exception as e:
                # 清理失败的会话
                if session_id in self.active_sessions:
                    del self.active_sessions[session_id]
                
                logger.error(f"启动破解会话失败: {str(e)}")
                raise SessionError(f"启动破解会话失败: {str(e)}")
        
        @self.app.route('/api/sessions', methods=['GET'])
        @handle_api_errors
        @log_request_response
        def get_sessions():
            """获取活动会话列表"""
            sessions = []
            for session_data in self.active_sessions.values():
                sessions.append({
                    'session_id': session_data['session_id'],
                    'hash_value': session_data['hash_value'][:32] + '...' if len(session_data['hash_value']) > 32 else session_data['hash_value'],
                    'status': session_data['status'],
                    'start_time': session_data['start_time'],
                    'attempts_count': session_data['attempts_count'],
                    'has_result': session_data['has_result'],
                    'result_source': session_data.get('result_source')
                })
            
            return jsonify(serialize_for_json(sessions))
        
        @self.app.route('/api/sessions/<session_id>/details', methods=['GET'])
        @handle_api_errors
        @log_request_response
        def get_session_details(session_id: str):
            """获取会话详细信息"""
            session_id = InputValidator.validate_session_id(session_id)
            
            if session_id not in self.active_sessions:
                raise SessionError("会话不存在")
            
            session_data = self.active_sessions[session_id]
            
            # 使用序列化函数确保所有数据都可以JSON化
            response_data = {
                'session_id': session_data['session_id'],
                'hash_value': session_data['hash_value'],
                'context': session_data.get('context'),
                'status': session_data['status'],
                'start_time': session_data['start_time'],
                'attempts_count': session_data['attempts_count'],
                'ai_reasoning': session_data['ai_reasoning'],
                'has_result': session_data['has_result'],
                'result': session_data['result'],
                'result_source': session_data.get('result_source'),
                'attempts': session_data.get('attempts', [])
            }
            
            return jsonify(serialize_for_json(response_data))
        
        @self.app.route('/api/sessions/<session_id>/stop', methods=['POST'])
        @handle_api_errors
        @log_request_response
        def stop_session(session_id: str):
            """停止破解会话"""
            session_id = InputValidator.validate_session_id(session_id)
            
            if session_id not in self.active_sessions:
                raise SessionError("会话不存在")
            
            session_data = self.active_sessions[session_id]
            if session_data['status'] != 'active':
                raise SessionError("会话已经停止")
            
            # 标记会话为已停止
            session_data['status'] = 'stopped'
            session_data['end_time'] = datetime.now().isoformat()
            
            logger.info(f"会话已停止: {session_id}")
            
            return jsonify({
                'success': True,
                'message': '会话已停止'
            })
    
    def setup_socket_events(self):
        """设置SocketIO事件处理"""
        
        @self.socketio.on('connect')
        def handle_connect():
            logger.info(f"客户端连接: {request.sid}")
            emit('connected', {'message': '连接成功'})
        
        @self.socketio.on('disconnect')
        def handle_disconnect():
            logger.info(f"客户端断开: {request.sid}")
        
        @self.socketio.on('monitor_session')
        def handle_monitor_session(data):
            """监控会话状态"""
            session_id = data.get('session_id')
            if session_id and session_id in self.active_sessions:
                logger.info(f"开始监控会话: {session_id}")
    
    async def _get_ai_analysis(self, hash_value: str, analysis_result, context: Optional[str] = None) -> str:
        """获取AI增强分析"""
        try:
            analysis_prompt = f"""
作为一个密码破解专家，请分析以下哈希信息：

哈希值: {hash_value}
类型: {analysis_result.hash_type}
Hashcat模式: {analysis_result.hash_mode}
长度: {len(hash_value)}字符
"""
            
            if context:
                analysis_prompt += f"上下文信息: {context}\n"
            
            analysis_prompt += """
请提供：
1. 哈希类型的详细说明
2. 可能的密码特征分析
3. 推荐的破解策略
4. 预估破解难度

请用中文回答，保持专业和准确。"""
            
            ai_analysis = await self.llm_client.generate_response(analysis_prompt, [])
            return ai_analysis
            
        except Exception as e:
            logger.error(f"AI分析失败: {str(e)}")
            return f"AI分析服务暂时不可用，基础分析结果：哈希类型 {analysis_result.hash_type}"
    
    def _run_cracking_session(self, session_id: str, hash_value: str, context: Optional[str]):
        """运行破解会话（后台任务）"""
        try:
            session_data = self.active_sessions.get(session_id)
            if not session_data:
                logger.error(f"会话数据不存在: {session_id}")
                return
            
            # 创建新的事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                # 运行AI破解
                agent_session_id = loop.run_until_complete(
                    self.cracking_agent.start_cracking_session(hash_value, session_id, context)
                )
                
                # 等待破解完成或超时
                timeout = 300  # 5分钟超时
                start_time = datetime.now()
                
                while (datetime.now() - start_time).total_seconds() < timeout:
                    agent_status = loop.run_until_complete(
                        self.cracking_agent.get_session_status(agent_session_id)
                    )
                    
                    if agent_status:
                        # 更新本地会话状态
                        session_data['attempts_count'] = agent_status.get('attempts_count', 0)
                        session_data['ai_reasoning'] = agent_status.get('ai_reasoning', [])
                        session_data['status'] = agent_status.get('status', 'active')
                        
                        # 发送实时更新
                        self.socketio.emit('session_update', {
                            'session_id': session_id,
                            'status': serialize_for_json(session_data)
                        })
                        
                        if agent_status['status'] in ['completed', 'failed', 'stopped']:
                            break
                    
                    loop.run_until_complete(asyncio.sleep(5))  # 检查间隔
                
                # 获取最终结果
                result = loop.run_until_complete(
                    self.cracking_agent.get_session_details(agent_session_id)
                )
                
                # 更新会话状态 - 检查hashcat结果和AI推理结果
                hashcat_success = result and result.get('status') == 'completed' and result.get('result')
                
                # 如果hashcat失败，尝试从AI推理中提取密码
                ai_password = None
                if not hashcat_success and result and result.get('ai_reasoning'):
                    logger.info(f"HashCat失败，开始从AI推理中提取密码，推理记录数: {len(result.get('ai_reasoning', []))}")
                    ai_password = extract_password_from_ai_reasoning(result.get('ai_reasoning'))
                    if ai_password:
                        logger.success(f"从AI推理中成功提取到密码: {ai_password}")
                    else:
                        logger.warning("从AI推理中未能提取到有效密码")
                else:
                    logger.info(f"跳过AI推理提取: hashcat_success={hashcat_success}, has_result={bool(result)}, has_ai_reasoning={bool(result and result.get('ai_reasoning'))}")
                
                # 确定最终成功状态和结果
                success = hashcat_success or (ai_password is not None)
                final_result = result.get('result') if hashcat_success else ai_password
                
                session_data['status'] = 'completed' if success else 'failed'
                session_data['has_result'] = success
                session_data['result'] = final_result
                session_data['result_source'] = 'hashcat' if hashcat_success else ('ai_reasoning' if ai_password else None)
                session_data['attempts_count'] = len(result.get('attempts', []))
                session_data['attempts'] = [
                    {
                        'iteration': attempt.get('iteration', i + 1),
                        'function': attempt.get('function', 'unknown'),
                        'success': attempt.get('success', False),
                        'result': serialize_for_json(attempt.get('result')),
                        'error': attempt.get('error')
                    }
                    for i, attempt in enumerate(result.get('attempts', []))
                ]
                session_data['ai_reasoning'] = result.get('ai_reasoning', [])
                session_data['end_time'] = datetime.now().isoformat()
                
                # 发送实时更新
                self.socketio.emit('session_update', {
                    'session_id': session_id,
                    'status': serialize_for_json(session_data)
                })
                
                # 如果找到密码，发送特殊通知
                if success:
                    password_source = 'HashCat工具' if hashcat_success else 'AI推理'
                    self.socketio.emit('password_found', {
                        'session_id': session_id,
                        'password': final_result,
                        'source': password_source
                    })
                    logger.success(f"密码破解成功({password_source}): {session_id} -> {final_result}")
                else:
                    logger.info(f"密码破解失败: {session_id}")
                
            finally:
                loop.close()
                
        except Exception as e:
            logger.error(f"破解会话运行错误: {str(e)}")
            # 更新会话状态为失败
            if session_id in self.active_sessions:
                session_data = self.active_sessions[session_id]
                session_data['status'] = 'failed'
                session_data['end_time'] = datetime.now().isoformat()
                
                self.socketio.emit('session_update', {
                    'session_id': session_id,
                    'status': serialize_for_json(session_data)
                })
    
    def run(self, host='0.0.0.0', port=5000, debug=False):
        """运行Web应用"""
        logger.info(f"启动AI HashCat Web服务 - {host}:{port}")
        self.socketio.run(self.app, host=host, port=port, debug=debug)


# 创建应用实例
def create_app():
    """应用工厂函数"""
    return AIHashCatWebApp()


if __name__ == '__main__':
    app = create_app()
    
    # 从配置获取Web设置
    settings = config_manager.app_settings
    app.run(
        host=settings.web_host,
        port=settings.web_port,
        debug=settings.web_debug
    )