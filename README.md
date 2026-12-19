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
  接入自己的 Agent 或配置 API，就能联网搜你关心的话题。灵感和草稿保存在这台电脑上。
</p>

<p align="center">
  <a href="#安装桌面版">安装桌面版</a>　·　<a href="#接入自己的-agent">接入自己的 Agent</a>　·　<a href="#自己配置-api">自己配置 API</a>　·　<a href="#常见问题">常见问题</a>
</p>

## 没有方向，先看看大家在问什么

打开 **找灵感**，就能翻看从视频、帖子和评论里整理出的灵感卡。感兴趣就 **收入卡册**，想换个方向就点 **再抽一张**。

想找一批新点子？选好[联网方式](#联网搜自己的话题)，就能搜自己关心的话题。

- **还没想好搜什么**，点 **让 Agent 搜**，话题留空，把任务复制给自己的 Agent。它会从近 30 天讨论较多的公开话题里找灵感。
- **有个大致方向**，可以问 Agent「租房搬家时，大家最怕什么麻烦？」用 API 的话，点 **联网搜灵感**，输入关键词，直接在工作台里看原帖和评论。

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

也可以先找一位博主，手工给一条视频配份清单。看看有多少观众点开，再问问博主，下一条视频还愿不愿意用。把结果记在 **创作草稿** 里，按 `Ctrl+L`（Mac 用 `⌘L`）随时从 **本机档案** 找回来。

<details>
<summary>展开看实际操作动图 · 抽卡、看依据、磨想法</summary>

**找灵感**　还没想好搜什么，直接点 **再抽一张**。有意思的卡片可以先 **收入卡册**。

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
3. 按 `Ctrl+K` 搜「挂件」，点 **看依据 → 去磨想法**。要搜新话题，按 `Ctrl+,` 选择自己的 Agent 或 API。

程序未做代码签名，请核对发布来源和 [SHA-256 校验文件](https://github.com/zoeyz3/idea-workbench/releases/download/v0.3.1-windows.1/IdeaWorkbench-0.3.1-Windows-x64.zip.sha256)。如果提示缺少组件，可以从微软安装 [WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/) 或 [.NET Framework 4.8](https://dotnet.microsoft.com/download/dotnet-framework/net48)。升级时先退出，解压新版到新文件夹，重新复制 Agent 指令。

### macOS 13 及以上 · Apple 芯片

1. [下载灵感工作台 0.3.1（DMG）](https://github.com/zoeyz3/idea-workbench/releases/download/v0.3.1/IdeaWorkbench-0.3.1-macOS-arm64.dmg)，双击下载好的文件。
2. 把左侧的 **灵感工作台** 拖到右侧的 **Applications（应用程序）** 文件夹。复制完成后，在访达里推出安装镜像。
3. 在访达按 `⌘⇧A` 打开「应用程序」，双击 **灵感工作台**。应用已内置运行环境和 Agent 工具，无需安装 Python、配置终端或启动浏览器。

> **首次打开**　此版本仅在本机签名，未经 Apple Developer ID 签名或公证。若 macOS 提示无法验证开发者，请先核对下载来源和[校验文件](https://github.com/zoeyz3/idea-workbench/releases/download/v0.3.1/IdeaWorkbench-0.3.1-macOS-arm64.dmg.sha256)，确认信任后再参考 [Apple 的官方说明](https://support.apple.com/zh-cn/guide/mac-help/mh40616/mac)。若系统提示有恶意软件或文件损坏，请停止安装。

**从旧版升级**　先退出旧版，再复制新版。以前安装在 `~/Applications` 的用户也可以把新版拖到原位置。请从刚安装的位置打开应用，避免误开旧版。替换应用会保留本机账号、密钥和草稿。

## 联网搜自己的话题

点首页底部的 **接入方式**，或按 `Ctrl+,`（Mac 用 `⌘,`）打开设置。下面两种方式选一种就行，以后也能切换。查找已经保存的卡片用顶部搜索框，翻卡、整理白板和写草稿都可以离线完成。

| 你想怎么用 | 需要准备什么 | 在哪儿搜 |
| --- | --- | --- |
| **[接入自己的 Agent](#接入自己的-agent)**（默认） | 能在这台电脑上执行命令并联网搜索的 Agent。工作台里不用填密钥 | 点 **让 Agent 搜**，把任务复制给 Agent，由它搜索并把卡片写回工作台 |
| **[自己配置 API](#自己配置-api)** | 用 Monid 搜原文。想让 AI 提炼灵感或做调研，再配模型密钥 | 点 **联网搜灵感**，直接在应用里检索或生成卡片 |

## 接入自己的 Agent

你需要一个能在这台电脑上运行终端命令的 Agent，例如 Codex 本地会话。工作台会自动填入命令路径（Windows 用 PowerShell 调用 `idea.exe`，Mac 用 `idea`），**无需手动创建命令行链接或填写 API 密钥**。要搜索新内容，Agent 还需要自己的联网搜索能力。

### 发送一次测试指令

1. 在 **设置 → 接入方式** 选择 **接入自己的 Agent**。从 API 模式切回时，点 **使用自己的 Agent** 确认。
2. 点 **查看接入指引**，或直接按 `Ctrl+Shift+A`（Mac 用 `⌘⇧A`）。核对账号名，点第一步的 **复制**，把整段指令粘贴到本机 Agent 会话并发送。保持指引窗口打开。
3. 回到工作台，看到 **测试通过 · 已收到本机命令** 即可。测试码 10 分钟内有效，只能用一次。测试只确认命令能到达本机账号，不会建立常驻连接或授予新权限。
4. 测试通过后就可以搜新话题了。想先看看 Agent 怎么读卡片，也可以复制指引里的 **试读公开样本**，让它只读分析已有资料。

### 让 Agent 找一批新卡

在 **找灵感 → 让 Agent 搜** 输入「租房搬家时，大家反复抱怨哪些事？他们现在怎么解决？」也可以留空，让 Agent 看看近 30 天讨论较多的公开话题。点 **复制**，把任务发给自己的 Agent。工作台不会自动发送任务。

Agent 导入后，关闭任务面板，按 `Ctrl+L`（Mac 用 `⌘L`）打开 **本机档案** 查看卡片和原文链接。选定草稿后，可点 **让 Agent 调研**，或点 **深挖 → 让 Agent 追查这一格**。导入时工作台会检查链接格式和平台，原话及上下文仍需打开来源核对。

[完整 Agent 接入指南](AGENT_GUIDE.md) · [命令行用法和示例](CLI.md)

## 自己配置 API

想让工作台直接调用数据和模型服务时，打开 **设置 → 接入方式 → 自己配置 API**。此方式无需安装 Agent。

### 选择账号和供应商

默认账号 `default` 预设 DeepSeek。已有账号的供应商固定。要换成 OpenAI 或 OpenRouter，点 **＋ 新账号**，填写本机账号名（例如 `studio`），选 **自己配置 API**，再选供应商。每个本机账号有独立的资料库，创建本机账号不会在供应商处注册。

### 填写配置并保存

| 设置项 | 填什么 |
| --- | --- |
| **模型 ID** | 填供应商提供的模型标识，模型需支持 Chat Completions 和 JSON 对象输出。[DeepSeek 官方示例](https://api-docs.deepseek.com/zh-cn/guides/json_mode/)使用 `deepseek-flash`。如果预填的 `deepseek-chat` 不可用，请换成账号支持的模型 ID |
| **Monid API Key** | 在 [Monid 密钥管理页](https://app.monid.ai/access/api-keys) 创建，用于检索公开素材和读取评论 |
| **模型 API Key** | 从所选供应商的控制台创建，只需填一家。可前往 [DeepSeek](https://platform.deepseek.com/api_keys)、[OpenAI](https://platform.openai.com/api-keys) 或 [OpenRouter](https://openrouter.ai/settings/keys) |

只想搜原文时，保留有效的模型 ID，填写 Monid 密钥即可。要联网检索并用 AI 提炼，请填好两把密钥。已有密钥不会回显，留空会保留原值。

首次切换点 **保存并使用 API**，新建账号点 **创建并切换**，之后修改点 **保存设置**。密钥保存在 Windows 凭据管理器或 macOS 钥匙串中。保存、检查或使用密钥时，系统可能要求授权。请勿把密钥发给 Agent、写入仓库或粘贴到命令行参数中。

### 分别验证检索和模型

1. 重新打开 **设置 → 自己配置 API**，点 **检查密钥状态**。这里仅确认本机是否存有密钥。
2. 回到 **找灵感 → 联网搜灵感**，输入 `moving apartments`，点 **搜新灵感 ↗**。打开返回的帖子或视频，看看搬家的人在讨论什么。
3. 已配置模型时，再次打开 **联网搜灵感**，用同一话题点 **联网搜并用 AI 提炼**。查看生成的现象、创作想法和依据。如果只返回原文，检查提示、模型 ID 和账号额度。

联网检索会把查询词或帖子标识发给 Monid。AI 分析会把问题和相关资料发给所选模型供应商，可能产生费用。使用自己的 Agent 时，资料处理方式和费用取决于该 Agent。

## 常见问题

- **为什么首页搜不到新内容？** 顶部搜索框只搜已有灵感。要获取新资料，请按当前接入方式点 **让 Agent 搜** 或 **联网搜灵感**。
- **Agent 没有回执？** 确认 Agent 能执行本机命令、当前账号一致且测试码未过期。点 **重新生成** 后重新发送。如果移动过应用，先退出并从安装位置重新打开，再复制新指令。
- **怎么停用 API？** 在设置中选 **接入自己的 Agent → 使用自己的 Agent**。工作台停止调用自配 API，保留已有密钥和草稿。
- **草稿在哪里？** 按 `Ctrl+L`（Mac 用 `⌘L`）查看本机档案。默认数据库是 `workbench.sqlite3`，Windows 保存在 `%LOCALAPPDATA%\IdeaWorkbench`，Mac 保存在 `~/Library/Application Support/IdeaWorkbench/`。其他账号在同目录的 `accounts/账号名/` 下。SQLite 文件未额外加密，请妥善保管。旧网页试用版保存在浏览器里的草稿不会自动迁移。

[源码构建与桌面版说明](DESKTOP.md) · [命令行参考](CLI.md) · [桌面版与 CLI 代码导航](docs/README.md)
