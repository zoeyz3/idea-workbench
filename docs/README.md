# 桌面版与 CLI 代码导航

[下载安装](../README.md#安装桌面版) · [Agent 接入](../AGENT_GUIDE.md) · [命令行](../CLI.md) · [构建与测试](../DESKTOP.md)

Mac 和 Windows 共用一套界面与 Python 引擎。桌面窗口通过标准输入输出调用引擎，Agent 通过 CLI 读写同一份本机档案。

## 修改功能

| 功能 | 入口 |
| --- | --- |
| 桌面界面与动效 | [页面模板](../desktop/ui/theme.html) · [样式](../desktop/ui/design.css) · [页面构建](../desktop/render.py) |
| 找灵感与查看依据 | [卡片](../desktop/ui/app.js) · [联网搜索](../desktop/ui/live.js) · [操作](../desktop/ui/controls.js) |
| 磨想法与灵感池 | [四格白板](../desktop/ui/board.js) · [草稿与收藏](../desktop/ui/notes.js) |
| 设置与 Agent | [接入方式](../desktop/ui/access.js) · [接入指引](../desktop/ui/guide.js) · [本机回执与导入](../desktop/agent.py) |
| 本机通信与命令 | [界面通信](../desktop/ui/frontend.js) · [引擎](../desktop/engine.py) · [CLI](../cli.py) |
| 账号、密钥与数据 | [账号](../accounts.py) · [系统凭据](../secrets_local.py) · [数据库](../storage/db.py) · [草稿同步](../desktop/store.py) |
| 检索与采集 | [原文与评论](../providers/collector.py) · [Monid](../providers/monid.py) · [预算配置](../config/research.json) |
| 选定想法后继续调研 | [调研流程](../research/flow.py) · [筛选](../research/filter.py) · [来源计数](../research/sources.py) · [版本管理](../research/workspace.py) |
| 模型与提示词 | [模型调用](../models/writer.py) · [灵感卡](../prompts/radar.txt) · [四格调研](../prompts/board.txt) |
| Windows 构建 | [窗口](../desktop/windows/Workbench.cs) · [消息通道](../desktop/windows/bridge.js) · [打包](../desktop/windows/build.py) |
| Mac 构建 | [窗口](../desktop/main.swift) · [引擎打包](../desktop/package-engine.sh) · [应用构建](../desktop/build.sh) · [DMG](../desktop/dmg.py) |

## 设计原则

- **先找灵感，选中后再深入查。** 保留自由搜索，话题和结果随资料更新。卡片突出大家在讨论的现象，给出一个创作方向。用户可以把它改成产品、内容或游戏构想。
- **让人能查到原话。** TikTok、YouTube 和 Reddit 都可以提供依据。把原文、中文意译和创作推测分开，保留可打开的链接。缺失的互动数据保持未知。
- **每格都能单独查。** 分开研究用户的麻烦和现行做法、已有方案和竞品、反面意见、最小验证办法。深挖时保留草稿上下文和已选资料。
- **界面说明当前位置。** 通过导航选中状态、话题标签、当前草稿和展开的侧栏，让用户知道自己正在处理哪条灵感。

## 更新内置样本

[公开资料](../samples/batch.json)和[灵感卡](../samples/findings.json)来自 2026 年 12 月 18 日对游戏和相机话题的采集。它们用于首次浏览、离线演示和测试。联网结果保存在各账号的本机资料库。

每个 `refs` 条目依次记录素材键、评论下标和中文意译。下标为 `null` 时引用标题或文案。修改样本前请核对卡片顺序与已有收藏的对应关系，随后运行[样本回放测试](../test_collector.py)。
