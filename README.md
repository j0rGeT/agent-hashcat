# AI-Powered HashCat Agent System 🤖🔓

基于LLM Agent技术的智能密码破解系统，通过调用DeepSeek、GPT、Claude等大模型的function calling来智能控制hashcat破解密码流程。

## 🌟 项目特色

### 🧠 AI驱动的智能决策
- **LLM Agent决策**: 使用大模型分析哈希值并制定破解策略
- **智能策略调整**: 根据破解结果动态调整攻击方法和参数
- **专家级推理**: AI基于密码学知识进行专业分析和决策
- **自适应优化**: 根据系统性能和成功率自动优化破解流程

### 🔧 Function Calling工具集
- **哈希分析工具**: 智能识别哈希类型和推荐破解策略
- **暴力破解控制**: AI控制字符集、长度范围和超时参数
- **字典攻击优化**: 智能选择字典文件和规则组合
- **掩码攻击设计**: 根据密码模式生成最优掩码
- **密钥空间计算**: 实时估算破解难度和所需时间

### 🎯 支持的LLM提供商
- **DeepSeek** (推荐): 性价比高，中文支持好
- **OpenAI GPT**: GPT-4等先进模型
- **Anthropic Claude**: Claude-3 Sonnet等模型
- **本地LLM**: 支持Ollama等本地大模型

## 🏗️ 系统架构

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Web Interface │    │ Intelligent     │    │   LLM Provider  │
│   (用户界面)     │◄──►│ Cracking Agent  │◄──►│ (DeepSeek/GPT)  │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                │                       
                                │ Function Calls        
                                ▼                       
                       ┌─────────────────┐              
                       │  HashCat Tools  │              
                       │   (工具函数集)   │              
                       └─────────────────┘              
                                │                       
                                ▼                       
                       ┌─────────────────┐              
                       │     HashCat     │              
                       │   (密码破解)     │              
                       └─────────────────┘              
```

## 🚀 快速开始

### 1. 环境准备

```bash
# 克隆项目
git clone <repository-url>
cd agent-hashcat

# 安装Python依赖
pip install -r requirements.txt

# 安装hashcat
# Ubuntu/Debian: sudo apt-get install hashcat
# macOS: brew install hashcat
# 或从官网下载: https://hashcat.net/hashcat/
```

### 2. 配置API密钥

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑.env文件，添加你的API密钥
# 例如：DEEPSEEK_API_KEY=your_api_key_here
vim .env
```

### 3. 启动系统

```bash
# 启动AI Web界面
./start_ai_web.sh

# 或使用自定义参数
./start_ai_web.sh --host 127.0.0.1 --port 8080 --debug
```

### 4. 访问Web界面

打开浏览器访问：`http://localhost:5000`

1. **配置LLM**: 选择提供商并输入API密钥
2. **输入哈希**: 在快速操作区域输入要破解的哈希值
3. **添加上下文**: 可选择添加密码相关的上下文信息
4. **启动破解**: 点击"Start AI Cracking"开始智能破解

## 💡 AI Agent工作流程

### 1. 哈希分析阶段
```
用户输入哈希值 → AI分析哈希特征 → 识别哈希类型 → 评估破解难度 → 制定初始策略
```

### 2. 智能破解阶段
```
执行字典攻击 → 分析结果 → 调整参数 → 尝试暴力破解 → 优化字符集 → 使用掩码攻击 → 找到密码
```

### 3. 策略调整示例

**AI推理过程**：
```
🧠 AI分析: "这是一个32位MD5哈希值，长度特征表明可能是简单密码"
🔧 策略选择: "先用常见密码字典攻击，字符集偏向小写字母+数字"
📊 结果评估: "字典攻击未成功，尝试4-6位暴力破解，字符集?l?d"
🎯 策略优化: "扩展到7-8位，增加大写字母，使用掩码攻击常见模式"
```

## 🔧 功能特性

### AI智能功能
- **自动哈希识别**: AI分析哈希格式和可能类型
- **智能策略制定**: 基于哈希特征选择最优破解方法
- **动态参数调整**: 根据破解进度实时优化参数
- **专家知识应用**: 集成密码学和安全领域专业知识
- **学习优化能力**: 从破解历史中学习并改进策略

### 破解能力
- **支持哈希类型**: MD5、SHA1、SHA256、SHA512、NTLM、BCrypt等
- **多种攻击模式**: 字典攻击、暴力破解、掩码攻击、规则攻击
- **智能字典选择**: AI推荐最合适的字典文件
- **优化掩码生成**: 根据密码模式自动生成掩码
- **实时进度监控**: 破解过程可视化展示

### Web界面特性
- **直观的AI配置**: 简单配置LLM提供商和API密钥
- **实时AI推理展示**: 显示AI的决策过程和推理逻辑
- **会话管理**: 支持多个并发破解会话
- **详细结果展示**: 完整的破解过程和结果记录
- **响应式设计**: 支持各种设备和屏幕尺寸

## 📚 API使用示例

### 程序化调用

```python
import asyncio
from src.agents.cracking_agent import IntelligentCrackingAgent
from src.llm.llm_client import LLMProvider

async def crack_password():
    # 创建AI Agent
    agent = IntelligentCrackingAgent(
        llm_provider=LLMProvider.DEEPSEEK,
        api_key="your-deepseek-api-key"
    )
    
    # 启动破解会话
    session_id = await agent.start_cracking_session(
        hash_value="5d41402abc4b2a76b9719d911017c592",
        context="这可能是一个简单的测试密码"
    )
    
    print(f"Started session: {session_id}")
    
    # 监控进度
    while True:
        status = await agent.get_session_status(session_id)
        print(f"Status: {status['status']}")
        
        if status['status'] == 'completed':
            print(f"Password found: {status['result']}")
            break
        elif status['status'] == 'failed':
            print("Password not found")
            break
            
        await asyncio.sleep(2)

# 运行示例
asyncio.run(crack_password())
```

### REST API调用

```bash
# 配置AI
curl -X POST http://localhost:5000/api/config \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "deepseek",
    "api_key": "your-api-key"
  }'

# 分析哈希
curl -X POST http://localhost:5000/api/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "hash_value": "5d41402abc4b2a76b9719d911017c592",
    "context": "简单密码"
  }'

# 启动破解
curl -X POST http://localhost:5000/api/crack \
  -H "Content-Type: application/json" \
  -d '{
    "hash_value": "5d41402abc4b2a76b9719d911017c592",
    "context": "可能包含常见单词"
  }'
```

## ⚙️ 配置说明

### 环境变量

```bash
# LLM Provider Configuration
DEFAULT_LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=your_deepseek_api_key_here
OPENAI_API_KEY=your_openai_api_key_here
ANTHROPIC_API_KEY=your_anthropic_api_key_here

# Hashcat Configuration  
HASHCAT_PATH=hashcat

# Security Settings
MAX_SESSION_TIME=3600
MAX_CONCURRENT_SESSIONS=10
```

### AI配置文件

编辑 `config/ai_config.yaml` 自定义AI行为：

```yaml
# AI Agent行为设置
agents:
  cracking_agent:
    max_iterations: 10      # 最大迭代次数
    timeout_per_iteration: 300  # 每次迭代超时时间
    reasoning_depth: "detailed"  # AI推理深度

# 安全限制
security:
  allowed_hash_types: ["md5", "sha1", "sha256"]
  max_password_length: 16
  max_session_duration: 7200
```

## 🎯 使用场景

### 1. 渗透测试
```
场景: 在授权渗透测试中破解获得的哈希值
优势: AI能快速识别哈希类型并选择最优策略，提高测试效率
```

### 2. 数字取证  
```
场景: 法务调查中需要恢复密码保护的文件
优势: 智能分析可能的密码模式，结合上下文信息提高成功率
```

### 3. 密码安全评估
```
场景: 评估组织内部密码强度和安全性
优势: AI能模拟攻击者思路，发现弱密码模式
```

### 4. 安全研究
```
场景: 密码学和网络安全研究
优势: 提供详细的AI决策过程，有助于理解破解策略
```

## 🛡️ 安全特性

### 访问控制
- **API密钥验证**: 所有LLM调用都需要有效API密钥
- **会话隔离**: 每个破解会话完全独立
- **资源限制**: 防止资源滥用和DOS攻击

### 使用限制
- **哈希类型限制**: 仅支持预定义的哈希类型
- **密码长度限制**: 防止过度消耗计算资源
- **会话数限制**: 限制并发破解会话数量
- **时间限制**: 单个会话最大运行时间限制

### 审计日志
- **完整操作记录**: 记录所有AI决策和工具调用
- **结果追踪**: 详细记录破解过程和结果
- **错误日志**: 完整的错误信息和调试数据

## 🚨 重要声明

### ⚠️ 法律责任
本工具仅用于合法的安全研究和教育目的。使用者必须：

- ✅ 仅在获得明确授权的系统上使用
- ✅ 遵守当地法律法规和公司政策  
- ✅ 用于防御性安全测试和研究
- ❌ 不得用于任何非法攻击或恶意活动
- ❌ 不得破解他人系统或数据

**使用本工具即表示您同意承担相应的法律责任**

### 🔒 伦理使用
- 仅用于提高密码安全性
- 不协助任何形式的网络犯罪
- 保护个人隐私和数据安全
- 推广负责任的安全研究

## 🤝 贡献指南

### 开发贡献
```bash
# Fork项目并创建分支
git checkout -b feature/amazing-feature

# 提交更改
git commit -m 'Add amazing feature'

# 推送到分支
git push origin feature/amazing-feature

# 创建Pull Request
```

### 改进建议
- 新的LLM提供商支持
- AI策略优化算法
- 更多哈希类型支持  
- Web界面功能增强
- 性能优化建议

## 📄 许可证

本项目基于 MIT 许可证开源 - 查看 [LICENSE](LICENSE) 文件了解详情。

## 🙏 致谢

- **HashCat**: 强大的密码破解工具
- **OpenAI**: GPT模型支持
- **Anthropic**: Claude模型支持  
- **DeepSeek**: 优秀的中文AI模型
- **开源社区**: 各种优秀的Python库

## 📞 支持与反馈

- 🐛 **报告Bug**: [GitHub Issues](https://github.com/your-repo/issues)
- 💡 **功能建议**: [GitHub Discussions](https://github.com/your-repo/discussions)
- 📧 **邮件联系**: your-email@example.com
- 📚 **使用文档**: [项目Wiki](https://github.com/your-repo/wiki)

---

**🌟 如果这个项目对您有帮助，请给我们一个Star！让更多人了解AI在网络安全领域的应用！**

*让AI成为您密码安全研究的得力助手！* 🤖✨