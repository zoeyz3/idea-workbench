<h1 align="center">
  <img src="docs/screenshots/app-icon.png" width="64" alt=""><br>
  灵感工作台 · Idea Workbench
</h1>

<p align="center">
  <strong>下一个产品做什么好？</strong><br>
  没灵感时，用灵感工作台从 TikTok、YouTube 和 Reddit 的真实讨论里找产品点子。
</p>

<p align="center">
  <img src="docs/screenshots/idea-workbench-demo.gif" width="800" alt="灵感工作台演示。翻开灵感卡，查看观众追问购买链接的原话，想到做一份视频同款清单，再用四格白板规划怎样验证这个点子。">
</p>

<p align="center">
  <a href="https://github.com/zoeyz3/idea-workbench/releases/download/v0.3.1/IdeaWorkbench-0.3.1-macOS-arm64.dmg"><img src="docs/screenshots/download-mac.svg" width="224" alt="下载 Mac 桌面版（DMG）"></a>
  <a href="https://github.com/zoeyz3/idea-workbench/releases/download/v0.3.1-windows.1/IdeaWorkbench-0.3.1-Windows-x64.zip"><img src="docs/screenshots/download-windows.svg" width="224" alt="下载 Windows 桌面版（ZIP）"></a><br>
  <a href="https://github.com/zoeyz3/idea-workbench/releases/tag/v0.3.1">macOS 13+ · Apple 芯片</a>　·　<a href="https://github.com/zoeyz3/idea-workbench/releases/tag/v0.3.1-windows.1">Windows 10 / 11 · x64</a><br>
  配置 Monid 和模型服务，就能从真实讨论中提炼产品机会。灵感和草稿保存在这台电脑上。
</p>

<p align="center">
  <a href="#安装桌面版">安装桌面版</a>　·　<a href="#接入自己的-agent">接入自己的 Agent</a>　·　<a href="#自己配置-api">自己配置 API</a>　·　<a href="#常见问题">常见问题</a>
</p>

## 没有方向，先看看大家在问什么

打开 **找灵感**，就能翻看从视频、帖子和评论里整理出的灵感卡。感兴趣就 **收入灵感池**，想换个方向就点 **再抽一张**。

点 **搜新灵感**，输入「租房搬家」等话题，或留空探索不同领域。综合探索从 Reddit、YouTube 和 TikTok 的求助、抱怨和变通做法里发现问题，也会从近期和收藏卡片引用的公开原文里提取检索词。选择「直接看平台热门」可单次付费获取一个平台的热门内容，需另行确认。工作台先让模型筛选公开原帖，最多选两条读取评论，再根据入选原文和评论提炼机会。没有具体需求就停止。每批最多调用两次模型。每张卡片区分用户的具体困扰和待验证的产品假设。点 **看依据** 可以核对原文与链接。

启用自动准备后，抽到剩余 5 张或更少时，工作台会在后台准备下一批。你可以继续浏览和收藏。每次最多预备一批，模型可能计费。可随时在设置中关闭自动准备。

## 视频在讲游戏，观众却在问挂件

刷到一条游戏推荐，看到一个很喜欢的 Switch 挂件。博主没提在哪儿买，你会不会也去翻评论？

在工作台按 `Ctrl+K`（Mac 用 `⌘K`）搜「挂件」，点 **看依据**，就能看到演示里这张卡引用的 **2 条视频、3 条评论**。下面是其中两条的中文意译。

> 好喜欢你的保护壳，在哪里买的？<br>
> —— [游戏推荐视频](https://www.tiktok.com/@cozycornerkai/video/7715221492128156942)下的留言

> 那些挂件是在哪里买的？太可爱了。<br>
> —— [老相机视频](https://www.tiktok.com/@matchasoho/video/7713790491594099981)下的留言

一条问保护壳，一条问挂件。**能不能让观众一眼就找到视频里这些东西的购买链接？**

这就是演示里「视频同款清单」的由来。博主把视频里出现的物品和购买链接放进一张清单，观众点开就能找，博主也省得一遍遍回同一个问题。

## 有人问链接，就值得做一个产品吗？

点 **去磨想法**，把草稿标题改成「视频同款清单」。下面是我们在四格白板上写的例子。每一格都能改，也能点 **深挖** 继续查。

![视频同款清单的四格白板。观众在问什么，置顶评论够不够用，有人会不会只是好奇，以及怎样用一条视频试一试。](docs/screenshots/same-items-board.webp)

在 **现有方案与竞品** 这一格，可以接着查「博主把链接放在置顶评论里，大家还会问吗？」如果这样就够方便，博主可能用不着一个新工具。

也可以先找一位博主，手工给一条视频配份清单。看看有多少观众点开，再问问博主，下一条视频还愿不愿意用。把结果记在 **想法笔记** 里，按 `Ctrl+L`（Mac 用 `⌘L`）随时从 **本机档案** 找回来。

<details>
<summary>展开看实际操作动图 · 抽卡、看依据、磨想法</summary>

**找灵感**　还没想好搜什么，直接点 **再抽一张**。有意思的卡片可以先 **收入灵感池**。

![找灵感首页，点再抽一张，翻看不同的灵感卡](docs/screenshots/discover.gif)

**看依据**　对照观众原话和中文意译，打开原视频看看他们说的是什么。

![看依据面板中的原视频入口、采集日期、评论原文和中文意译](docs/screenshots/evidence.gif)

**磨想法**　这张卡原本建议拍一期挂件视频。你可以沿着这个方向写脚本，也可以像演示里那样，换成自己想做的产品。

![从挂件卡进入四格白板，点深挖展开单个问题](docs/screenshots/board.gif)

</details>

## 安装桌面版

### Windows 10 / 11 · x64

1. [下载 Windows 版 ZIP（约 12 MB）](https://github.com/zoeyz3/idea-workbench/releases/download/v0.3.1-windows.1/IdeaWorkbench-0.3.1-Windows-x64.zip)。右键压缩包，选 **全部解压**。
2. 打开解压后的文件夹，双击 **`IdeaWorkbench.exe`**。保留整个文件夹，`idea.exe` 是给 Agent 和终端用的工具。
3. 按 `Ctrl+K` 搜「挂件」，点 **看依据 → 去磨想法**。要搜新话题，按 `Ctrl+,` 配置 Monid 和模型。

程序未做代码签名，请核对发布来源和 [SHA-256 校验文件](https://github.com/zoeyz3/idea-workbench/releases/download/v0.3.1-windows.1/IdeaWorkbench-0.3.1-Windows-x64.zip.sha256)。如果提示缺少组件，可以从微软安装 [WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/) 或 [.NET Framework 4.8](https://dotnet.microsoft.com/download/dotnet-framework/net48)。升级时先退出，解压新版到新文件夹，重新复制 Agent 指令。

### macOS 13 及以上 · Apple 芯片

1. [下载灵感工作台 0.3.1（DMG）](https://github.com/zoeyz3/idea-workbench/releases/download/v0.3.1/IdeaWorkbench-0.3.1-macOS-arm64.dmg)，双击下载好的文件。
2. 把左侧的 **灵感工作台** 拖到右侧的 **Applications（应用程序）** 文件夹。复制完成后，在访达里推出安装镜像。
3. 在访达按 `⌘⇧A` 打开「应用程序」，双击 **灵感工作台**。应用已内置运行环境和 Agent 工具，无需安装 Python、配置终端或启动浏览器。

> **首次打开**　此版本仅在本机签名，未经 Apple Developer ID 签名或公证。若 macOS 提示无法验证开发者，请先核对下载来源和[校验文件](https://github.com/zoeyz3/idea-workbench/releases/download/v0.3.1/IdeaWorkbench-0.3.1-macOS-arm64.dmg.sha256)，确认信任后再参考 [Apple 的官方说明](https://support.apple.com/zh-cn/guide/mac-help/mh40616/mac)。若系统提示有恶意软件或文件损坏，请停止安装。

**从旧版升级**　先退出旧版，再复制新版。以前安装在 `~/Applications` 的用户也可以把新版拖到原位置。请从刚安装的位置打开应用，避免误开旧版。替换应用会保留本机账号和草稿。Mac 从钥匙串版升级后，请重新填写一次密钥。

## 联网搜自己的话题

本节介绍当前源码构建。上方下载链接对应已发布的旧版，界面会有所不同。

首次启动可选择 **先离线看看**。需要联网时，在设置中填好两个服务，点 **保存并启用**。已保存为本机文件的密钥可以留空沿用。首次联网搜索时才会验证服务是否可用。

1. **找灵感** 中的顶部输入框只搜索本机。点 **搜新灵感** 才会提交话题，查询时可关闭面板继续浏览。相同话题、原文、提示词和模型配置的结果可直接复用。没有足够证据时，原文保存在本机档案。
2. **磨想法** 中点 **验证想法**，确认后围绕痛点、替代方案、反面证据和切入假设进行分析。点 **深挖** 可只追查某一格。
3. **灵感池** 分别保存原始灵感卡和你主动收藏的想法。

## 接入自己的 Agent

日常使用无需接入。若想深入追问，在 **磨想法** 中点 **交给 Agent 深入研究**，把只读指令发送给能执行本机命令的 Agent。**设置 → 高级设置 → Agent 与 CLI 接入文档** 提供完整命令路径和公开样本。

[接入说明](AGENT_GUIDE.md) · [命令行用法](CLI.md)

## 自己配置 API

设置中的两个服务分别负责采集和提炼。若本机已保存另一家模型供应商的密钥，优先在高级设置中新建账号，以免混用。每个本机账号都有独立资料库。

| 设置项 | 填什么 |
| --- | --- |
| **模型 ID** | 填供应商提供的模型标识，模型需支持 Chat Completions 和 JSON 对象输出。[DeepSeek 官方示例](https://api-docs.deepseek.com/zh-cn/guides/json_mode/)使用 `deepseek-flash`。如果预填的 `deepseek-chat` 不可用，请换成账号支持的模型 ID |
| **Monid API Key** | 在 [Monid 密钥管理页](https://app.monid.ai/access/api-keys) 创建，用于检索公开素材和读取评论 |
| **模型 API Key** | 从所选供应商的控制台创建，只需填一家。可前往 [DeepSeek](https://platform.deepseek.com/api_keys)、[OpenAI](https://platform.openai.com/api-keys) 或 [OpenRouter](https://openrouter.ai/settings/keys) |

数据保存在本机，Mac 在各账号的 credentials 目录中明文保存密钥，仅限当前系统用户读写。同一用户下的其他程序可能读取，分享账号目录时请排除该目录。Windows 使用凭据管理器。联网时，检索词和原帖标识发给 Monid，话题和相关材料会发给模型服务商。普通搜索和自动准备只用 Monid 零报价接口，可能消耗免费额度。桌面端直接取平台热门需要单独确认一次费用。模型服务可能产生费用。验证草稿时，请留意将发送的内容。不要将密钥发给 Agent。

## 常见问题

- **如何停止联网？** 在设置中点 **暂停联网**，保留原有密钥和草稿。若只想手动搜，取消自动准备下一批并保存设置即可。
- **为什么没有新卡？** 结果可能重复、缺少明确需求或模型输出没有有效引用。如果原文已经采集，可在 **本机档案** 打开该批原文，按需提炼。
- **草稿在哪里？** 按 `Ctrl+L`（Mac 用 `⌘L`）查看本机档案。默认数据库是 `workbench.sqlite3`，Windows 保存在 `%LOCALAPPDATA%\IdeaWorkbench`，Mac 保存在 `~/Library/Application Support/IdeaWorkbench/`。其他账号在同目录的 `accounts/账号名/` 下。SQLite 文件未额外加密，请妥善保管。旧网页试用版保存在浏览器里的草稿不会自动迁移。

[源码构建与桌面版说明](DESKTOP.md) · [命令行参考](CLI.md) · [桌面版与 CLI 代码导航](docs/README.md)
