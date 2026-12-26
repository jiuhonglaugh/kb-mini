# KB Mini 备份与恢复

一套独立的备份工具，同时供**管理界面**、**命令行**、**定时任务**调用。支持双数据库、文件目录、四种远程目标、按类型保留数量、自动定时，全部可自定义。

## 管理界面（推荐）

管理员登录后，侧边栏「管理员」分组 →「备份与恢复」。四个页签：

- **备份记录**：立即备份、查看历史、从某份备份恢复
- **备份配置**：数据源开关、保留数量、定时调度（模式/时间/守护进程）
- **远程目标**：增删改本地/S3/SSH/WebDAV 目标，逐项「测试连接」
- **恢复**：选择备份 + 选择恢复内容（SQLite 库 / 文件包 / PG）；右侧内容树的知识库 / 目录节点与「系统数据表」默认折叠，点箭头逐层展开，后台已预加载并保持默认全选

所有后端 API 在 `/api/admin/backup/*`，仅管理员可访问，其余角色 403；前端有路由守卫，非管理员输入 `/backup` 会被挡回首页。

## 命令行

在 `kb-app/` 目录执行：

```bash
python -m backup.cli validate              # 校验配置
python -m backup.cli run                   # 立即备份一次
python -m backup.cli list                  # 列出本地备份
python -m backup.cli test-remote --name minio --probe   # 测试远程连通
python -m backup.cli restore --run <run_id> --sqlite    # 恢复 SQLite
python -m backup.cli restore --run <run_id> --files-to backend/data/restore  # 解包文件
python -m backup.cli schedule              # 启动定时守护（前台运行）
```

配置可用 `--config` 指定，或用环境变量 `BACKUP_CONFIG` 覆盖。

## 配置

复制 `config.example.json` 为 `config.json`。所有相对路径相对 `kb-app/`。敏感值用 `${变量名}` 占位，从环境变量读取，避免明文。

关键项：

| 项 | 说明 |
| --- | --- |
| `schedule.mode` | `daily`（按 `time`）/ `interval`（按 `interval_minutes`）/ `once` |
| `schedule.run_on_start` | 守护启动时是否立即备份一次 |
| `database.sqlite` | 在线快照（`backup()` API），服务运行中也可安全备份 |
| `database.postgres` | `pg_dump`，`format=custom`（可单表恢复）或 `plain` |
| `files.dirs` | 可多个目录，各自打包成 tar.gz |
| `*.retention.max_count` | **每类独立**保留数量；超出的自动删除 |
| `*.retention.max_days` | 按天数清理，0=不启用 |
| `remotes[].type` | `local` / `s3` / `ssh` / `webdav`，可配多个同时上传 |

### 四种远程目标

- **local**：第二块硬盘、NAS 挂载点。填 `path`。
- **s3**：AWS S3 / MinIO / 腾讯云 COS / 阿里云 OSS，统一走 SigV4。`path_style=true` 适合 MinIO/自建；COS/OSS 需在控制台开启 SigV4 兼容。填 `endpoint`、`bucket`、`access_key`、`secret_key`、`prefix`。
- **ssh**：远程主机目录，优先用系统 `scp/ssh` 命令。推荐配 `key_path` 私钥；仅密码认证需系统装 `sshpass`。填 `host`、`port`、`username`、`remote_dir`。
- **webdav**：群晖/威联通/坚果云等 NAS。填 `url`、`username`、`password`。

每类远程产物按 `sqlite/`、`postgres/`、`files/` 分目录存放，各自套用该目标的 `retention`。

## 依赖

- 运行需要：Python 3.10+、`httpx`（项目已装）
- PostgreSQL 备份：目标机器需有 `pg_dump` / `pg_restore`，用绝对路径配置更稳妥
- SSH 密码认证：需系统装 `sshpass`；用私钥则无需
- 无需 boto3 / paramiko / webdavclient3 等重依赖

## 定时

管理界面「备份配置 → 定时守护」点「启动守护」，或命令行 `python -m backup.cli schedule`。守护按配置的时间每天/间隔执行，进程独立后台运行。

## 恢复注意

- 恢复 SQLite 会**覆盖**当前数据库，请先把服务停掉，或确保无写入。
- 恢复脚本会自动校验快照是否可读。
- 迁移到 PG 后，把 `database.sqlite.enabled` 关掉、`postgres` 打开即可，远程配置不用动。
