---
name: antigravity-update-notifier
description: 检测 Antigravity 客户端本地版本更新，在 Windows 右下角弹出可点击的更新提示框并打开完整更新日志查看器。当用户询问 Antigravity 更新了什么、想预览/测试右下角更新提醒，或想打开更新日志面板时使用。
---

# Antigravity Update Notifier

本插件提供本地版本检测、官方更新日志解析、Windows 右下角可点击提示框、独立详情查看器以及内置 MCP App 面板。

## 可用工具与使用场景

- **`agupdate_check_updates`**：检查本机 `Antigravity.exe` 当前版本号，拉取或读取官方 `https://antigravity.google/docs/changelog.md` 缓存，返回最新版本摘要；若 `show_popup=true` 且发现新版本或显式要求时可联动弹窗。
- **`agupdate_open_panel`**：在侧边辅助面板或对话中打开「Antigravity 更新日志」交互式 MCP App 面板，便于浏览各产品（App / CLI / IDE / SDK / IDE Extensions）历史版本与修改偏好设置。
- **`agupdate_show_popup`**：立即在屏幕右下角弹出原生高 DPI 更新提示框（支持传入 `version` 与 `from_version` 预览任意版本）。点击提示框中的详情区域或「查看完整更新详情 →」按钮，会直接打开本地独立查看器窗口。
- **`agupdate_open_viewer`**：直接生成并打开本地自包含的独立 HTML 更新详情窗口（`${PLUGIN_DATA}/viewer/release-notes.html`）。

## 回复指南

当用户询问“Antigravity 更新了什么”或要求总结某版本更新时：
1. 调用 `agupdate_check_updates` 获取本地版本号与官方更新条目。
2. 用**简洁的简体中文**分条归纳核心新功能 / 改进（Improvements）与重要修复（Fixes），注明版本号、发布日期与改进/修复总数，并附上官方发布页链接（如有）。
3. 如用户希望直观体验右下角提醒或查看完整清单，可调用 `agupdate_show_popup` 或 `agupdate_open_viewer` / `agupdate_open_panel`。
