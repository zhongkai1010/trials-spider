# CreepJS 指纹测试报告（trials-spider）

本文档与仓库内 **`common/browser.py`** 及 **`common/browser_sync.py`** / **`common/browser_asyn.py`** / **`common/browser_edge_sync.py`** / **`common/browser_firefox_sync.py`** 的指纹策略保持同步，用作 CreepJS 手工回归时的检查清单与说明。

---

## 1. 测试对象与入口

| 项目 | 说明 |
|------|------|
| 测试页 | [CreepJS](https://abrahamjuliot.github.io/creepjs/) |
| 协议层 | 若使用 **rebrowser-patches**，勿再叠 `playwright-stealth`（见 `tests/common/browser/rebrowser-patches.md`） |
| 应用层 | UA / Client Hints / 硬件 / WebGL / WebGPU / Worker 一致性与请求头由 `common.browser_fingerprint` 与各 `create_browser*` 模块注入 |

---

## 2. 代码职责划分

| 模块 | 职责摘要 |
|------|----------|
| `common/browser.py` | `BrowserConfig`、CDP 早期脚本、`build_antidetect_init_script_from_config`、Worker/Service Worker 域脚本、Chromium 启动参数与 `DEFAULT_PAGE_HEADERS` |
| `common/browser_sync.py` | Playwright **同步** Chromium：`launch` → `new_context` → `add_init_script` / CDP / Worker 挂钩 |
| `common/browser_asyn.py` | 同上，**异步** API；`geolocation` 支持 dict 解析为 Playwright 字段 |
| `common/browser_edge_sync.py` | `chromium.launch(channel="msedge")`，其余与 `browser_sync` 对齐 |
| `common/browser_firefox_sync.py` | Firefox：`launch` 无 Chromium CDP；仍使用同一套 init 脚本（含 WebGL 等可在 Gecko 上执行的部分） |

---

## 3. 与 CreepJS 维度对齐的实现要点（当前版本）

### 3.1 Client Hints / `userAgentData`

- **`platformVersion`** 仅为内核式单值（如 `10.0.0`、`15.0.0`），**禁止**出现指纹库常见的括号、`|` 范围串或发行代号，否则易被标为 *Lies*。
- **`uaFullVersion` / `fullVersionList`** 与 `align_browser_config_to_chromium_engine` 对齐为 **`主版本.0.0.0`**，降低「高熵构建号」与引擎不一致风险。
- Windows 11 的 `15.x` **仅在** `BrowserConfig.os_platform` 显式包含 `windows 11` / `win11` 等线索时使用，避免「UA 仍为 NT 10.0」与 `platformVersion=15` 矛盾。

### 3.2 WebGL（`hasBadWebGL` 等）

CreepJS 会将 **UNMASKED_VENDOR (37445)**、**UNMASKED_RENDERER (37446)** 与其它 GL 参数、WebGPU、Canvas 等交叉校验。当前实现：

- **主文档** init 脚本与 **Dedicated / Service / Shared Worker** 域脚本中，对 WebGL1 / WebGL2 的 `getParameter` 统一覆盖 **37445、37446**。
- 返回值与 **WebGPU** `requestAdapterInfo()` 的 vendor / device 文案在 **`_webgpu_mock_adapter_vendor_device_json`** 与 **`_webgl_unmasked_vendor_json`** / **`_webgl_unmasked_renderer_json`** 上对齐，避免「GPU 自称 Intel、WebGPU 仍为 SwiftShader 文案」一类矛盾。
- **RENDERER** 字符串不含 PCI 十六进制设备 ID（避免模板化伪造痕迹）。
- 替换后的 **`getParameter`** 显式设置 **`toString`** 为 `function getParameter() { [native code] }`，降低 `hasToStringProxy` 等维度被触发的概率（仍非绝对）。

### 3.3 WebDriver / `chrome` / Worker

- 主文档仍包含 WebDriver 隐藏与 `window.chrome` 等桩（与 rebrowser 补丁分工：补丁偏协议/Worker 底层，此处偏 DOM 与一致性）。
- Chromium 下 Worker 脚本与主线程 **UA、`userAgentData`、硬件、WebGL、WebGPU** 同源生成，减少主线程与 Worker 指纹分裂。

### 3.4 Headless 与 SwiftShader

- **`headless: true`** 时底层仍可能走 SwiftShader 等路径，**`hasBadWebGL` 在无头环境下仍可能为 true**；验收高强度指纹时优先 **`headless: false`** 或按 Playwright 版本选用官方推荐的无头模式并自行复测。
- Linux 等非 Windows/macOS 画像下，WebGL/WebGPU 默认文案会偏向 **SwiftShader/ANGLE(Google)**，与无头/Linux 真机分布更一致。

---

## 4. 建议手工回归步骤

1. 使用目标模块创建浏览器与上下文（例如同步 Chromium：`common.browser_sync`），`BrowserConfig` 填好 `locale`、`timezone`、`user_agent`、`os_platform`（若模拟 Win11 须显式写线索）。
2. 打开 CreepJS，等待 FP 计算完成。
3. 重点查看：**Resistance / Worker / WebGL / Confidence**，以及是否出现与 **`platformVersion`**、**WebGL/WebGPU 不一致** 相关的 *Lies*。
4. 修改配置后重复对比，避免只以单次截图为准（扩展、GPU 驱动、宿主机差异会影响结果）。

---

## 5. 已知限制（非代码缺陷说明）

- CreepJS 与检测脚本持续更新，**无法保证**任意环境下全部维度恒为绿色。
- **音频、Canvas 噪声、WebRTC、字体子集** 等未在本文档逐项展开；若业务站点侧重其中某一维，需另行加测。
- Firefox 路径无 Chromium CDP；**Client Hints / UA 元数据** 与 Chromium 栈行为不完全相同，CreepJS 上部分区块仅作参考。

---

## 6. 变更记录（与实现同步）

| 日期 | 说明 |
|------|------|
| 2026-05-12 | 报告改为「测试说明 + 与代码对照」结构；实现侧补充 WebGL **37445**、**getParameter.toString** 伪装，并与 WebGPU vendor 对齐；Worker 与主文档同源。 |
