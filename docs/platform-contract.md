# 平台接口与验证边界

本文只记录非敏感接口结构，不保存 Cookie、Token、密码、真实账号数据或作业内容。

## 基础约束

- Base URL：`https://sc.seu.edu.cn`
- 所有平台 HTTP 请求在已登录页面的同源浏览器上下文中执行。
- 原始本地 Token 必须转换为 `Authorization: Bearer <token>`，不得返回终端或写入日志。
- 下列接口属于网页前端使用的内部接口，不是公开稳定的 OpenAPI。

## 已确认的只读接口

| 用途 | 方法与路径 | 备注 |
|---|---|---|
| 身份 | `GET /api/admin/system/user/get-permission-info` | 返回用户、角色和权限等结构；CLI 只保留必要身份字段 |
| 可见队列 | `GET /api/job/job/slurm-job/getQueueNameList` | 返回当前账号可见队列配置 |
| 我的作业 | `GET /api/job/job/dashboard/getMyJobPage` | 参数 `pageNo`、`pageSize`；默认作业列表应使用此接口 |
| 作业详情 | `GET /api/job/job/slurm-job/get?id=...` | 使用平台作业 ID |
| 个人存储历史 | `GET /api/admin/system/dashboard/getMyStorageHistoryList` | 使用起止时间；按日采集，不保证实时 |
| WebSSH 主机 | `GET /api/admin/system/ssh-host/list-by-user?username=...` | 用户名只在同源请求中使用 |
| WebSSH | `WSS /finder/v2/webshell` | 使用有界命令、输出上限和退出码标记 |

`/api/job/job/slurm-job/page` 可返回全站作业，不应作为 CLI 默认的“我的作业”列表。

## 已验证的 Slurm 通道

- 支持只读 `sinfo`、`squeue`、`sacct` 和节点资源查询。
- 已在独立临时目录完成一次最小 `normal_test` CPU `sbatch` 作业。
- 已核对 Job ID、`COMPLETED` 状态、零退出码、标准输出和平台作业记录。

## 写操作安全门

1. 文件写入先在单独确认的小型临时目录验证。
2. 展示生成的脚本、分区、最小资源和时间上限。
3. 每次真实提交、取消、覆盖或删除都需要明确授权。
4. 提交中断进入 `SUBMISSION_UNKNOWN`，先按唯一 Run ID 核对，禁止自动重试。
5. 验证 Job ID、状态、日志和结果；未执行的步骤不得报告为成功。

## 当前限制

- CLI 一键真实提交尚未接回已验证的 `sbatch` 链路。
- 文件上传、下载和结果回收尚未启用。
- `--wait` 尚未实现真实轮询。
- 平台升级后需要重新确认字段、状态码和 WebSSH 消息格式。
