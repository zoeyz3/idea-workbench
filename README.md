# 灵感工作台 · Idea Workbench

**Mac 桌面版 0.3.0**　从 TikTok、YouTube 和 Reddit 的视频、帖子与评论中找创作灵感。点开卡片核对原话，选中一个想法，用四格白板继续调研，写成短片脚本、游戏点子或作品草稿。

[安装桌面版](#安装桌面版) · [接入自己的 Agent](#接入自己的-agent) · [自己配置 API](#自己配置-api) · [常见问题](#常见问题)

**已经安装？** 打开「灵感工作台」，点击首页底部的 **接入方式**，或按 `⌘,` 打开设置。两种方式选一种即可，每个本机账号会记住自己的选择。

| 使用方式 | 需要准备什么 | 怎么找新灵感 |
| --- | --- | --- |
| **接入自己的 Agent**（默认） | 能在这台 Mac 上运行终端命令的 Agent，例如 Codex 本地会话。工作台无需填写密钥 | 点 **让 Agent 搜**，把任务复制给 Agent，由它搜索并把卡片写回工作台 |
| **自己配置 API** | 用 Monid 检索素材。需要 AI 提炼或调研时，再配模型密钥 | 点 **联网搜灵感**，直接在应用里搜原文或生成灵感卡 |

还没决定用哪种？打开应用就能浏览内置样本，试用四格白板。样本来自历史采集，浏览时不会自动联网。

## 安装桌面版

当前提供源码，尚未发布可直接下载的安装包。以下步骤会在本机生成并安装 `灵感工作台.app`。仓库根目录的 `启动工作台.command` 打开的是旧版浏览器界面。

### 1. 准备 Mac

- **Apple 芯片（M 系列），macOS 13 或更高版本**。可在苹果菜单的「关于本机」查看芯片和系统版本。
- **Python 3.12**。打开「终端」运行 `python3.12 --version`。如果找不到命令，可从 [Python 官网](https://www.python.org/downloads/release/python-31210/) 下载 **macOS 64-bit universal2 installer**。安装后重新打开终端。
- **Apple 命令行工具**。运行 `xcode-select -p`，看到路径即可。尚未安装时运行 `xcode-select --install`，按[苹果的安装说明](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools)完成后再继续。

### 2. 下载并安装

把下面整段复制到「终端」运行，包括首尾的括号。首次安装需要联网下载源码和依赖。命令在临时目录中构建，遇到同名应用会停止，保留原应用。

```sh
(
  set -e
  app="$HOME/Applications/灵感工作台.app"
  if [ -e "$app" ] || [ -L "$app" ]; then
    echo "目标位置已有工作台，本次未覆盖。"
    exit 1
  fi

  tmp="$(mktemp -d)"
  cd "$tmp"
  git clone --depth 1 --branch main https://github.com/zoeyz3/idea-workbench.git
  cd idea-workbench
  python3.12 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt pyinstaller

  export BUILD_DIR="$tmp/build"
  export IDEA_BUILD_TOOLS="$PWD/.venv/lib/python3.12/site-packages"
  ./desktop/build.sh
  mkdir -p "$HOME/Applications"
  ditto "$BUILD_DIR"/release.*/灵感工作台.app "$app"
  codesign --verify --deep --strict "$app"
  echo "安装完成：$app"
)
```

### 3. 打开并试用

看到「安装完成」后，在访达按 `⌘⇧G`，输入 `~/Applications`，按回车，双击 **灵感工作台**。应用内置运行环境，可以关掉终端。当前版本在本机签名，未做 Apple 公证。

第一次可以在顶部搜索「相机」，找到「相机越好，越难好好聚会？」这张卡。点 **看依据** 核对原文，再点 **去磨想法**。四格分别记录真实痛感与现行做法、现有方案与竞品、反面声音和切入假设。点任意一格的 **深挖** 可以单独追问。

## 接入自己的 Agent

工作台内置名为 `idea` 的命令行工具（CLI）。Agent 通过它读取指定草稿、导入灵感卡或写回调研结果。只在云端聊天、无法运行本机命令的工具不能直接接入。要搜索新内容，Agent 还需要自己的联网搜索能力。

### 1. 让 Agent 找到工作台

首次接入时，在「终端」运行下面这段命令。它把应用内的工具链接到接入指引使用的 `~/.local/bin/idea`，无需修改 `PATH`。只使用 API 的用户可以跳过。

```sh
(
  set -e
  bin="$HOME/Applications/灵感工作台.app/Contents/Resources/engine/idea"
  link="$HOME/.local/bin/idea"
  mkdir -p "$HOME/.local/bin"
  if [ ! -x "$bin" ]; then
    echo "请先确认灵感工作台的安装位置。"
    exit 1
  fi
  if [ ! -e "$link" ] && [ ! -L "$link" ]; then
    ln -s "$bin" "$link"
  fi
  if [ "$link" -ef "$bin" ]; then
    "$link" account status
  else
    echo "已有同名命令，未覆盖。请使用接入指引里的备用命令。"
  fi
)
```

看到账号、当前接入方式和本机资料目录，说明命令可用。请把应用保留在 `~/Applications`，移动后链接会失效。

如果提示已有同名命令，先确认它的用途。可以把指引和任务中的 `"$HOME/.local/bin/idea"` 换成 `"$HOME/Applications/灵感工作台.app/Contents/Resources/engine/idea"`，直接使用应用内置工具。

### 2. 发送一次测试指令

1. 在 **设置 → 接入方式** 选择 **接入自己的 Agent**。从 API 模式切回时，点 **使用自己的 Agent** 确认。
2. 点 **查看接入指引**，或直接按 `⌘⇧A`。核对账号名，点第一步的 **复制**，把整段指令粘贴到本机 Agent 会话并发送。保持指引窗口打开。
3. 回到工作台，看到 **测试通过 · 已收到本机命令** 即可。测试码 10 分钟内有效，只能用一次。测试只确认命令能到达本机账号，不会建立常驻连接或授予新权限。
4. 从首页打开指引时，可复制第二步的 **试读公开样本**，先让 Agent 挑两条适合拍成短片的灵感。

### 3. 试一次新话题

在 **找灵感 → 让 Agent 搜** 输入「为什么有人愿意用十年前的卡片机拍照」，也可以留空请 Agent 找近期热门话题。点 **复制**，把任务发给自己的 Agent。工作台不会自动发送任务。

Agent 导入后，关闭任务面板，按 `⌘L` 打开 **本机档案** 查看卡片和原文链接。选定草稿后，可点 **让 Agent 调研**，或点 **深挖 → 让 Agent 追查这一格**。导入时工作台会检查链接格式和平台，原话及上下文仍需打开来源核对。

[完整 Agent 接入指南](AGENT_GUIDE.md) · [命令行用法和示例](CLI.md)

## 自己配置 API

想让工作台直接调用数据和模型服务时，打开 **设置 → 接入方式 → 自己配置 API**。这个方式无需安装 Agent 或设置命令行链接。

### 1. 选择账号和供应商

默认账号 `default` 预设 DeepSeek。已有账号的供应商固定。要换成 OpenAI 或 OpenRouter，点 **＋ 新账号**，填写本机账号名（例如 `studio`），选 **自己配置 API**，再选供应商。每个本机账号有独立的资料库，创建本机账号不会在供应商处注册。

### 2. 填写配置并保存

| 设置项 | 填什么 |
| --- | --- |
| **模型 ID** | 填供应商提供的模型标识，模型需支持 Chat Completions 和 JSON 对象输出。[DeepSeek 官方示例](https://api-docs.deepseek.com/zh-cn/guides/json_mode/)使用 `deepseek-flash`。如果预填的 `deepseek-chat` 不可用，请换成账号支持的模型 ID |
| **Monid API Key** | 在 [Monid 密钥管理页](https://app.monid.ai/access/api-keys) 创建，用于检索公开素材和读取评论 |
| **模型 API Key** | 从所选供应商的控制台创建，只需填一家。可前往 [DeepSeek](https://platform.deepseek.com/api_keys)、[OpenAI](https://platform.openai.com/api-keys) 或 [OpenRouter](https://openrouter.ai/settings/keys) |

只想搜原文时，保留有效的模型 ID，填写 Monid 密钥即可。要联网检索并用 AI 提炼，请填好两把密钥。已有密钥不会回显，留空会保留原值。

首次切换点 **保存并使用 API**，新建账号点 **创建并切换**，之后修改点 **保存设置**。密钥保存在 macOS 钥匙串中。保存、检查或使用密钥时，系统可能要求授权。请勿把密钥发给 Agent、写入仓库或粘贴到命令行参数中。

### 3. 分别验证检索和模型

1. 重新打开 **设置 → 自己配置 API**，点 **检查密钥状态**。这里仅确认本机是否存有密钥。
2. 回到 **找灵感 → 联网搜灵感**，输入 `cozy games`，点 **搜新灵感 ↗**。能看到新返回的原始素材，就可以开始选题了。
3. 已配置模型时，再次打开 **联网搜灵感**，用同一话题点 **联网搜并用 AI 提炼**。查看生成的现象、创作想法和依据。如果只返回原文，检查提示、模型 ID 和账号额度。

联网检索会把查询词或帖子标识发给 Monid。AI 分析会把问题和相关资料发给所选模型供应商，可能产生费用。使用自己的 Agent 时，资料处理方式和费用取决于该 Agent。

## 常见问题

- **为什么首页搜不到新内容？** 顶部搜索框只搜已有灵感。要获取新资料，请按当前接入方式点 **让 Agent 搜** 或 **联网搜灵感**。
- **Agent 没有回执？** 确认 Agent 能执行本机命令、当前账号一致且测试码未过期。点 **重新生成** 后重新发送。找不到命令时，展开 **没有收到回执？** 使用备用命令。
- **怎么停用 API？** 在设置中选 **接入自己的 Agent → 使用自己的 Agent**。工作台停止调用自配 API，保留已有密钥和草稿。
- **草稿在哪里？** 按 `⌘L` 查看本机档案。默认数据库是 `~/Library/Application Support/IdeaWorkbench/workbench.sqlite3`，其他账号在同目录的 `accounts/账号名/` 下。SQLite 文件未额外加密，请妥善保管。旧网页试用版保存在浏览器里的草稿不会自动迁移。

[桌面版与开发说明](DESKTOP.md) · [网页版与历史版本](docs/README.md) · [粉银镭射交互原型](docs/视觉改版原型/原型-粉银镭射.html)
