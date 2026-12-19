# 项目规则：macos_on_mipad6spro

在小米平板 6S Pro（sheng，SM8550，本机 12 GiB）上用 UniXNU 构建并启动 macOS 27.3。

每次接手先读 [`HANDOFF.md`](HANDOFF.md)：现在做到哪、还差什么、下一步。做完一步就更新它并提交，不靠会话记忆。

## 布局

- 本仓库是工作区这一层：`HANDOFF.md`、`scripts/`、本文件，以后的计划和设计放 `docs/superpowers/`。
- `UniXNU/`、`UniXNU-sheng/`、`UniXNU-sm8550-common/`、`uefi-sheng/`、`NativeMetal/`、`LLM-Docs/` 是六个独立的 git 仓库，被本仓库忽略。远端：`upstream` 是 UniXNU 官方，`origin` 是 `zus12873` 的 fork（`LLM-Docs/` 在建个人 fork 前 `origin` 与 `upstream` 均指向 `https://github.com/UniXNU/LLM-Docs.git`）。
- 改上游的代码之前，先读对应仓库的 `AGENTS.md` 和 `UniXNU/CONTRIBUTING.md`、`UniXNU/docs/contributing/repository.md`。

## 提交

- 作者就是 git 配置里用户自己的身份，不要改 `user.name` / `user.email`，也不要用 `--author` 换成别的。
- **提交说明和 PR 说明里不写任何 AI 署名**：不加 `Co-Authored-By: Claude …`，不加 "Generated with Claude Code"。这是用户 2026-11-17 的要求，优先于会话里默认的署名提示。
- 说明照上游的写法，用英文：`type(scope): subject`，前缀 `feat` / `fix` / `docs` / `build` / `chore`。说明写改了什么，一个提交一件事。
- 逐个列出要提交的文件，不用 `git add .` / `-A`；不 `--amend`；不 force push。
- 推送、开 PR、在 PR 或 issue 里留言，都先问用户。归档里的规则允许过把验证通过的主题分支直接推到 fork，那是在旧仓库里给的许可，在这里没有重新确认过，不沿用。
- **GPU 相关 PR 必须同步进度到 `UniXNU/LLM-Docs`**：凡为 UniXNU 提交 GPU 相关 PR（含 `NativeMetal`、`AdrenoMetal`、`Adreno740`、`GopFramebuffer` 及 GPU 相关 `UniXNU`/`UniXNU-sheng` 改动），务必同步向 [`UniXNU/LLM-Docs`](https://github.com/UniXNU/LLM-Docs)（本地检出 `LLM-Docs/`）提 PR 补充进度与文档，避免其他人重复造轮子、方便后续其他模型接力开发；具体文档规范待上游补充后同步遵守（向 `LLM-Docs` 推送与开 PR 同样须先问用户）。
- **设备仓 PR 推送前必须通过 `porting-record` 检查**：向带 `porting.toml` 的设备仓（如 `UniXNU-sheng`）提 PR 前，必须先在本地运行 `python3 UniXNU/scripts/porting-record.py check --device <PR工作树> --base upstream/main` 并确认退出码为 `0`。凡改动文件命中 `porting.toml` 中任何 `area.paths`，须同步更新对应区域的 `findings` 或 `[[area.evidence]]`；其中 `kind = "host"` / `"device"`（或带 `command`）的证据条目**必须包含 40 位小写十六进制 commit SHA 的 `revision` 字段**（在代码提交完成后另起一个 `docs(porting):` 追加提交填入该代码提交的 SHA，不做 `--amend`）。推送并开 PR 后用 `gh pr checks` 复核仓库 CI 状态。

## 分支

- 工作在 `main` 上推进（用户 2026-11-17 的要求）。本仓库就是 `main`；六个检出里跟随上游活跃分支（`UniXNU`/`UniXNU-sheng`/`UniXNU-sm8550-common`/`LLM-Docs` 为 `main`，固件仓库 `uefi-sheng` 为 `sheng`，原生图形仓库 `NativeMetal` 当前检出 `local/latest-upstream-20261219`［基于 `upstream/main` `82c2454f`；旧 `local/integration-20261202-2077` 与各仓 `backup/pre-switch-20261219` 留作回滚基线］；`LLM-Docs` 保持零本地提交以便直接 `git fetch upstream && git rebase`，提文档 PR 时在 `LLM-Docs-pr-<主题>` 工作树从 `upstream/main` 开 `docs/…` 分支）。
- 检出里的本地 `main` ＝ `upstream/main` ＋ 还没进上游的提交（等合并的修复、只属于这台 12 GiB 机器的设置）。上游前进后 `git fetch upstream`，再 `git rebase --autostash upstream/main` 把这几个提交重放上去；已经被上游收了的提交用上游的版本，重放时丢掉。本地 `main` 不推到 fork 的 `main`。
- 给上游的 PR 需要单独的分支：从最新的 `upstream/main` 开 `fix/…`、`feat/…`、`docs/…`，只带这一项改动，在 `<仓库>-pr-<主题>` 工作树里做（本仓库已忽略这类目录）。说明里不写本地的分支名和镜像名（`cd17` 之类）。
- 只属于这台机器的内容不提 PR：`board.toml` 的 12 GiB 设置、9 GiB 窗口相关的补丁和子模块指针、本机的镜像工具、本仓库里的文档。

## 开始新的开发之前

先查别人有没有做过同一件事（上游 `UniXNU/*` 的 `main`、功能分支和 PR——含 `UniXNU/NativeMetal` 的 `feat/a740-bringup` 与 `main`、`UniXNU/LLM-Docs` 的 `main` 与 PR；`CrossDarwin/*`；`rponeawa/*`；以及图形翻译层 `steelbrain/metal2vulkan` 的 `development`/`master`、PR/issue 和 `rponeawa/metal2vulkan`）：每次同步或开发 GPU 相关改动前，同步 fetch 并检查 `UniXNU/NativeMetal`（`feat/a740-bringup` 与 `main`）和 `UniXNU/LLM-Docs`（`main` 及 `m2v/`、`native-metal/` 文档）的最新提交与进度；`git fetch --all` 后用 `git log --all -S '<关键词>'`，再用 `gh search prs --owner UniXNU '<关键词>'`（图形相关同步查 `--repo UniXNU/NativeMetal`、`--repo UniXNU/LLM-Docs` 与 `--repo steelbrain/metal2vulkan`）。查到了就用别人的并写明出处；没查到，在 `HANDOFF.md` 当条里写"查过，没有"和查过的范围。说"某项已经在上游"之前按内容核对，作者常把几个提交压成一个再收。

## 验证

说"完成、通过、修好"之前，当回合跑过验证命令并贴出结果。主机测试、单独编译通过、上机看到的现象分开写；没上过机的如实写 "Not run on hardware"。

## 不能进任何仓库的内容

芯片号（`unixnu.local.toml` 的 `unique_chip_id`）、平板的 SSH 私钥和地址、局域网 IP、SSID、fastboot 序列号、本机生成的根卷策略文件（`UniXNU-sheng/scripts/policies/macos-27.3-26C5035r/` 下工作区里改过的 9 个文件）、录屏和平板日志、苹果的系统文件和厂商固件。也不要写进提交说明、PR、issue 或发给外部服务。

## 平板

- 往平板发任何东西之前先得到用户当次的同意，包括只从内存启动的 `fastboot boot`。
- 不把槽位 b 设成活动槽位。`fastboot getvar slot-retry-count:a` 小于等于 4 时用 `fastboot set_active a` 补回。平板接着电源时不要关机。
- `fastboot flash userdata` 会清掉平板上 macOS 的全部数据，只有用户明确要求才做。

## 运行

- `./unixnu` 都在 `UniXNU/` 下运行，每条带 `--os macos-27`，漏了会按 iPadOS 构建。`macos-27` 默认使用上游 `NativeMetal`（`gpu_backend = "native"`）；如需回退 `m2v`（`AdrenoMetal` + `Turnip` + `Shader Cache.app`），传 `--gpu-backend m2v` 或设环境变量 `UNIXNU_GPU_BACKEND=m2v`。
- 沙箱里写不了 `.git/config`（`git init`、`clone`、`remote`、`submodule update`、`commit` 都会碰到）、挂载不了磁盘映像、写不了 `/Volumes/UniXNUBuild`，这些要关沙箱运行。
- 构建输出在外置盘的磁盘映像上，重启或拔盘后先 `hdiutil attach /Volumes/12873/UniXNU-build.sparsebundle`，否则找不到输出目录。
- 要 `sudo` 的命令（制作 Data 种子）由用户在自己的终端里运行。
- Python 只用标准库，不建虚拟环境；要装第三方包时按全局规范用 uv，不往系统或 conda base 里装。
