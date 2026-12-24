# Antigravity Update Notifier (`antigravity-update-notifier`)

<p align="center">
  <a href="https://github.com/MeliodasYa/antigravity-update-notifier/releases/latest">
    <img src="https://img.shields.io/github/v/release/MeliodasYa/antigravity-update-notifier?label=Release&color=0071e3" alt="Latest Release" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/github/license/MeliodasYa/antigravity-update-notifier?label=License" alt="License" />
  </a>
  <img src="https://img.shields.io/badge/Design-Apple%20HIG-1d1d1f" alt="Apple HIG" />
  <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11-0078d4" alt="Windows" />
</p>

一款专为 **Google Antigravity** 打造的本地版本更新提醒与日志查看插件：当 Windows 本机客户端更新后，自动在屏幕右下角弹出 Apple HIG 风格的高 DPI 自适应可点击通知卡片，点击即可打开离线自包含的独立更新日志查看器；同时内置 **Apple HIG 风格** 侧边栏 / 辅助面板 MCP App，支持多产品线切换、关键词检索与一键英译中/双语对照。

> Windows update toast notifier, offline Apple HIG release notes viewer, and MCP App changelog panel for Google Antigravity — with zero-token SessionStart banner detection and one-click EN/ZH/Bilingual translation.

## 核心功能

1. **自动版本监测与零 Token 横幅**
   - 通过 Win32 `version.dll` 精确读取 `Antigravity.exe` 的 `FileVersion`。
   - MCP Server 后台线程周期轻量检测；`SessionStart` Hook 同步兜底，在新版本首次对话顶部展示零 Token 消耗的纯用户可见更新横幅。
2. **右下角可点击更新提示框（Apple Dark 通知美学）**
   - 通过 `pythonw.exe` 无黑框独立进程启动，自动适配 Windows 高 DPI 缩放与任务栏工作区。
   - 鼠标悬停自动暂停倒计时，支持弹窗内一键「译 中文 / 原文 EN」，点击卡片或「查看详情 →」直接打开离线更新日志查看器。
3. **离线独立详情查看器 & Apple HIG MCP App 面板**
   - 统一采用 Apple HIG 浅/深双主题设计语言（毛玻璃顶栏、同心圆角分段控件、Inset Grouped 列表、原生 iOS Toggle 开关、`tabular-nums` 等宽数字与线性 SVG 图标）。
   - 支持切换产品线（App / CLI / IDE / SDK / IDE Extensions）、浏览近 20 个版本、中英双语实时搜索与一键复制 Markdown。

## 目录结构

```text
antigravity-update-notifier/
├── assets/logo.svg                    # 插件图标
├── scripts/
│   ├── mcp_server.py                  # 纯 Python stdio MCP Server & MCP App 宿主
│   ├── session_start_hook.py          # SessionStart Hook 版本检测与顶部横幅
│   ├── version_detector.py            # Win32 version.dll 本地版本探测与版本比较
│   ├── changelog_fetcher.py           # 官方 changelog.md 解析与本地缓存
│   ├── translator.py                  # 轻量英译中与术语后处理
│   ├── toast_popup.py                 # 高 DPI 右下角可点击更新弹窗
│   ├── viewer_generator.py            # 离线自包含 Apple HIG 详情查看器生成器
│   ├── updater_core.py                # 更新检测、历史记录与通知编排核心
│   ├── storage.py                     # 状态与缓存原子读写
│   └── test_plugin.py                 # 端到端单元测试套件
├── skills/antigravity-update-notifier/SKILL.md
├── ui/                                # MCP App 前端源码 (TypeScript + Apple HIG CSS) 与 dist/app.html
├── install.ps1                        # Windows 自动适配安装脚本
├── 一键安装.bat                        # Windows 双击一键安装入口
├── install.sh                         # macOS / Linux 自动适配安装脚本
├── hooks.json                         # SessionStart Hook 配置
├── mcp_config.json                    # MCP Server 启动配置
├── plugin.json                        # Antigravity 插件清单
└── LICENSE                            # MIT License
```

## 安装与快速上手

### 方式一：下载 Release 一键安装（推荐，自动适配本机路径）

1. 前往 [**Releases 页面**](https://github.com/MeliodasYa/antigravity-update-notifier/releases/latest) 下载 `antigravity-update-notifier-v*.zip` 并解压到任意临时目录。
2. **Windows**：双击运行 **`一键安装.bat`**（或在 PowerShell 执行 `./install.ps1`），自动安装到 `~/.gemini/config/plugins/antigravity-update-notifier` 并自动探测本机 Python 3 写入配置。
3. **macOS / Linux**：执行 `bash install.sh`。
4. 压缩包已内置预构建好的 `ui/dist/app.html`，无需安装 Node.js 即可直接使用。

### 方式二：从源码克隆安装

```powershell
git clone https://github.com/MeliodasYa/antigravity-update-notifier.git "$env:USERPROFILE\.gemini\config\plugins\antigravity-update-notifier"
cd "$env:USERPROFILE\.gemini\config\plugins\antigravity-update-notifier"
.\install.ps1
```

如需自行修改前端样式或脚本并重新构建单文件 MCP App：

```bash
cd ui
npm install
npm run build
```

## MCP 工具清单

| 工具 | 说明 |
| :--- | :--- |
| `agupdate_check_updates` | 检测本机 Antigravity 版本与官方更新日志差异 |
| `agupdate_show_popup` | 在右下角弹出更新提示框（支持指定版本预览） |
| `agupdate_open_viewer` | 生成并打开离线 Apple HIG 独立更新日志查看器 |
| `agupdate_open_panel` | 打开侧边栏 / 辅助面板 MCP App 交互视图 |

## 数据目录

所有状态与缓存默认保存在 `${PLUGIN_DATA}`（`~/.gemini/antigravity/plugin_data/antigravity-update-notifier/`）：
- `state.json`：已提醒版本、历史升级记录与用户偏好设置
- `changelog_cache.json`：官方 `changelog.md` 解析缓存
- `viewer/release-notes.html`：离线交互式详情查看器
- `plugin.log`：后台运行与弹窗日志

## 运行测试

```bash
python scripts/test_plugin.py
```

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
