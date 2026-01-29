# 与 common.browser 中 create_browser_context 的 add_init_script 一致
from dataclasses import dataclass
from typing import List


ANTIDETECT_INIT_SCRIPT = """
// ============ WebDriver 反检测脚本 ============
// 注意：这个脚本在 CDP 注入之后执行，作为双重保护

// 1. 移除 webdriver 标识（关键：必须设置为 false，不能是 undefined）
const webdriverDesc = Object.getOwnPropertyDescriptor(navigator, 'webdriver');
if (!webdriverDesc || webdriverDesc.get) {
    Object.defineProperty(navigator, 'webdriver', {
        get: () => false,
        configurable: true,
        enumerable: false
    });
}

// 2. 删除 webdriver 属性（多种方式）
try {
    delete navigator.__proto__.webdriver;
    delete navigator.webdriver;
    if (window.navigator) {
        delete window.navigator.webdriver;
    }
} catch (e) {}

// 3. 防止通过 Object.prototype 检测
Object.defineProperty(Object.prototype, '__webdriver', {
    get: () => false,
    configurable: true,
    enumerable: false
});

// 4. 修改 window.navigator.webdriver（如果存在）
if (window.navigator.webdriver !== undefined) {
    delete window.navigator.webdriver;
}

// 5. 删除 __webdriver_evaluate, __selenium_unwrapped, __webdriver_script_fn 等特征
Object.keys(window).forEach(key => {
    if (key.toLowerCase().includes('selenium') ||
        key.toLowerCase().includes('webdriver') ||
        key.toLowerCase().includes('driver')) {
        try {
            delete window[key];
        } catch (e) {}
    }
});

// 6. 修改 Chrome 对象（添加完整的 chrome 对象）
window.chrome = {
    runtime: {},
    loadTimes: function() {
        return {
            commitLoadTime: Date.now() / 1000,
            connectionInfo: 'http/1.1',
            finishDocumentLoadTime: Date.now() / 1000,
            finishLoadTime: Date.now() / 1000,
            firstPaintAfterLoadTime: 0,
            firstPaintTime: Date.now() / 1000,
            navigationType: 'Other',
            npnNegotiatedProtocol: 'unknown',
            requestTime: Date.now() / 1000,
            startLoadTime: Date.now() / 1000,
            wasAlternateProtocolAvailable: false,
            wasFetchedViaSpdy: false,
            wasNpnNegotiated: false
        };
    },
    csi: function() {
        return {
            startE: Date.now(),
            onloadT: Date.now(),
            pageT: Date.now(),
            tran: 15
        };
    },
    app: { isInstalled: false }
};

// 7. 修改 permissions（处理 Notification）
const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) => {
    if (parameters.name === 'notifications') {
        if (typeof window.Notification !== 'undefined') {
            return Promise.resolve({ state: window.Notification.permission || 'default' });
        }
        return Promise.resolve({ state: 'default' });
    }
    return originalQuery(parameters);
};

// 9. 修改 navigator.languages
Object.defineProperty(navigator, 'languages', {
    get: () => ['zh-CN', 'zh', 'en', 'en-US'],
    configurable: true
});

// 10. 防止通过 document.$cdc_ 或 document.$chrome_asyncScriptInfo 检测
Object.defineProperty(document, '$cdc_', { get: () => undefined, configurable: true });
Object.defineProperty(document, '$chrome_asyncScriptInfo', { get: () => undefined, configurable: true });

// 11. 防止通过 window.navigator.driver 检测
if (window.navigator.driver) {
    delete window.navigator.driver;
}

// 12. 再次确认 webdriver 为 false
Object.defineProperty(navigator, 'webdriver', {
    get: () => false,
    configurable: true,
    enumerable: false,
    writable: false
});

// 13. 重写 Object.getOwnPropertyDescriptor 来隐藏 webdriver 的描述符
const originalGetOwnPropertyDescriptor = Object.getOwnPropertyDescriptor;
Object.getOwnPropertyDescriptor = function(obj, prop) {
    if (obj === navigator && (prop === 'webdriver' || prop === 'WebDriver')) {
        return { value: false, writable: false, enumerable: false, configurable: true };
    }
    return originalGetOwnPropertyDescriptor.call(this, obj, prop);
};

// 14. 重写 Object.getOwnPropertyNames 来隐藏 webdriver
const originalGetOwnPropertyNames = Object.getOwnPropertyNames;
Object.getOwnPropertyNames = function(obj) {
    const names = originalGetOwnPropertyNames.call(this, obj);
    if (obj === navigator) {
        return names.filter(name => name !== 'webdriver' && name !== 'WebDriver');
    }
    return names;
};

// 15. 重写 Object.keys 来隐藏 webdriver
const originalKeys = Object.keys;
Object.keys = function(obj) {
    const keys = originalKeys.call(this, obj);
    if (obj === navigator) {
        return keys.filter(key => key !== 'webdriver' && key !== 'WebDriver');
    }
    return keys;
};

// 16. 防止通过 'webDriver' (驼峰命名) 检测
if ('webDriver' in navigator) {
    Object.defineProperty(navigator, 'webDriver', { get: () => false, configurable: true, enumerable: false });
}
// 17. 防止通过 'WebDriver' 检测
if ('WebDriver' in navigator) {
    Object.defineProperty(navigator, 'WebDriver', { get: () => false, configurable: true, enumerable: false });
}
"""


@dataclass
class BrowserConfig:
    """浏览器配置"""

    """是否无头模式运行浏览器"""
    headless: bool = True

    """浏览器慢速模式延迟（毫秒）"""
    slow_mo: int = 500

    """页面超时时间（毫秒）"""
    page_timeout: int = 60000

    """视口宽度（像素）"""
    viewport_width: int = 1920

    """视口高度（像素）"""
    viewport_height: int = 1080

    """语言环境"""
    locale: str = "zh-CN"

    """时区"""
    timezone: str = "Asia/Shanghai"

    """权限"""
    permissions: List[str] = ["geolocation"]
