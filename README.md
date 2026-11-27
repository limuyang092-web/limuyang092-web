# GPT、DeepSeek 与豆包协同知识库

当前发布仓库为公开的 `limuyang092-web/limuyang092-web`，发布范围为 Agent 代码和运行说明。知识成果的云端备份需使用私有仓库，按下文配置对应的 Git 远程地址。

在 Python 调度器输入任务。GPT 先规划和分工，DeepSeek 负责推理、计算和编程分析，豆包负责中文资料整理、分类和摘要。两位专家并行处理，GPT 汇总并复核后归档到 Obsidian。用 PyCharm 编辑和调试 Python 项目。

```mermaid
flowchart TD
    U[用户] --> P[Python 中央调度]
    I[PyCharm] --- P
    P <--> G[GPT 规划与审核]
    P <--> D[DeepSeek 推理]
    P <--> Q[豆包信息整理]
    P <--> O[Obsidian 知识库]
    O <-->|按篇备份和恢复| V[Git]
    V <-->|push 和 pull| H[GitHub 私有仓库]
```

## 在这台电脑上运行

在 PyCharm 打开 `D:\obsidian\knowledge-agents`。如需手动指定解释器，在设置里选用 `D:\obsidian\knowledge-agents\.venv\Scripts\python.exe`。可直接运行 **Agent offline demo**，也可以在 PyCharm Terminal 运行下方命令。项目只用 Python 标准库。

```powershell
.\.venv\Scripts\python.exe agent.py demo
.\.venv\Scripts\python.exe agent.py doctor
```

离线演练使用模拟回答，在临时库验证流程。如果希望在 Obsidian 里看到示例，用 `agent.py demo --write`。在其他 Windows 电脑上，用 Python 3.13 执行 `py -3.13 -m venv .venv` 来建立解释器。

## 接通真实模型

在项目根目录的 `.env` 补齐三个密钥。新设备可将 `.env.example` 复制为 `.env`。按账号权限修改模型名。豆包默认使用火山方舟北京地域按量付费接口。先开通所选模型，再把控制台中的 Model ID 或推理接入点 ID（ep- 开头）填入 DOUBAO_MODEL。密钥只填本机 `.env`，Git 已忽略该文件。

- `OPENAI_API_KEY` · [OpenAI API 密钥与快速入门](https://developers.openai.com/api/docs/quickstart)
- `DEEPSEEK_API_KEY` · [DeepSeek API 平台](https://platform.deepseek.com/api_keys)
- `ARK_API_KEY` · [火山方舟密钥管理](https://ark.volcengine.com/region:cn-beijing/apikey)

```powershell
.\.venv\Scripts\python.exe agent.py doctor --live
.\.venv\Scripts\python.exe agent.py run "分析 1 到 100 的求和方法，并整理成对照表" --title "等差数列求和方法"
```

任务输入在 Python 终端，模型由 API 调用。每次真实任务请求 GPT 两次、DeepSeek 与豆包各一次，费用由三个 API 平台分别结算。`doctor --live` 会分别发送一次简短探测请求。

豆包接入参数参见[火山方舟 OpenAI 兼容文档](https://docs.volcengine.com/docs/ark/compatible-with-openai-sdk?lang=zh)。默认模型为 `doubao-seed-2-1-pro-260915`，可在 `.env` 中更换为账号已开通的豆包模型。

## 让 Obsidian 提供长期记忆

先查相关笔记。用 `--source` 明选来源，支持多次传入。程序会把任务和所选 Markdown 的内容发送给三个配置的 API。用 `--preview` 在终端查看；去掉该选项即可写入 `02 知识库`，并添加来源链接、索引和更新日志。如果同名已存在，先用 `--preview` 生成修订稿，在 Obsidian 合并已有页面。确认实际归档后可将成果用于下一次任务的 `--source`。

```powershell
.\.venv\Scripts\python.exe agent.py find "代码审查"
.\.venv\Scripts\python.exe agent.py run "提炼成一份发布前检查清单" --source "02 知识库/AI 代码审查与发布流程.md" --title "发布前检查清单" --preview
```

如果程序提示成果已保存但索引或日志写入中断，对该标题执行 `agent.py repair "发布前检查清单"`。

## Git 版本和 GitHub 同步

`backup` 将指定成果复制到项目的 `成果/`，创建本地 Git 提交。同步范围是项目代码和显式备份的成果。现有私有笔记仍在 `muxu`。备份前可在 Obsidian 检查正文与其中引用的笔记名。

```powershell
.\.venv\Scripts\python.exe agent.py backup "等差数列求和方法"
git log --stat -5
```

首次连接时，创建空的 GitHub 私有仓库，把 `OWNER/REPO` 换成实际值，按 Git Credential Manager 提示登录。随后可 `git push` 发送提交。GitHub Actions 会跑一次无密钥的离线检查。

```powershell
git remote add origin https://github.com/OWNER/REPO.git
git push -u origin main
```

另一台电脑可以克隆仓库或用 `git pull --ff-only` 拉取成果。在 `.env` 指定该设备的 Obsidian 库（需要有一个 `02 知识库` 目录），再将某篇成果恢复入库。含有库内链接的笔记需要目标库也有相应来源。`restore` 遇到不同内容的同名页会停止，保留双方编辑，可在 Obsidian 对照 `成果/` 副本后合并。

```powershell
.\.venv\Scripts\python.exe agent.py restore "等差数列求和方法"
git log -- "成果/等差数列求和方法.md"
```

如需回退已共享的备份提交，先检查 `git show <提交号>` 的变更范围，然后用 `git revert <提交号>` 生成回退提交，再同步。恢复到 Obsidian 时，若现有版本有编辑，先对照、合并或另存，保留需要的修订。
