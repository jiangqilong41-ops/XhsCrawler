/**
 * 单设备登录会话监控模块
 * 监听 SSE 事件，当检测到账号在其他设备登录时自动跳转到登录页
 */

class SessionMonitor {
    constructor() {
        this.abortController = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
        this.reconnectDelay = 3000;
        this.isManualClose = false;
    }

    /**
     * 初始化会话监控
     */
    init() {
        this.connect();
    }

    /**
     * 连接 SSE 服务
     */
    connect() {
        if (this.abortController) {
            this.disconnect();
        }

        this.isManualClose = false;

        try {
            const connectionId = this.generateConnectionId();
            console.log('[SessionMonitor] 正在连接 SSE 服务...');
            this.startStream(connectionId);
        } catch (err) {
            console.error('[SessionMonitor] 创建 SSE 连接失败:', err);
        }
    }

    /**
     * 使用 fetch 建立流式 SSE 连接，避免在 URL 上传递 token
     * @param {string} connectionId - 连接 ID
     */
    async startStream(connectionId) {
        this.abortController = new AbortController();

        try {
            const response = await fetch(`/api/notify/stream?connection_id=${encodeURIComponent(connectionId)}`, {
                method: 'GET',
                headers: {
                    'Accept': 'text/event-stream'
                },
                cache: 'no-store',
                signal: this.abortController.signal
            });

            if (!response.ok) {
                throw new Error(`SSE 连接失败: HTTP ${response.status}`);
            }

            if (!response.body) {
                throw new Error('浏览器不支持流式响应');
            }

            console.log('[SessionMonitor] SSE 连接已建立');
            this.reconnectAttempts = 0;

            const reader = response.body.getReader();
            const decoder = new TextDecoder('utf-8');
            let buffer = '';

            while (true) {
                const { value, done } = await reader.read();
                if (done) {
                    throw new Error('SSE 连接已关闭');
                }

                buffer += decoder.decode(value, { stream: true });
                const chunks = buffer.split('\n\n');
                buffer = chunks.pop() || '';

                chunks.forEach(chunk => this.processSseChunk(chunk));
            }
        } catch (err) {
            if (err && err.name === 'AbortError') {
                return;
            }

            console.error('[SessionMonitor] SSE 连接错误:', err);
            this.handleError();
        }
    }

    /**
     * 解析 SSE 数据块
     * @param {string} chunk - SSE 文本块
     */
    processSseChunk(chunk) {
        const dataLines = chunk
            .split('\n')
            .filter(line => line.startsWith('data:'))
            .map(line => line.slice(5).trim());

        if (!dataLines.length) {
            return;
        }

        try {
            const data = JSON.parse(dataLines.join('\n'));
            this.handleMessage(data);
        } catch (err) {
            console.error('[SessionMonitor] 解析消息失败:', err);
        }
    }

    /**
     * 处理收到的消息
     * @param {object} data - 消息数据
     */
    handleMessage(data) {
        console.log('[SessionMonitor] 收到消息:', data);

        switch (data.type) {
            case 'session_kicked':
                this.handleSessionKicked(data);
                break;
            case 'heartbeat':
                // 心跳消息，保持连接活跃
                break;
            default:
                console.log('[SessionMonitor] 未知消息类型:', data.type);
        }
    }

    /**
     * 处理会话被踢出事件
     * @param {object} data - 消息数据
     */
    handleSessionKicked(data) {
        console.warn('[SessionMonitor] 检测到账号在其他设备登录，非本人操作请及时修改密码。');
        
        // 断开 SSE 连接
        this.disconnect();

        // 清理本地缓存的用户信息
        localStorage.removeItem('token');
        localStorage.removeItem('user_info');
        sessionStorage.removeItem('token');

        // 显示提示信息
        const message = data.message || '账号在其他设备登录，非本人操作请及时修改密码。';
        
        // 使用全局的 showToast 显示提示（如果存在）
        if (typeof showToast === 'function') {
            showToast(message, 'warning', 5000);
        } else {
            alert(message);
        }

        // 延迟跳转到登录页，给用户时间看到提示
        setTimeout(() => {
            window.location.href = '/login';
        }, 2000);
    }

    /**
     * 处理连接错误
     */
    handleError() {
        if (this.abortController) {
            this.abortController.abort();
            this.abortController = null;
        }

        if (this.isManualClose) {
            return;
        }

        // 如果未超过重连次数，尝试重连
        if (this.reconnectAttempts < this.maxReconnectAttempts) {
            this.reconnectAttempts++;
            console.log(`[SessionMonitor] 尝试重连 (${this.reconnectAttempts}/${this.maxReconnectAttempts})...`);
            
            setTimeout(() => {
                this.connect();
            }, this.reconnectDelay);
        } else {
            console.error('[SessionMonitor] 重连失败，已达到最大重连次数');
        }
    }

    /**
     * 断开 SSE 连接
     */
    disconnect() {
        this.isManualClose = true;

        if (this.abortController) {
            this.abortController.abort();
            this.abortController = null;
            console.log('[SessionMonitor] SSE 连接已断开');
        }
    }

    /**
     * 生成唯一的连接 ID
     * @returns {string}
     */
    generateConnectionId() {
        return `conn_${Date.now()}_${Math.random().toString(36).substring(2, 15)}`;
    }

    /**
     * 销毁监控器
     */
    destroy() {
        this.disconnect();
        this.token = null;
        this.reconnectAttempts = 0;
        this.isManualClose = false;
    }
}

// 创建全局实例
window.sessionMonitor = new SessionMonitor();

// 页面卸载时清理
window.addEventListener('beforeunload', () => {
    if (window.sessionMonitor) {
        window.sessionMonitor.disconnect();
    }
});
