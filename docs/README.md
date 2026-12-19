# 版本与代码导航

[返回项目首页](../README.md) · [本地版开发方案](本地版开发方案.md)

## 选择版本

| 入口 | 用途 | 数据来源 |
| --- | --- | --- |
| [Windows 桌面版](../README.md#安装桌面版) | 完整解压 ZIP，打开 IdeaWorkbench.exe | 自己的 Agent 或自配 API，档案保存在本机 |
| [Mac 桌面版](../README.md#安装桌面版) | 下载并安装 DMG，打开本机工作台 | 自己的 Agent 或自配 API，档案保存在本机 |
| [浏览器版](../启动工作台.command) | 在 Mac 上启动本地网页服务 | Monid、模型服务和本机 SQLite 档案 |
| [初代单页版](历史版本/初代单页版.html) | 回看早期设计，原文件名为 `agent (1).html` | 旧版浏览器存储和外部服务，仅供归档参考 |

浏览器本地存储中的历史收藏不会自动迁移到桌面版。

## 修改主分支

| 想调整的部分 | 从这里开始 |
| --- | --- |
| 桌面应用和安装包 | [构建说明](../DESKTOP.md) · [Windows 窗口](../desktop/windows/Workbench.cs) · [Windows 打包](../desktop/windows/build.py) · [Mac 窗口](../desktop/main.swift) · [Mac 打包](../desktop/dmg.py) |
| 接入和账号 | [设置面板](../desktop/access.js) · [Agent 接入](../desktop/guide.js) · [CLI](../cli.py) |
| 桌面版卡片与四格 | [卡片](../mvp/app.js) · [四格](../mvp/board.js) · [本机交互](../desktop/frontend.js) |
| 浏览器版启动与接口路由 | [启动脚本](../启动工作台.command) · [服务入口](../launch.py) |
| 浏览器版布局、样式和交互 | [页面](../ui/index.html) · [样式](../ui/app.css) · [交互](../ui/app.js) · [内置示例](../ui/example.json) |
| 检索渠道、调用预算和模型选择 | [检索配置](../config/research.json) |
| Monid 请求与平台字段映射 | [数据源适配](../providers/monid.py) |
| 检索、样本筛选和独立来源计数 | [调研流程](../research/flow.py) · [筛选规则](../research/filter.py) · [来源计数](../research/sources.py) |
| 信号卡与白板生成 | [模型调用](../models/writer.py) · [信号卡提示词](../prompts/radar.txt) · [白板提示词](../prompts/board.txt) |
| 钥匙串、数据库与备份恢复 | [密钥读写](../secrets_local.py) · [数据库](../storage/db.py) |

[本地版开发方案](本地版开发方案.md)记录了早期设计和分阶段计划。核对实际检索次数时，查看检索配置中的 `budgets` 和 `daily_call_budget`，以及灵感池里的运行记录。
