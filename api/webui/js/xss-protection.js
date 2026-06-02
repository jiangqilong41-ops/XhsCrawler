/**
 * XSS防护工具函数
 * 用于前端HTML转义和安全处理用户输入
 * 
 * 使用方式:
 * 1. 在HTML中引入: <script src="/html/js/xss-protection.js"></script>
 * 2. 在Vue组件中使用: {{ escapeHtml(userInput) }}
 * 3. 或使用全局方法: window.XSSProtection.escapeHtml(text)
 */

(function(window) {
    'use strict';

    const XSSProtection = {
        /**
         * HTML转义函数 - 防止XSS攻击
         * 将特殊字符转换为HTML实体
         * 
         * @param {string} text - 需要转义的文本
         * @returns {string} 转义后的安全文本
         */
        escapeHtml(text) {
            if (text == null || text === '') {
                return '';
            }
            
            // 转换为字符串
            const str = String(text);
            
            // HTML实体映射表
            const htmlEscapeMap = {
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                '"': '&quot;',
                "'": '&#x27;',
                '/': '&#x2F;',
                '`': '&#x60;',
                '=': '&#x3D;'
            };
            
            return str.replace(/[&<>"'`=\/]/g, function(char) {
                return htmlEscapeMap[char];
            });
        },

        /**
         * 兼容旧页面的输入清理函数
         * 用于普通文本场景，尽量保留原始可读文本，仅在检测到危险内容时转义
         *
         * @param {string} text - 需要清理的文本
         * @returns {string} 可安全展示的文本
         */
        sanitizeInput(text) {
            if (text == null || text === '') {
                return '';
            }

            const str = String(text);
            if (this.isSafeText(str)) {
                return str;
            }

            return this.escapeHtml(str);
        },

        /**
         * 转义HTML属性值
         * 用于在HTML属性中安全显示用户输入
         * 
         * @param {string} text - 需要转义的文本
         * @returns {string} 转义后的安全文本
         */
        escapeAttribute(text) {
            if (text == null || text === '') {
                return '';
            }
            
            const str = String(text);
            
            // 属性值需要额外转义的字符
            return str.replace(/[&<>"'`]/g, function(char) {
                const map = {
                    '&': '&amp;',
                    '<': '&lt;',
                    '>': '&gt;',
                    '"': '&quot;',
                    "'": '&#x27;',
                    '`': '&#x60;'
                };
                return map[char];
            });
        },

        /**
         * 清理URL - 防止javascript:协议注入
         * 
         * @param {string} url - 需要验证的URL
         * @returns {string} 安全的URL或空字符串
         */
        sanitizeUrl(url) {
            if (!url) {
                return '';
            }
            
            const str = String(url).trim().toLowerCase();
            
            // 危险的协议列表
            const dangerousProtocols = [
                'javascript:',
                'data:',
                'vbscript:',
                'file:',
                'about:'
            ];
            
            // 检查是否包含危险协议
            for (const protocol of dangerousProtocols) {
                if (str.startsWith(protocol)) {
                    console.warn('[XSS Protection] 检测到危险URL协议:', url);
                    return '';
                }
            }
            
            return url;
        },

        /**
         * 清理CSS值 - 防止CSS注入
         * 
         * @param {string} cssValue - CSS值
         * @returns {string} 安全的CSS值
         */
        sanitizeCss(cssValue) {
            if (!cssValue) {
                return '';
            }
            
            const str = String(cssValue);
            
            // 移除可能的危险CSS内容
            const dangerous = [
                'expression',
                'javascript:',
                'vbscript:',
                'import',
                '@import',
                'behavior',
                '-moz-binding'
            ];
            
            const lowerStr = str.toLowerCase();
            for (const keyword of dangerous) {
                if (lowerStr.includes(keyword)) {
                    console.warn('[XSS Protection] 检测到危险CSS内容:', cssValue);
                    return '';
                }
            }
            
            return str;
        },

        /**
         * 清理JSON数据 - 递归转义对象中的所有字符串
         * 
         * @param {any} data - 需要清理的数据
         * @returns {any} 清理后的数据
         */
        sanitizeJson(data) {
            if (data == null) {
                return data;
            }
            
            if (typeof data === 'string') {
                return this.escapeHtml(data);
            }
            
            if (Array.isArray(data)) {
                return data.map(item => this.sanitizeJson(item));
            }
            
            if (typeof data === 'object') {
                const sanitized = {};
                for (const key in data) {
                    if (data.hasOwnProperty(key)) {
                        sanitized[key] = this.sanitizeJson(data[key]);
                    }
                }
                return sanitized;
            }
            
            return data;
        },

        /**
         * 验证输入长度
         * 
         * @param {string} text - 输入文本
         * @param {number} maxLength - 最大长度
         * @returns {boolean} 是否有效
         */
        validateLength(text, maxLength = 1000) {
            if (!text) {
                return true;
            }
            return String(text).length <= maxLength;
        },

        /**
         * 验证是否包含危险标签
         * 
         * @param {string} text - 输入文本
         * @returns {boolean} 是否安全
         */
        isSafeText(text) {
            if (!text) {
                return true;
            }
            
            const str = String(text).toLowerCase();
            
            // 危险的HTML标签
            const dangerousTags = [
                '<script',
                '</script>',
                '<iframe',
                '<object',
                '<embed',
                '<link',
                '<style',
                'javascript:',
                'onerror=',
                'onload=',
                'onclick=',
                'onmouseover='
            ];
            
            for (const tag of dangerousTags) {
                if (str.includes(tag)) {
                    console.warn('[XSS Protection] 检测到危险内容:', tag);
                    return false;
                }
            }
            
            return true;
        }
    };

    // 暴露到全局
    window.XSSProtection = XSSProtection;
    window.sanitizeInput = XSSProtection.sanitizeInput.bind(XSSProtection);

    // 如果Vue已加载,添加全局方法
    if (window.Vue && window.Vue.config && window.Vue.config.globalProperties) {
        window.Vue.config.globalProperties.$escapeHtml = XSSProtection.escapeHtml.bind(XSSProtection);
        window.Vue.config.globalProperties.$sanitizeUrl = XSSProtection.sanitizeUrl.bind(XSSProtection);
        window.Vue.config.globalProperties.$isSafeText = XSSProtection.isSafeText.bind(XSSProtection);
    }

    console.log('[XSS Protection] 已加载XSS防护工具');

})(window);
