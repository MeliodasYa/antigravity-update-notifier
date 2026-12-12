# Antigravity Update Notifier (`antigravity-update-notifier`)

当 Windows 本机 Antigravity 客户端完成更新后，自动在屏幕右下角弹出高 DPI 自适应的可点击悬浮提示框，展示新版亮点与改进/修复计数；点击提示框即可打开离线自包含的独立更新日志查看器窗口。同时内置 Antigravity 侧边栏与辅助面板 MCP App，方便随时检索历史版本与自定义提醒设置。

## 核心功能

1. **自动版本监测**：
   - 通过 Win32 `version.dll` 精确读取 `Antigravity.exe` 的 `FileVersion`。
   - MCP Server 后台线程在启动后及运行期间定时轻量检测；`SessionStart` Hook 同步兜底，并在新版本首次对话顶部展示零 Token 消耗的纯用户可见更新横幅。
2. **右下角可点击更新提示框**：
   - 通过 `pythonw.exe` 无黑框独立进程启动，自动适配 Windows 高 DPI 缩放与任务栏工作区。
   - 悬停暂停自动关闭，点击卡片或「查看完整更新详情 →」立即打开详情查看器。
3. **独立详情查看器 & MCP App 面板**：
   - 支持切换产品线（App / CLI / IDE / SDK / IDE Extensions）、切换近 20 个版本、关键词实时搜索、深浅主题切换及一键复制 Markdown。

## 数据目录

所有状态与缓存保存在 `${PLUGIN_DATA}`（默认：`~/.gemini/antigravity/plugin_data/antigravity-update-notifier/`）：
- `state.json`：已提醒版本、历史升级记录与用户偏好设置
- `changelog_cache.json`：官方 `changelog.md` 解析缓存
- `viewer/release-notes.html`：本地交互式详情查看器
- `plugin.log`：后台运行与弹窗日志
