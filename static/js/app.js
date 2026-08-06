/**
 * 健身计划生成器 - 公共 JavaScript
 * 阶段一：Service Worker 注册 + 表单增强
 */

// 注册 Service Worker
if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
        navigator.serviceWorker.register('/static/js/sw.js').catch(() => {
            // 静默失败，不影响核心功能
        });
    });
}

/**
 * 虚拟键盘适配：输入框聚焦时自动滚动到可见区域
 */
document.addEventListener('DOMContentLoaded', () => {
    const inputs = document.querySelectorAll('.form-input');
    inputs.forEach(input => {
        input.addEventListener('focus', () => {
            // 延迟执行确保键盘已弹出
            setTimeout(() => {
                input.scrollIntoView({ behavior: 'smooth', block: 'center' });
            }, 300);
        });
    });
});
