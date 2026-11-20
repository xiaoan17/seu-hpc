# `seu-hpc` CLI 使用参考

## 1. 安装与升级

开发目录安装：

```bash
uv sync --frozen
uv tool install --editable .
```

如果修改源码后使用非 editable 安装，需要重新安装命令：

```bash
uv tool install --force --python 3.12 .
```

WebBridge 默认地址为 `http://127.0.0.1:10086`。仅在本地服务使用其他地址时设置：

```bash
seu-hpc --daemon-url http://127.0.0.1:10086 --help
```

只允许本地 HTTP 地址，不应把认证请求发送到远程服务。

## 2. 认证

```bash
seu-hpc auth login
seu-hpc auth status
```

- `auth login`：复用有效会话；失效时打开统一认证页并尝试自动填充。
- `auth status`：只检查身份，不打开或填写登录表单。
- `auth login --wait-seconds 180`：打开页面后等待本人在浏览器完成认证。
- `auth login --force`：忽略当前有效会话，强制重新走一次 SSO（用于联调）。

其他命令在会话失效时不会等待 300 秒：配置了凭据就自动恢复并重试一次，
否则立即返回 `login_required`。

### 自动登录凭据

按优先级读取：

1. `SEU_HPC_USERNAME` 与 `SEU_HPC_PASSWORD` 环境变量。
2. `SEU_HPC_CREDENTIALS_FILE` 指定的文件。
3. 平台默认配置目录：Linux 为 `~/.config/seu-hpc/credentials`，macOS 为
   `~/Library/Application Support/seu-hpc/credentials`。

文件格式为两行，权限必须是 `0600`：

```text
username=一卡通号
password=密码
```

CLI 不会把密码写入日志或状态文件，也不会导出 Cookie 或 Token。以下情况会
立即返回明确错误码，而不是继续等待：

- `login_required`：会话失效且没有可用凭据，或本次登录未完成。
- `second_factor_required`：本次登录需要短信二次验证。
- `captcha_required`：本次登录要求图形验证码。
- `credentials_insecure`：凭据文件权限宽于 `0600`。

## 3. 环境诊断

```bash
seu-hpc doctor
seu-hpc doctor --probe
```

`doctor` 检查浏览器桥接、身份和队列读取。`--probe` 额外通过 WebSSH 执行只读命令，包括身份、主机、工作目录、`sbatch` 路径、`sinfo` 和当前账号 `squeue`。

## 4. 队列与作业

```bash
seu-hpc queue list
seu-hpc job list --page 1 --page-size 20
seu-hpc job status PLATFORM_JOB_ID
```

- `queue list` 返回当前账号可见的队列配置。
- `job list` 使用“我的作业”接口，返回当前账号的历史记录。
- `job status` 中的 ID 是平台作业 ID，不一定是 Slurm 原始 Job ID。
- `--page-size` 范围为 1–100。

## 5. YAML 作业配置

示例：

```yaml
name: cpu-smoke-test
partition: normal_test
nodes: 1
ntasks: 1
cpus_per_task: 1
gpus: 0
time_limit: "00:05:00"
workdir: /seu_share2/home/ACCOUNT/cpu-smoke-test
modules: []
command: python -u main.py
upload_exclude:
  - .git
  - .venv
  - __pycache__
outputs:
  - results
```

将 `ACCOUNT` 和路径替换为自己的实际目录。所有路径和软件环境应在提交前确认。

| 字段 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `name` | 是 | 无 | 1–80 位 ASCII 字母、数字、点、下划线或连字符 |
| `partition` | 是 | 无 | Slurm 分区 |
| `workdir` | 是 | 无 | 远端绝对 POSIX 路径 |
| `command` | 是 | 无 | 用户自己的 Shell 命令 |
| `nodes` | 否 | `1` | 节点数，正整数 |
| `ntasks` | 否 | `1` | 任务数，正整数 |
| `cpus_per_task` | 否 | `1` | 每任务 CPU 核数，正整数 |
| `gpus` | 否 | `0` | GPU 数，非负整数 |
| `time_limit` | 否 | `01:00:00` | Slurm 时限；YAML 中应加引号 |
| `modules` | 否 | `[]` | 依次执行的 `module load` 项 |
| `conda_env` | 否 | 无 | 使用 `source activate` 激活的环境 |
| `upload_exclude` | 否 | `.git`、`.venv`、`__pycache__` | 上传排除项 |
| `outputs` | 否 | `[]` | 预期结果路径 |

`command` 会作为用户拥有的 Shell 语法插入脚本，不应放入来源不可信的内容。其他字段会校验或转义。

## 6. Dry-run 与真实提交

完全离线预览：

```bash
seu-hpc job run examples/cpu-job.yaml --dry-run
```

输出包含 Run ID、资源、工作目录、同步排除项、结果路径和完整 Slurm 脚本，不产生远端副作用。

当前版本的真实提交仍由安全门禁用：

```bash
seu-hpc job run job.yaml --yes
# 返回 submission_not_verified
```

`--wait` 目前不会启用轮询。不要使用它推断作业已被提交或监控。

## 7. 文件同步预览

```bash
seu-hpc fs push ./project /remote/workdir --dry-run
seu-hpc fs pull /remote/workdir ./results --dry-run
```

当前 `fs push` 和 `fs pull` 仅实现安全预览。不带 `--dry-run` 会返回 `write_not_verified`，不会真正上传或下载。

清单生成会应用安全排除规则，不跟随符号链接；未来真实下载也必须保持默认不覆盖本地文件。

## 8. 输出与自动化

标准输出使用 JSON envelope：

```json
{"ok": true, "data": {}}
```

错误使用非零退出码和结构化错误：

```json
{"ok": false, "error": {"code": "example_error", "message": "..."}}
```

进度信息写标准错误。脚本调用时应检查退出码和 `ok`，不要只依赖文本匹配。

## 9. 本地开发

```bash
uv run pytest
uv run ruff check .
uv run mypy src
```

项目使用不可变配置、明确类型和分模块实现。真实平台接口变化应优先限制在 `session.py`、`platform_api.py` 或 `webshell.py`，不要重写无关工作流。
