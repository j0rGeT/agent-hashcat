// AI-Powered HashCat Agent System

class AIHashCatApp {
    constructor() {
        this.socket = null;
        this.aiConfigured = false;
        this.sessions = [];
        this.currentAnalysis = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
        
        this.init();
    }
    
    init() {
        this.connectSocket();
        this.setupEventListeners();
        this.checkAIStatus();
        
        // Auto-refresh sessions every 10 seconds
        setInterval(() => {
            if (this.aiConfigured) {
                this.refreshSessions();
            }
        }, 10000);
    }
    
    connectSocket() {
        this.socket = io();
        
        this.socket.on('connect', () => {
            console.log('已连接到服务器');
            this.updateConnectionStatus(true);
            this.reconnectAttempts = 0;
        });
        
        this.socket.on('disconnect', () => {
            console.log('Disconnected from server');
            this.updateConnectionStatus(false);
            this.attemptReconnect();
        });
        
        this.socket.on('session_update', (data) => {
            this.handleSessionUpdate(data);
        });
        
        this.socket.on('password_found', (data) => {
            this.handlePasswordFound(data);
        });
        
        this.socket.on('error', (data) => {
            this.showAlert('Socket Error: ' + data.message, 'danger');
        });
    }
    
    attemptReconnect() {
        if (this.reconnectAttempts < this.maxReconnectAttempts) {
            this.reconnectAttempts++;
            console.log(`Attempting to reconnect... (${this.reconnectAttempts}/${this.maxReconnectAttempts})`);
            setTimeout(() => {
                this.socket.connect();
            }, 2000 * this.reconnectAttempts);
        }
    }
    
    updateConnectionStatus(connected) {
        const indicator = document.getElementById('connection-status');
        const text = document.getElementById('connection-text');
        
        if (connected) {
            indicator.className = 'fas fa-circle text-success';
            text.textContent = 'Connected';
        } else {
            indicator.className = 'fas fa-circle text-danger';
            text.textContent = 'Disconnected';
        }
    }
    
    setupEventListeners() {
        // AI Configuration form
        const aiConfigForm = document.getElementById('ai-config-form');
        aiConfigForm.addEventListener('submit', (e) => {
            e.preventDefault();
            this.configureAI();
        });
        
        // Quick actions
        const quickCrackBtn = document.getElementById('quick-crack-btn');
        quickCrackBtn.addEventListener('click', () => {
            this.startQuickCrack();
        });
        
        const analyzeBtn = document.getElementById('analyze-btn');
        analyzeBtn.addEventListener('click', () => {
            this.analyzeHash();
        });
        
        // LLM provider change
        const providerSelect = document.getElementById('llm-provider');
        providerSelect.addEventListener('change', (e) => {
            this.updateProviderFields(e.target.value);
        });
    }
    
    updateProviderFields(provider) {
        const apiKeyField = document.getElementById('api-key');
        const modelField = document.getElementById('model-name');
        
        // Update placeholders based on provider
        switch (provider) {
            case 'deepseek':
                apiKeyField.placeholder = 'Enter DeepSeek API key';
                modelField.placeholder = 'e.g., deepseek-chat';
                break;
            case 'openai':
                apiKeyField.placeholder = 'Enter OpenAI API key';
                modelField.placeholder = 'e.g., gpt-4-1106-preview';
                break;
            case 'anthropic':
                apiKeyField.placeholder = 'Enter Anthropic API key';
                modelField.placeholder = 'e.g., claude-3-sonnet-20240229';
                break;
            case 'local':
                apiKeyField.placeholder = 'Not required for local LLM';
                apiKeyField.required = false;
                modelField.placeholder = 'e.g., llama2';
                break;
            default:
                apiKeyField.required = true;
        }
    }
    
    async configureAI() {
        try {
            const provider = document.getElementById('llm-provider').value;
            const apiKey = document.getElementById('api-key').value;
            const model = document.getElementById('model-name').value;
            
            const config = {
                provider: provider,
                api_key: apiKey
            };
            
            if (model) {
                config.model = model;
            }
            
            const response = await fetch('/api/config', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(config)
            });
            
            const result = await response.json();
            
            if (response.ok) {
                this.aiConfigured = true;
                this.updateAIStatus(true);
                this.showInterface();
                this.showAlert('AI configured successfully! 🤖', 'success');
            } else {
                this.showAlert('Configuration failed: ' + result.error, 'danger');
            }
        } catch (error) {
            console.error('Error configuring AI:', error);
            this.showAlert('Failed to configure AI', 'danger');
        }
    }
    
    updateAIStatus(configured, error = null) {
        const aiStatus = document.getElementById('ai-status');
        const aiStatusText = document.getElementById('ai-status-text');
        
        if (configured) {
            aiStatus.className = 'fas fa-robot text-success';
            aiStatusText.textContent = 'AI Configured';
        } else if (error) {
            aiStatus.className = 'fas fa-robot text-danger';
            aiStatusText.textContent = 'AI Error';
        } else {
            aiStatus.className = 'fas fa-robot text-warning';
            aiStatusText.textContent = 'AI Not Configured';
        }
    }
    
    showInterface() {
        document.getElementById('config-section').style.display = 'none';
        document.getElementById('main-interface').style.display = 'block';
    }
    
    async checkAIStatus() {
        // 检查是否有保存的配置
        try {
            const response = await fetch('/api/config');
            const result = await response.json();
            
            if (response.ok && result.success) {
                const savedConfigs = result.saved_configs;
                const hasAnyConfig = Object.values(savedConfigs).some(config => config.has_api_key);
                
                if (hasAnyConfig) {
                    this.displaySavedConfigs(savedConfigs);
                    // 如果只有一个配置，可以自动使用
                    const configKeys = Object.keys(savedConfigs).filter(key => savedConfigs[key].has_api_key);
                    if (configKeys.length === 1) {
                        this.showAutoLoadOption(configKeys[0], savedConfigs[configKeys[0]]);
                    }
                } else {
                    this.updateAIStatus(false);
                }
            } else {
                this.updateAIStatus(false);
            }
        } catch (error) {
            console.error('检查AI配置状态失败:', error);
            this.updateAIStatus(false);
        }
    }
    
    displaySavedConfigs(savedConfigs) {
        const configSection = document.getElementById('config-section');
        const configCard = configSection.querySelector('.card');
        
        // 添加保存配置显示到配置卡片
        let savedConfigsHtml = '<div class="mt-3"><h6>保存的配置:</h6><div class="row">';
        
        for (const [provider, config] of Object.entries(savedConfigs)) {
            if (config.has_api_key) {
                savedConfigsHtml += `
                    <div class="col-md-4 mb-2">
                        <div class="card border-success">
                            <div class="card-body p-2">
                                <h6 class="card-title mb-1">${provider.toUpperCase()}</h6>
                                <p class="card-text small mb-1">
                                    密钥: ${config.api_key_preview}<br>
                                    ${config.model ? `模型: ${config.model}` : '默认模型'}
                                </p>
                                <button class="btn btn-success btn-sm" onclick="app.loadSavedConfig('${provider}')">
                                    <i class="fas fa-play"></i> 使用此配置
                                </button>
                            </div>
                        </div>
                    </div>
                `;
            }
        }
        
        savedConfigsHtml += '</div></div>';
        
        // 在表单后添加保存的配置
        const form = configCard.querySelector('form');
        const existingSaved = configCard.querySelector('.saved-configs');
        if (existingSaved) {
            existingSaved.remove();
        }
        
        const savedDiv = document.createElement('div');
        savedDiv.className = 'saved-configs';
        savedDiv.innerHTML = savedConfigsHtml;
        form.parentNode.insertBefore(savedDiv, form.nextSibling);
    }
    
    showAutoLoadOption(provider, config) {
        this.showAlert(
            `发现保存的 ${provider.toUpperCase()} 配置 (${config.api_key_preview})，是否使用？
            <button class="btn btn-success btn-sm ms-2" onclick="app.loadSavedConfig('${provider}')">
                <i class="fas fa-check"></i> 使用
            </button>`, 
            'info'
        );
    }
    
    async loadSavedConfig(provider) {
        try {
            this.showAlert('正在加载保存的配置...', 'info');
            
            const response = await fetch('/api/config/load', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ provider: provider })
            });
            
            const result = await response.json();
            
            if (response.ok) {
                this.aiConfigured = true;
                this.updateAIStatus(true);
                this.showInterface();
                this.showAlert(`已成功加载 ${provider.toUpperCase()} 配置! 🤖`, 'success');
            } else {
                this.showAlert('加载配置失败: ' + result.error, 'danger');
            }
        } catch (error) {
            console.error('加载保存配置失败:', error);
            this.showAlert('加载配置失败', 'danger');
        }
    }
    
    async startQuickCrack() {
        const hashValue = document.getElementById('quick-hash').value.trim();
        const context = document.getElementById('quick-context').value.trim();
        
        if (!hashValue) {
            this.showAlert('请输入哈希值', 'warning');
            return;
        }
        
        if (!this.aiConfigured) {
            this.showAlert('请先配置 AI 服务', 'warning');
            return;
        }
        
        try {
            const response = await fetch('/api/crack', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    hash_value: hashValue,
                    context: context
                })
            });
            
            const result = await response.json();
            
            if (response.ok) {
                this.showAlert('AI cracking session started! 🚀', 'success');
                document.getElementById('quick-hash').value = '';
                document.getElementById('quick-context').value = '';
                
                // Switch to sessions tab
                document.getElementById('sessions-tab').click();
                this.refreshSessions();
                
                // Monitor this session
                this.socket.emit('monitor_session', { session_id: result.session_id });
            } else {
                this.showAlert('Failed to start cracking: ' + result.error, 'danger');
            }
        } catch (error) {
            console.error('Error starting crack:', error);
            this.showAlert('Failed to start cracking session', 'danger');
        }
    }
    
    async analyzeHash() {
        const hashValue = document.getElementById('quick-hash').value.trim();
        const context = document.getElementById('quick-context').value.trim();
        
        if (!hashValue) {
            this.showAlert('请输入哈希值', 'warning');
            return;
        }
        
        if (!this.aiConfigured) {
            this.showAlert('请先配置 AI 服务', 'warning');
            return;
        }
        
        try {
            this.showAlert('AI is analyzing the hash... 🧠', 'info');
            
            const response = await fetch('/api/analyze', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    hash_value: hashValue,
                    context: context
                })
            });
            
            const result = await response.json();
            
            if (response.ok) {
                this.currentAnalysis = result;
                this.displayAnalysis(result);
                
                // Switch to analysis tab
                document.getElementById('analysis-tab').click();
            } else {
                this.showAlert('Analysis failed: ' + result.error, 'danger');
            }
        } catch (error) {
            console.error('Error analyzing hash:', error);
            this.showAlert('Failed to analyze hash', 'danger');
        }
    }
    
    displayAnalysis(analysis) {
        const analysisResults = document.getElementById('analysis-results');
        
        analysisResults.innerHTML = `
            <div class="analysis-content">
                <h6><i class="fas fa-brain"></i> AI Analysis Results</h6>
                <div class="analysis-text">
                    ${this.formatAnalysisText(analysis.analysis)}
                </div>
                <small class="text-muted">
                    <i class="fas fa-clock"></i> Generated: ${new Date(analysis.timestamp).toLocaleString()}
                </small>
            </div>
        `;
    }
    
    formatAnalysisText(text) {
        // Simple formatting for analysis text
        return text.replace(/\n/g, '<br>')
                  .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                  .replace(/\*(.*?)\*/g, '<em>$1</em>');
    }
    
    formatReasoningText(text) {
        // Format reasoning text with better structure
        if (!text) return '';
        
        return text.replace(/\n/g, '<br>')
                  .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                  .replace(/\*(.*?)\*/g, '<em>$1</em>')
                  .replace(/```([\s\S]*?)```/g, '<pre class="bg-light p-2 rounded"><code>$1</code></pre>')
                  .replace(/`([^`]+)`/g, '<code class="bg-light px-1 rounded">$1</code>')
                  .replace(/Iteration \d+:/g, '<strong class="text-success">$&</strong>');
    }
    
    async refreshSessions() {
        if (!this.aiConfigured) return;
        
        try {
            console.log('Refreshing sessions...');
            const response = await fetch('/api/sessions');
            const sessions = await response.json();
            
            if (response.ok) {
                console.log('Sessions loaded:', sessions);
                this.sessions = sessions;
                this.updateSessionsTable(sessions);
            } else {
                console.error('Failed to load sessions:', sessions);
                this.showAlert('Failed to load sessions: ' + (sessions.error || 'Unknown error'), 'warning');
            }
        } catch (error) {
            console.error('Error refreshing sessions:', error);
            this.showAlert('Error refreshing sessions', 'danger');
        }
    }
    
    updateSessionsTable(sessions) {
        const tbody = document.getElementById('sessions-tbody');
        
        if (!sessions || sessions.length === 0) {
            tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted">暂无活动会话</td></tr>';
            return;
        }
        
        console.log('Updating sessions table with:', sessions);
        
        tbody.innerHTML = sessions.map(session => `
            <tr>
                <td>
                    <span class="hash-display">${session.session_id.substring(0, 16)}...</span>
                </td>
                <td>
                    <span class="hash-display">${this.truncateHash(session.hash_value)}</span>
                </td>
                <td>
                    <span class="badge status-badge status-${session.status}">${this.formatStatus(session.status)}</span>
                </td>
                <td>
                    <div class="progress">
                        <div class="progress-bar progress-ai ${session.status === 'active' ? 'progress-bar-striped progress-bar-animated' : ''}" 
                             style="width: ${this.calculateProgress(session)}%">
                             ${session.attempts_count || 0} 次尝试
                        </div>
                    </div>
                </td>
                <td>
                    ${session.has_result ? 
                        `<div>
                            <span class="badge bg-success">已找到</span>
                            ${session.result_source ? `
                                <br><small class="text-muted">
                                    ${session.result_source === 'hashcat' ? '工具破解' : 'AI推理'}
                                </small>
                            ` : ''}
                         </div>` : 
                        session.status === 'active' ? 
                            '<span class="text-info">破解中...</span>' :
                            session.status === 'failed' ?
                                '<span class="text-danger">失败</span>' :
                                '<span class="text-muted">进行中</span>'
                    }
                </td>
                <td>${session.attempts_count || 0}</td>
                <td>
                    <div class="btn-group btn-group-sm">
                        <button class="btn btn-outline-info" onclick="app.showSessionDetails('${session.session_id}')">
                            <i class="fas fa-eye"></i>
                        </button>
                        ${session.status === 'active' ? 
                            `<button class="btn btn-outline-warning" onclick="app.stopSession('${session.session_id}')">
                                <i class="fas fa-stop"></i>
                            </button>` : ''
                        }
                    </div>
                </td>
            </tr>
        `).join('');
    }
    
    calculateProgress(session) {
        if (session.status === 'completed') return 100;
        if (session.status === 'failed') return 100;
        if (session.attempts_count === 0) return 5;
        
        // Estimate progress based on attempts (arbitrary calculation)
        const attempts = session.attempts_count || 0;
        return Math.min(90, attempts * 10);
    }
    
    async showSessionDetails(sessionId) {
        try {
            const response = await fetch(`/api/sessions/${sessionId}/details`);
            const details = await response.json();
            
            if (response.ok) {
                this.displaySessionDetails(details);
            } else {
                this.showAlert('Failed to load session details', 'danger');
            }
        } catch (error) {
            console.error('Error loading session details:', error);
            this.showAlert('Failed to load session details', 'danger');
        }
    }
    
    displaySessionDetails(details) {
        const modalBody = document.getElementById('sessionDetailsBody');
        
        modalBody.innerHTML = `
            <div class="row">
                <div class="col-md-6">
                    <h6>Session Information</h6>
                    <p><strong>ID:</strong> ${details.session_id}</p>
                    <p><strong>Hash:</strong> <span class="hash-display">${details.hash_value}</span></p>
                    <p><strong>Status:</strong> <span class="badge status-${details.status}">${this.formatStatus(details.status)}</span></p>
                    <p><strong>Start Time:</strong> ${new Date(details.start_time).toLocaleString()}</p>
                    ${details.result ? `
                        <p><strong>破解结果:</strong> <code class="text-success">${details.result}</code></p>
                        ${details.result_source ? `
                            <p><strong>结果来源:</strong> 
                                <span class="badge ${details.result_source === 'hashcat' ? 'bg-primary' : 'bg-info'}">
                                    ${details.result_source === 'hashcat' ? 'HashCat 工具' : 'AI 推理'}
                                </span>
                            </p>
                        ` : ''}
                    ` : ''}
                </div>
                <div class="col-md-6">
                    <h6><i class="fas fa-brain"></i> AI推理过程</h6>
                    <div class="reasoning-content" style="max-height: 300px; overflow-y: auto;">
                        ${details.ai_reasoning && details.ai_reasoning.length > 0 ? 
                            details.ai_reasoning.map((reasoning, index) => `
                                <div class="reasoning-step mb-2 p-2 border rounded">
                                    <div class="d-flex justify-content-between">
                                        <strong class="text-primary">步骤 ${index + 1}</strong>
                                        <small class="text-muted">${new Date().toLocaleTimeString()}</small>
                                    </div>
                                    <div class="mt-1">${this.formatReasoningText(reasoning)}</div>
                                </div>
                            `).join('') :
                            '<div class="text-muted">暂无AI推理记录</div>'
                        }
                    </div>
                </div>
            </div>
            
            <div class="mt-4">
                <h6>Attempts History</h6>
                <div style="max-height: 400px; overflow-y: auto;">
                    ${details.attempts.map(attempt => `
                        <div class="function-call mb-2">
                            <strong>Iteration ${attempt.iteration}:</strong> ${attempt.function}
                            ${attempt.success ? 
                                `<div class="function-result mt-2">✅ Success: ${JSON.stringify(attempt.result, null, 2)}</div>` :
                                `<div class="function-error mt-2">❌ Error: ${attempt.error}</div>`
                            }
                        </div>
                    `).join('')}
                </div>
            </div>
        `;
        
        new bootstrap.Modal(document.getElementById('sessionDetailsModal')).show();
    }
    
    async stopSession(sessionId) {
        if (confirm('Are you sure you want to stop this AI cracking session?')) {
            try {
                const response = await fetch(`/api/sessions/${sessionId}/stop`, {
                    method: 'POST'
                });
                
                const result = await response.json();
                
                if (response.ok) {
                    this.showAlert('Session stopped', 'warning');
                    this.refreshSessions();
                } else {
                    this.showAlert('Failed to stop session: ' + result.error, 'danger');
                }
            } catch (error) {
                console.error('停止会话出错:', error);
                this.showAlert('停止会话失败', 'danger');
            }
        }
    }
    
    handleSessionUpdate(data) {
        console.log('Session update received:', data);
        
        // Update specific session in local array
        if (this.sessions) {
            const sessionIndex = this.sessions.findIndex(s => s.session_id === data.session_id);
            if (sessionIndex >= 0 && data.status) {
                // Update the session with new data
                this.sessions[sessionIndex] = {
                    ...this.sessions[sessionIndex],
                    status: data.status.status,
                    attempts_count: data.status.attempts_count,
                    has_result: data.status.has_result,
                    result: data.status.result,
                    ai_reasoning: data.status.ai_reasoning || []
                };
                
                // Update the table display
                this.updateSessionsTable(this.sessions);
            }
        }
        
        // Also refresh from server to ensure consistency
        this.refreshSessions();
        
        // Update reasoning tab if relevant
        if (data.status && data.status.ai_reasoning && data.status.ai_reasoning.length > 0) {
            this.updateReasoningTab(data.session_id, data.status.ai_reasoning);
        }
        
        // Show progress update notification
        if (data.status) {
            this.showAlert(`会话 ${data.session_id.substring(0, 8)}... 状态更新: ${this.formatStatus(data.status.status)}`, 'info');
        }
    }
    
    updateReasoningTab(sessionId, reasoning) {
        const reasoningContent = document.getElementById('reasoning-content');
        
        if (!reasoning || reasoning.length === 0) {
            reasoningContent.innerHTML = `
                <div class="text-center text-muted">
                    <i class="fas fa-robot fa-2x mb-3"></i>
                    <p>AI 推理过程将在破解会话期间显示在这里</p>
                </div>
            `;
            return;
        }
        
        reasoningContent.innerHTML = `
            <div class="reasoning-session">
                <h6><i class="fas fa-robot"></i> 会话: ${sessionId.substring(0, 16)}... AI推理过程</h6>
                <div class="reasoning-steps" style="max-height: 500px; overflow-y: auto;">
                    ${reasoning.map((step, index) => `
                        <div class="reasoning-step mb-3 p-3 border rounded">
                            <div class="d-flex justify-content-between align-items-start mb-2">
                                <strong class="text-primary">
                                    <i class="fas fa-brain"></i> 推理步骤 ${index + 1}
                                </strong>
                                <small class="text-muted">${new Date().toLocaleTimeString()}</small>
                            </div>
                            <div class="reasoning-text">
                                ${this.formatReasoningText(step)}
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>
        `;
        
        // 滚动到最新的推理步骤
        const stepsContainer = reasoningContent.querySelector('.reasoning-steps');
        if (stepsContainer) {
            stepsContainer.scrollTop = stepsContainer.scrollHeight;
        }
    }
    
    handlePasswordFound(data) {
        console.log('Password found:', data);
        
        // Show success modal with source information
        document.getElementById('found-password').textContent = data.password;
        
        // Update modal title and content to show source
        const modal = document.getElementById('passwordFoundModal');
        const modalTitle = modal.querySelector('.modal-title');
        const modalBody = modal.querySelector('.modal-body');
        
        if (data.source) {
            modalTitle.innerHTML = `
                <i class="fas fa-check-circle"></i> 密码破解成功！
                <small class="d-block text-light">${data.source}</small>
            `;
            
            // Add source badge to the result
            const resultDiv = modalBody.querySelector('.password-result');
            resultDiv.innerHTML = `
                <code id="found-password">${data.password}</code>
                <br><small class="text-muted mt-1">来源: ${data.source}</small>
            `;
        } else {
            document.getElementById('found-password').textContent = data.password;
        }
        
        new bootstrap.Modal(modal).show();
        
        // Show success alert with source
        const sourceText = data.source ? ` (${data.source})` : '';
        this.showAlert(`🎉 密码破解成功${sourceText}: ${data.password}`, 'success');
        
        // Refresh sessions
        this.refreshSessions();
        
        // Add success glow effect
        const container = document.querySelector('.container');
        container.classList.add('success-glow');
        setTimeout(() => {
            container.classList.remove('success-glow');
        }, 2000);
    }
    
    showAlert(message, type = 'info') {
        // Create alert element
        const alert = document.createElement('div');
        alert.className = `alert alert-${type} alert-dismissible fade show`;
        alert.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        // Insert at top of container
        const container = document.querySelector('.container');
        container.insertBefore(alert, container.firstChild);
        
        // Auto-remove after 5 seconds
        setTimeout(() => {
            if (alert.parentNode) {
                alert.remove();
            }
        }, 5000);
    }
    
    formatStatus(status) {
        const statusMap = {
            'active': '进行中',
            'completed': '已完成',
            'failed': '失败',
            'stopped': '已停止'
        };
        return statusMap[status] || status;
    }
    
    truncateHash(hash, length = 16) {
        if (!hash) return 'N/A';
        return hash.length > length ? hash.substring(0, length) + '...' : hash;
    }
}

// Global functions for onclick handlers
function refreshSessions() {
    if (window.app) {
        window.app.refreshSessions();
    }
}

// Initialize app when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    window.app = new AIHashCatApp();
});