# 灵感工作台 · Windows 和 macOS 命令行

[让自己的 Agent 接入工作台](AGENT_GUIDE.md) · Windows 按 Ctrl+Shift+A，Mac 按 ⌘⇧A 打开接入文档。

[安装桌面版](README.md#安装桌面版)后，Agent 指引会自动使用应用内置的命令。在 Windows 上，从解压目录打开 PowerShell，运行 `.\idea.exe --help`。下文命令开头的 `idea` 换成 `.\idea.exe`。导入 JSON 时请使用 [PowerShell 管道写法](AGENT_GUIDE.md#手动导入含原文的完整卡片)。

在 Mac 上，可以在新终端中运行下面两行，为当前会话设置 `idea` 命令。自定义安装位置时请相应替换应用路径。

```sh
alias idea='"/Applications/灵感工作台.app/Contents/Resources/engine/idea"'
idea --help
```

每条命令结束后进程退出，无需启动网页或常驻服务。

## 第一次使用

```sh
idea demo
idea account list
idea account status
```

`demo` 展示 2026 年 12 月 18 日整理的九张实测卡，不联网也不写入资料库。加 `--save` 会把卡片和实际引用的原文存入当前账号，返回一个卡组 ID。账号状态检查只读本机配置，已配置不表示网络可用。

默认账号 `default` 与桌面版共用模型配置、本机密钥存储和 SQLite 档案。下列模式命令供命令行兼容使用。新账号默认不允许联网。桌面版自动提炼还需要在设置里确认「保存并启用」。

| 命令 | 用途 |
|---|---|
| `idea account mode agent` | 使用自己的 Agent，工作台停用自配 API |
| `idea account mode agent --source monid` | Monid 采集，自己的 Agent 分析。普通 search 也只取原文 |
| `idea account mode api --source agent` | Agent 采集，模型分析。禁用 Monid 检索 |
| `idea --json agent import --from 批次ID < cards.json` | 用 refs_format 引用指定原始批次的证据编号，保留出处 |
| `idea --json agent import --raw < raw.json` | 按 raw_format 导入原文，可再用 analyze 分析 |
| `idea --json agent` | 查看本机命令和灵感卡导入格式 |
| `idea --json agent import < cards.json` | 本地导入带原文的卡片，返回卡组 ID |
| `idea account mode api` | 启用已有 API 配置，切换本身不读取密钥 |
| `idea account status` | 查看接入方式，不读取密钥 |
| `idea account status --check-keys` | 检查所选服务的本机密钥，仅返回有无 |

想自行配置 API 时，可运行下面的向导。新账号按提示选择供应商、填写模型 ID，再分别输入 Monid 和模型的 API Key。输入密钥时终端不会显示字符，留空跳过。完成向导会启用 API 模式。

```sh
idea setup personal
```

- **Monid** 用来搜索公开的 Reddit、YouTube、TikTok 素材。程序先确认接口零价并提交单次费用上限 0，仍会消耗服务商调用额度。
- **模型** 可选 DeepSeek、OpenAI 或 OpenRouter，需填写该账号能用的模型 ID。模型需支持 Chat Completions 和 JSON 对象输出。模型请求可能计费，由所选供应商按用户自己的账号结算。
- **数据流向** 检索词、取评论所需的原帖标识会发给 Monid。启用模型时，问题、相关原文、必要的上下文和已有结论可能发给所选模型供应商。未启用定时采集。请勿在搜索词和草稿中写入密钥。

## 用自配 API 从发现到追查

```sh
idea search "数码相机回潮"
idea search "cozy games" --raw
idea list
```

有两把密钥时，普通搜索先由模型筛选原帖，最多选两条取评论，再由模型提炼有出处的产品机会，并给出待验证的产品假设。非英文关键词可能另调用模型生成英文检索词。未配模型或使用 `--raw` 时，只按原词抓取素材，不调用模型。没有指定话题时，命令行按小时轮换跨行业的求助和抱怨用语。桌面端还会从近期卡片的公开原文提取后续检索词。模型提炼失败时，检查输出中的原因，已取得的原文可以稍后再分析。

下面的「卡组ID」和「草稿ID」替换成上一条输出中的编号，前缀唯一即可。

```sh
idea show 卡组ID --sources
idea analyze 卡组ID
idea board "拍一期被观众追问的背景道具" --from 卡组ID --card 1
idea research 草稿ID
idea deepen 草稿ID alternatives "创作者一般怎么整理视频里的同款？"
idea deepen 草稿ID counter "有哪些证据说明只是随口问问？" --local
idea show 草稿ID --version 1 --sources
```

- `analyze` 只把已有素材交给模型，保留原记录，生成新卡组。
- `board` 本地创建四格草稿。可以省略来源，直接输入自己的想法。编号从 1 开始。
- `research` 进行首轮联网检索与模型分析。已有版本的草稿可以用 `deepen` 继续。每轮补查创建新版本，保留其他格。这两个命令加 `--local` 只省去 Monid 检索，仍会调用模型。
- 四格名称依次是 `pain` 真实痛感与现行做法、`alternatives` 现有方案与竞品、`counter` 冷水与反面声音、`hypotheses` 切入假设。
- `idea ask "给我三个只用手机就能拍的故事开头"` 只调用模型。想法来自模型自由回答，未做来源检索。

## 管理多个 API 账号

```sh
idea account add studio --provider openrouter --model 供应商提供的模型ID
idea account mode api
idea account key monid
idea account key model
idea account model 新模型ID
idea account use default
idea --account studio account status
idea --account studio --json list
```

账号名称使用小写字母、数字、下划线或连字符。创建后自动切换。供应商绑定账号，换供应商时新建账号，避免误用其他供应商的密钥。`--account` 仅对单次命令生效。Windows 使用凭据管理器。Mac 在各账号的 credentials 目录中以明文保存密钥，权限为 0600，同一用户下的其他程序可能读取。从旧版升级时需手动重新填写，工作台不会读取或删除旧钥匙串条目。切换本地配置不会创建云端账号，也不提供不同系统用户之间的权限管理。

替换密钥用 `idea account key model` 或 `idea account key monid`，不要直接把密钥粘贴到命令参数。自动化可通过可信的密钥管理工具向 `idea account key model --stdin` 传入单行密钥。移除一把本机密钥可用 `idea account forget model --yes`，不影响已有档案，也不会撤销供应商端的密钥。对 default 执行此操作会影响原桌面版。

Windows 主目录在 `%LOCALAPPDATA%\IdeaWorkbench`，Mac 主目录在 `~/Library/Application Support/IdeaWorkbench/`，其他账号的数据在 `accounts/账号名/`。资料库本身是本机 SQLite 文件，未提供额外的数据库加密。建议避免两个窗口同时编辑同一份草稿。

## 可选 · 从源码运行 CLI

在 Mac 上进入仓库根目录，用 Python 3.12 运行以下命令。保留 `samples/`，离线示例和回放测试需要这里的资料。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./idea demo
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/idea" "$HOME/.local/bin/idea"
```

若终端尚未将 `~/.local/bin` 加入 PATH，可直接用仓库中的 `./idea`。命令链接指向仓库目录，移动目录后需更新链接。离线测试用 `.venv/bin/python -m unittest -v test_cli test_collector`。
