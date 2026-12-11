# SEU HPC

![SEU HPC CLI，队列与作业查询和 Slurm 脚本预览](docs/assets/seu-hpc-og.jpg)

`seu-hpc` 是面向东南大学大数据共享服务平台的浏览器辅助命令行工具。可查询 Slurm 队列、个人作业和集群状态，也能根据 YAML 配置预览作业脚本。仓库同时提供集群使用手册和作业模板。

## 安装

在 macOS 或 Linux 上准备 Node.js 18+ 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)，并确认 `npm` 和 `uv` 可直接调用。

```bash
npm install -g @anbc_17/seu-hpc
seu-hpc --help
```

首次运行时，`uv` 会准备 Python 3.12 或 3.13 环境并安装依赖，需要能访问 Python 包索引。[在 npm 查看软件包](https://www.npmjs.com/package/@anbc_17/seu-hpc)

访问集群时，请使用校内网络或 aTrust VPN，并在装有 Kimi WebBridge 的 Chrome 中登录平台账号。

### 给 Agent 的快速上手

> 先运行 `seu-hpc --help` 检查命令。如果尚未安装，确认 `uv` 可用后运行 `npm install -g @anbc_17/seu-hpc`。复用用户已登录的 Chrome 和 Kimi WebBridge，用 `seu-hpc auth status` 检查会话，再用 `seu-hpc queue list` 或 `seu-hpc job list` 做只读查询。如果命令要求登录、短信验证或验证码，请用户在浏览器完成后重试。预览 Slurm 脚本时运行 `seu-hpc job run <配置文件> --dry-run`。

## 当前能力

| 功能 | 状态 | 说明 |
|---|---|---|
| 浏览器登录态复用与自动恢复 | 已验证 | 可选用本机凭据自动完成 SSO；不导出 Cookie 或 Token |
| 平台身份检查 | 已验证 | 使用同源请求和 `Bearer` 认证 |
| 队列读取 | 已验证 | 读取当前账号可见的队列配置 |
| 我的作业列表 | 已验证 | 默认读取当前账号，而非全站作业 |
| WebSSH / Slurm 只读检查 | 已验证 | 支持 `sinfo`、`squeue` 等诊断 |
| YAML 作业配置与脚本生成 | 已验证 | 支持离线 dry-run、字段校验和脚本渲染 |
| 手动 `sbatch` 最小作业 | 已验证 | `normal_test` CPU 作业完成，退出码为 0 |
| CLI 一键真实提交 | 尚未启用 | `job run --yes` 当前返回 `submission_not_verified` |
| CLI 文件上传与下载 | 尚未启用 | 当前仅支持安全 dry-run，不能当作真实同步使用 |

详细验证记录见 [验证状态](docs/verification.md)。

## 文档导航

- [集群使用指南](docs/cluster-guide.md)：登录、队列、存储、Slurm 作业和故障排查
- [CLI 使用参考](docs/cli-reference.md)：安装、命令、YAML 字段和输出格式
- [平台接口与验证边界](docs/platform-contract.md)：已确认接口及安全约束
- [验证状态](docs/verification.md)：离线测试与真实集群验证结果

## 快速开始

### 从源码安装

```bash
git clone https://github.com/xiaoan17/seu-hpc.git
cd seu-hpc
uv sync --frozen
uv tool install --editable .
```

确认命令可用：

```bash
seu-hpc --help
```

### 登录与只读检查

```bash
# 复用有效登录态；失效时优先自动完成 SSO
seu-hpc auth login
seu-hpc auth status

# 需要在本次命令内等待人工完成短信二次验证时
seu-hpc auth login --wait-seconds 180

# 检查浏览器桥接、身份、队列、WebSSH 和 Slurm
seu-hpc doctor --probe

# 查看当前账号可见队列和自己的历史作业
seu-hpc queue list
seu-hpc job list --page-size 20
```

后台命令（`queue list`、`job list`、`doctor`）在会话失效时默认立即返回
`login_required`，不会静默等待。配置自动登录后，CLI 会先尝试恢复会话再重试
一次：

```bash
# Linux 默认路径；macOS 用 ~/Library/Application Support/seu-hpc/credentials
mkdir -p ~/.config/seu-hpc
printf 'username=YOUR_ID\npassword=YOUR_PASSWORD\n' > ~/.config/seu-hpc/credentials
chmod 600 ~/.config/seu-hpc/credentials
```

凭据文件必须是 `0600`；凭据只在本机进程间使用，不写入日志、状态文件或
Git。也可以改用 `SEU_HPC_USERNAME` / `SEU_HPC_PASSWORD` 环境变量，或用
`SEU_HPC_CREDENTIALS_FILE` 显式指定文件。短信二次验证或图形验证码仍需本人
在浏览器完成一次。

### 预览作业配置

```bash
seu-hpc job run examples/cpu-job.yaml --dry-run
```

该命令只生成执行计划和 Slurm 脚本，不登录、不写远端文件、不提交作业。真实集群的手动提交流程见 [集群使用指南](docs/cluster-guide.md)。

## 项目结构

```text
seu-hpc/
├── docs/                    # 集群手册、CLI 参考、接口和验证记录
├── examples/                # YAML 配置与最小 Slurm 作业模板
├── src/seu_hpc/             # CLI 源码
│   ├── commands/            # auth、queue、job、fs 命令
│   ├── bridge.py            # 本地 WebBridge 客户端
│   ├── session.py           # 浏览器认证与身份检查
│   ├── platform_api.py      # 同源只读平台接口
│   ├── webshell.py          # 有界 WebSSH 命令执行
│   ├── config.py            # 不可变 YAML 作业配置
│   ├── slurm.py             # Slurm 脚本生成与输出解析
│   ├── workflow.py          # 可恢复工作流与提交安全门
│   ├── files.py             # 文件清单与安全排除规则
│   └── state.py             # 不含凭据的运行状态
├── tests/                   # 单元测试与回归测试
├── pyproject.toml           # Python 包、依赖和检查配置
└── uv.lock                  # 锁定依赖版本
```

## 开发验证

```bash
uv sync --frozen
uv run pytest
uv run ruff check .
uv run mypy src
```

提交前必须保证测试、Ruff 和严格 mypy 均通过。新增真实平台能力时，先使用只读接口和最小临时目录验证，再单独确认写操作。

## 安全边界

- 不在源码、日志、YAML 或 Git 历史中保存密码、Cookie、Token、私钥和 `.env`。
- 平台请求在已登录页面的同源上下文中执行，认证材料不返回终端。
- 真实提交和文件写入默认需要显式确认；提交中断不得自动重提。
- 不执行远端递归删除，不跟随符号链接上传，本地下载默认不覆盖。
- 网页内部接口不是稳定公开 API，平台升级后应重新运行只读联调。

## 免责声明

本项目是个人维护的集群使用与客户端工具，不是东南大学平台官方软件。资源余量是瞬时值，作业调度与存储配额以平台实时状态和集群管理规范为准。
