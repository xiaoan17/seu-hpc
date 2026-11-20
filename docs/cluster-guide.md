# SEU HPC 集群使用指南

本文介绍从登录到运行、监控和取回结果的完整流程。示例不绑定任何真实账号，执行前请替换自己的项目路径和软件环境。

## 1. 登录与进入集群

平台地址：<https://sc.seu.edu.cn>

1. 在校内网络或学校要求的 VPN 环境中打开平台。
2. 选择统一身份认证，由本人完成登录和可能的二次验证。
3. 通过平台进入作业页面或 WebSSH。
4. 使用 CLI 时，保持 Chrome 与 Kimi WebBridge 可用。

登录节点只用于文件管理、环境准备和作业提交。**不要直接在登录节点运行训练或高负载计算**，计算任务必须通过 Slurm 提交。

## 2. 查看计算资源

### 查看分区和节点状态

```bash
sinfo
sinfo -h -o '%P|%D|%t|%C'
```

常用状态：

| 状态 | 含义 |
|---|---|
| `idle` | 节点完全空闲 |
| `mix` | 节点部分资源已分配，仍有部分资源可用 |
| `alloc` | 节点资源已全部分配 |
| `drain` / `down` | 节点正在退出服务或不可用，不应计入可用资源 |

`%C` 依次显示已分配、空闲、其他和总 CPU 核数。空闲 CPU 不代表仍有空闲 GPU；GPU 作业还应检查 `Gres` 与 `AllocTRES`：

```bash
scontrol show nodes -o
```

资源状态会持续变化，查询结果不代表资源已为自己的作业保留。

### 查看账号可见队列

```bash
seu-hpc queue list
```

选择分区时，同时考虑账号权限、CPU/GPU 型号、内存、节点数、排队情况和作业时限，不要只按空闲节点数选择。

## 3. 存储与数据管理

常用检查命令：

```bash
# 确认当前主目录的真实路径
pwd -P

# 查看指定目录的汇总占用
du -sh -- "$HOME"

# 查看文件系统容量；它不等于个人配额
df -h "$HOME"
```

平台驾驶舱提供按日采集的存储历史，适合查看趋势，但不一定是此刻的实时值。`du` 在文件较多或存储繁忙时可能较慢。

建议：

- 将代码、数据集、环境、中间结果和最终输出分目录管理。
- 大作业开始前估算输入、检查点、日志和结果的空间需求。
- 平台不替代个人备份；重要代码、论文数据和最终结果应另外备份。
- 不随意删除共享目录内容；清理前确认路径和文件归属。

## 4. 提交最小 CPU 测试作业

将 [examples/smoke-test.slurm](../examples/smoke-test.slurm) 复制到集群上的独立测试目录，然后执行：

```bash
sbatch --parsable smoke-test.slurm
```

脚本使用 `normal_test`、1 个 CPU 核、无 GPU、2 分钟时间上限，实际任务约 5 秒。提交成功后记录返回的 Job ID，不要因网络不确定而重复执行 `sbatch`。

## 5. 查询状态与日志

```bash
# 当前账号正在运行或排队的作业
squeue -u "$USER"

# 指定作业
squeue -j JOB_ID
scontrol show job JOB_ID

# 作业结束后的状态、退出码和耗时
sacct -j JOB_ID -X -o JobID,JobName,Partition,State,ExitCode,Elapsed

# 当前账号历史作业
sacct -u "$USER" -X -S YYYY-MM-DD
```

通过 CLI 查看平台历史：

```bash
seu-hpc job list --page-size 20
seu-hpc job status PLATFORM_JOB_ID
```

日志模板通常将标准输出和标准错误分别写为：

```text
JOB_NAME-JOB_ID.out
JOB_NAME-JOB_ID.err
```

只有确认作业已经完成或仍在运行后，才能准确解释日志；不要因为暂时没有输出就重复提交。

## 6. 运行实际项目

一个典型流程：

1. 在独立项目目录准备代码、配置和依赖。
2. 用最小输入验证软件环境和路径。
3. 通过 `sinfo` 选择分区，按实际需要申请资源。
4. 用唯一作业名或 Run ID 标识本次运行。
5. 提交一次并记录 Job ID。
6. 使用 `squeue`、`sacct` 和日志跟踪。
7. 检查退出码和输出完整性，再下载或归档结果。

CLI 可以先完成配置校验和脚本预览：

```bash
seu-hpc job run examples/cpu-job.yaml --dry-run
```

目前真实文件同步和 `job run --yes` 尚未启用，不能把 dry-run 输出当成已上传或已提交。

## 7. 取消作业

仅在确实需要停止自己的作业时执行：

```bash
scancel JOB_ID
```

执行前核对 Job ID 和作业归属。取消、删除和覆盖类操作不属于默认只读流程。

## 8. 常见问题

### 浏览器页面或调试连接变化

错误示例：`The page or debugger connection changed`。重新读取当前页面或重新执行命令；若标签页已关闭，重新打开平台并登录。

### 身份接口返回 HTTP 424

检查平台登录是否仍有效，并确认请求使用 `Authorization: Bearer <token>`。原始 Token 不能直接作为完整 Authorization 值。不要在日志中输出 Token。

### 登录成功但 CLI 仍显示未登录

确认当前标签页已经跳回 `sc.seu.edu.cn`，而不是仍停留在统一认证页面，然后重新运行 `seu-hpc auth status`。

### CLI 不再长时间卡在登录页

会话过期时，`queue list`、`job list`、`doctor` 等命令不会静默等待 300 秒：

- 已配置 `~/.config/seu-hpc/credentials`（`0600`）或环境变量时，CLI 会填表、
  提交并重试一次。
- 未配置凭据时立即返回 `login_required`，提示运行 `seu-hpc auth login`。
- 出现短信二次验证时返回 `second_factor_required`；用
  `seu-hpc auth login --wait-seconds 180` 给本人留出输入验证码的时间。

统一认证页的“记住此设备”状态会减少二次验证次数；清除浏览器 Cookie 后，
下一次登录通常需要短信验证码，这是平台侧策略，不是 CLI 能绕过的步骤。

### 作业长时间排队

检查分区状态、账号权限、申请资源和排队原因：

```bash
squeue -j JOB_ID -o '%i|%P|%j|%T|%R'
sinfo
```

不要通过重复提交来解决排队问题。

### `du` 或 WebSSH 超时

存储目录可能包含大量文件，或远端连接繁忙。优先查看平台按日存储记录，缩小目录范围后再检查；不要并发运行多个全目录扫描。
