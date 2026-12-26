"""KB Mini 备份与恢复工具。

支持：
- 数据库：SQLite 在线快照 / PostgreSQL pg_dump
- 文件：uploads 等目录打包
- 远程：S3 兼容（MinIO/COS/OSS/AWS）、SSH、WebDAV、本地目录
- 保留策略：按类型分别限制数量/天数
- 定时：daemon 调度（daily / interval）
- 入口：CLI（命令行 / 后端 API 调用 / 定时任务共用）

所有可自定义项在 config.json，敏感信息用 ${VAR} 从环境变量读取。
"""
