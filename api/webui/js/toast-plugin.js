// Toast插件 - 可复用的Toast组件
const ToastPlugin = {
    install(app) {
        // 创建Toast容器元素
        const existingContainer = document.querySelector('.toast-container');
        const toastContainer = existingContainer || document.createElement('div');
        if (!existingContainer) {
            toastContainer.className = 'toast-container';
            toastContainer.style.position = 'fixed';
            toastContainer.style.top = '5rem';
            toastContainer.style.left = '0';
            toastContainer.style.right = '0';
            toastContainer.style.zIndex = '999999';
            toastContainer.style.pointerEvents = 'auto';
            toastContainer.style.width = '100%';
            toastContainer.style.padding = '0 0.25rem';
            toastContainer.style.boxSizing = 'border-box';
            toastContainer.style.display = 'flex';
            toastContainer.style.flexDirection = 'column';
            toastContainer.style.alignItems = 'center';
            // 确保容器添加到body的最后，这样它在最上层
            document.body.appendChild(toastContainer);
        }
        
        let counter = 0;
        
        // 移除Toast函数 - 提取到外部避免重复创建
        function removeToast(toastId) {
            const toast = toastContainer.querySelector(`[data-toast-id="${toastId}"]`);
            if (toast) {
                toast.style.transform = 'translateY(-100%) scale(0.95)';
                toast.style.opacity = '0';
                setTimeout(() => {
                    toast.remove();
                    // 当所有toast都被移除时，重置counter避免无限增长
                    if (toastContainer.children.length === 0) {
                        counter = 0;
                    }
                }, 300);
            }
        }
        
        // 提供全局方法
        app.config.globalProperties.$toast = {
            success: function(message, options = {}) {
                return showToast(message, 'success', options);
            },
            error: function(message, options = {}) {
                return showToast(message, 'error', options);
            },
            warning: function(message, options = {}) {
                return showToast(message, 'warning', options);
            },
            info: function(message, options = {}) {
                return showToast(message, 'info', options);
            },
            // 显示加载中toast，不会自动消失，返回关闭函数
            loading: function(message, options = {}) {
                return showToast(message, 'info', { ...options, duration: 0, showSpinner: true });
            },
            // 根据ID关闭指定toast
            close: function(toastId) {
                removeToast(toastId);
            },
            clear: function() {
                while (toastContainer.firstChild) {
                    toastContainer.removeChild(toastContainer.firstChild);
                }
                counter = 0;
            }
        };
        
          // 提供给 Composition API 使用
        app.provide('toast', app.config.globalProperties.$toast);
        
        // 显示Toast的核心函数
        function showToast(message, type = 'success', options = {}) {
            const id = ++counter;
            // 使用 !== undefined 判断，支持 duration: 0
            const duration = options.duration !== undefined ? options.duration : 2000;
            
            // 创建Toast元素
            const toastElement = document.createElement('div');
            toastElement.className = `rounded-xl shadow-2xl flex items-center transition-all duration-300 ease-out transform opacity-0 scale-95`;
            toastElement.style.transform = 'translateY(-100%) scale(0.95)';
            toastElement.style.opacity = '0';
            toastElement.style.position = 'relative';
            toastElement.style.zIndex = '1000000';
            toastElement.style.transition = 'all 0.3s cubic-bezier(0.4, 0, 0.2, 1)';
            toastElement.style.boxShadow = '0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04)';
            toastElement.style.pointerEvents = 'auto';
            toastElement.style.margin = '0 auto 0.75rem auto';
            toastElement.style.width = 'auto';
            toastElement.style.maxWidth = '100%';
            toastElement.style.display = 'flex';
            toastElement.style.whiteSpace = 'nowrap';
            toastElement.style.padding = '0.75rem 1.25rem';
            toastElement.style.overflow = 'visible';
            
            // 设置样式和图标
            let bgColor, textColor, iconClass;
            switch (type) {
                case 'success':
                    bgColor = 'bg-green-500';
                    textColor = 'text-white';
                    iconClass = 'fas fa-check-circle';
                    break;
                case 'error':
                    bgColor = 'bg-red-500';
                    textColor = 'text-white';
                    iconClass = 'fas fa-exclamation-circle';
                    break;
                case 'warning':
                    bgColor = 'bg-yellow-500';
                    textColor = 'text-white';
                    iconClass = 'fas fa-exclamation-triangle';
                    break;
                case 'info':
                default:
                    bgColor = 'bg-blue-500';
                    textColor = 'text-white';
                    iconClass = 'fas fa-info-circle';
                    break;
            }
            
            toastElement.classList.add(bgColor, textColor);
            
            // 设置Toast ID
            toastElement.dataset.toastId = id;
            
            // 设置内容（支持loading spinner）
            const showSpinner = options.showSpinner || false;
            
            const iconEl = document.createElement('i');
            iconEl.className = showSpinner
                ? 'fas fa-spinner fa-spin w-5 h-5 mr-2 flex items-center justify-center'
                : `${iconClass} w-5 h-5 mr-2 flex items-center justify-center`;
            
            const messageEl = document.createElement('span');
            messageEl.className = 'flex items-center';
            messageEl.style.whiteSpace = 'nowrap';
            messageEl.style.overflow = 'visible';
            messageEl.style.flexShrink = '0';
            messageEl.textContent = message == null ? '' : String(message);
            
            const closeBtn = document.createElement('button');
            closeBtn.className = 'ml-2 text-white/80 hover:text-white transition-colors flex items-center justify-center';
            closeBtn.type = 'button';
            
            const closeIcon = document.createElement('i');
            closeIcon.className = 'fas fa-times';
            closeBtn.appendChild(closeIcon);
            
            toastElement.appendChild(iconEl);
            toastElement.appendChild(messageEl);
            toastElement.appendChild(closeBtn);
            
            // 添加关闭事件
            closeBtn.addEventListener('click', () => {
                removeToast(id);
            });
            
            // 添加到容器
            toastContainer.appendChild(toastElement);
            
            // 初始动画
            setTimeout(() => {
                toastElement.style.transform = 'translateY(0) scale(1)';
                toastElement.style.opacity = '1';
            }, 10);
            
            // 自动移除（duration为0时不自动移除）
            if (duration > 0) {
                setTimeout(() => {
                    removeToast(id);
                }, duration);
            }
            
            // 返回toast ID，用于手动关闭
            return id;
        }
        
        // 添加Toast样式到head中（仅保留必要的非Tailwind样式）
        const styleId = 'toast-plugin-style';
        const existingStyle = document.getElementById(styleId);
        if (!existingStyle) {
            const style = document.createElement('style');
            style.id = styleId;
            style.textContent = `
                /* Toast 样式 - 强制最高层级 */
                [data-toast-id] {
                    z-index: 9999999 !important;
                    position: relative !important;
                }
                
                .toast-container {
                    z-index: 999999 !important;
                    position: fixed !important;
                    pointer-events: auto !important;
                }
            `;
            document.head.appendChild(style);
        }
    }
};

// 如果在浏览器环境中直接使用
if (typeof window !== 'undefined') {
    // 在Vue 3中，我们不需要自动注册插件，用户会手动在应用实例上调用use()
}

// 如果使用ES模块
if (typeof module !== 'undefined' && module.exports) {
    module.exports = ToastPlugin;
} else if (typeof exports !== 'undefined') {
    exports.ToastPlugin = ToastPlugin;
} else if (typeof define === 'function' && define.amd) {
    define([], function() {
        return ToastPlugin;
    });
}
