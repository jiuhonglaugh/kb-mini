"""配置加载与管理。

配置文件为 JSON，路径默认取 backup/config.json，可用环境变量 BACKUP_CONFIG 覆盖。
所有可自定义项集中在此；敏感信息用 ${VAR} 占位符从环境变量读取，避免明文入库。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

# 备份的所有入口（网页触发的子进程、schedule 守护、独立 CLI）都会 import 本模块。
# 这里主动把应用 .env 载入 os.environ，使 ${KB_DATA_DIR} 等占位符在任何触发方式下
# 都能展开——否则 detached 守护/独立 CLI 不继承 web 进程环境，占位符会落空。
# override=False 保证真正的系统环境变量（含 Dockerfile ENV）优先级最高。
_BACKUP_DIR_FOR_ENV = Path(__file__).resolve().parent
_PROJECT_DIR_FOR_ENV = _BACKUP_DIR_FOR_ENV.parent
# KB_ENV_FILE 可把 .env 指到统一数据目录（Docker 下 /app/data/config/.env）；
# 同时保留对传统位置的兼容读取。override=False 保证系统环境变量优先级最高。
_env_files = []
_kb_env_file = os.environ.get("KB_ENV_FILE")
if _kb_env_file:
    _env_files.append(Path(_kb_env_file))
_env_files += [_PROJECT_DIR_FOR_ENV / "backend" / ".env", _PROJECT_DIR_FOR_ENV / ".env"]
for _env_file in _env_files:
    if _env_file.exists():
        load_dotenv(_env_file, override=False)

# 内置兜底：让备份源路径能跟随应用数据目录 KB_DATA_DIR。
# 本地开发时应用用默认 backend/data，Docker 里由 Dockerfile ENV 注入 /app/data。
# 优先级：真正的环境变量 > .env > 这里的兜底值。
def _default_data_dir() -> str:
    return os.environ.get("KB_DATA_DIR", str(Path(__file__).resolve().parent.parent / "backend" / "data"))

BACKUP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKUP_DIR.parent
DEFAULT_CONFIG_PATH = BACKUP_DIR / "config.json"


def _expand_env(value: Any) -> Any:
    """把字符串里的 ${VAR} 替换为环境变量值，未设置则留空并告警。"""
    if isinstance(value, str):
        def repl(m: re.Match) -> str:
            name = m.group(1)
            if name in os.environ:
                return os.environ[name]
            if name == "KB_DATA_DIR":
                return _default_data_dir()
            return ""
        return _ENV_PATTERN.sub(repl, value)
    if isinstance(value, list):
        return [_expand_env(v) for v in value]
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    return value


def _resolve_path(p: str) -> Path:
    """配置里的相对路径统一相对项目根目录(kb-app)解析。"""
    path = Path(p)
    if not path.is_absolute():
        path = PROJECT_DIR / path
    return path


@dataclass
class Retention:
    max_count: int = 7
    max_days: int = 0  # 0 表示不按天数清理

    @classmethod
    def from_dict(cls, d: dict | None) -> "Retention":
        d = d or {}
        return cls(max_count=int(d.get("max_count", 7)), max_days=int(d.get("max_days", 0)))


@dataclass
class DatabaseCfg:
    enabled: bool = False
    kind: str = ""  # sqlite | postgres，由加载时注入
    source: str = ""
    filename: str = ""
    host: str = "127.0.0.1"
    port: int = 5432
    user: str = ""
    password: str = ""
    database: str = ""
    pg_dump_path: str = "pg_dump"
    pg_restore_path: str = "pg_restore"
    fmt: str = "custom"  # custom | plain
    retention: Retention = field(default_factory=Retention)


@dataclass
class FileDirCfg:
    name: str
    path: str


@dataclass
class FilesCfg:
    enabled: bool = False
    dirs: list[FileDirCfg] = field(default_factory=list)
    retention: Retention = field(default_factory=Retention)


@dataclass
class SourcesCfg:
    """单个备份任务要备份哪些内容：数据库文件（自动识别当前库）与上传文件。"""
    database: bool = True  # 备份当前启用的数据库（sqlite 或 postgres，自动判断）
    uploads: bool = True   # 备份 files.dirs 里配置的上传目录

    @classmethod
    def from_dict(cls, d: dict | None) -> "SourcesCfg":
        d = d or {}
        # 兼容旧字段：sqlite/postgres/files → database/uploads
        if "database" in d or "uploads" in d:
            return cls(
                database=bool(d.get("database", True)),
                uploads=bool(d.get("uploads", True)),
            )
        database = bool(d.get("sqlite", True)) or bool(d.get("postgres", False))
        uploads = bool(d.get("files", True))
        return cls(database=database, uploads=uploads)


@dataclass
class RemoteScheduleCfg:
    """单个备份任务自己的定时时间；mode=once 表示仅手动。"""
    mode: str = "once"  # daily | interval | once
    time: str = "03:00"
    interval_minutes: int = 0
    run_on_start: bool = False  # 守护启动时立即备份一次


@dataclass
class RemoteCfg:
    name: str
    type: str  # local | s3 | ssh | webdav
    enabled: bool = False
    retention: Retention = field(default_factory=Retention)
    sources: SourcesCfg = field(default_factory=SourcesCfg)
    schedule: RemoteScheduleCfg = field(default_factory=RemoteScheduleCfg)
    # local
    path: str = ""
    # s3
    endpoint: str = ""
    bucket: str = ""
    region: str = "us-east-1"
    access_key: str = ""
    secret_key: str = ""
    path_style: bool = True
    prefix: str = ""
    # ssh
    host: str = ""
    port: int = 22
    username: str = ""
    password: str = ""
    key_path: str = ""
    remote_dir: str = ""
    # webdav
    url: str = ""


@dataclass
class ScheduleCfg:
    mode: str = "daily"  # daily | interval | once
    time: str = "03:00"  # daily: HH:MM
    interval_minutes: int = 0  # interval
    run_on_start: bool = False


@dataclass
class NotifyCfg:
    webhook: str = ""
    on_failure_only: bool = True


@dataclass
class Config:
    raw: dict = field(default_factory=dict)
    raw_original: dict = field(default_factory=dict)  # 未展开 ${ENV} 的原始配置，供必填校验
    config_path: Path = DEFAULT_CONFIG_PATH
    backup_root: Path = field(default_factory=lambda: PROJECT_DIR / "backups")
    timestamp_format: str = "%Y%m%d-%H%M%S"
    schedule: ScheduleCfg = field(default_factory=ScheduleCfg)
    sqlite: DatabaseCfg = field(default_factory=DatabaseCfg)
    postgres: DatabaseCfg = field(default_factory=DatabaseCfg)
    files: FilesCfg = field(default_factory=FilesCfg)
    remotes: list[RemoteCfg] = field(default_factory=list)
    notify: NotifyCfg = field(default_factory=NotifyCfg)
    upload_batch: bool = False  # True=所有 artifact 打成一个总包再上传
    local_retention: Retention = field(default_factory=Retention)

    @classmethod
    def load(cls, path: str | None = None) -> "Config":
        cfg_path = Path(path or os.environ.get("BACKUP_CONFIG", str(DEFAULT_CONFIG_PATH)))
        if not cfg_path.is_absolute():
            cfg_path = PROJECT_DIR / cfg_path
        if not cfg_path.exists():
            # 首次运行：从模板在目标位置生成默认配置（如持久化的 backups 目录），
            # 避免为单个配置文件预置文件或单建卷。落盘失败时退化为内存态读模板，
            # 保证网页/守护/CLI 三个入口行为一致，备份功能不至于完全不可用。
            template = BACKUP_DIR / "config.example.json"
            raw_text = template.read_text(encoding="utf-8") if template.exists() else "{}"
            try:
                cfg_path.parent.mkdir(parents=True, exist_ok=True)
                cfg_path.write_text(raw_text, encoding="utf-8")
            except OSError:
                pass
            raw = json.loads(raw_text)
        else:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        return cls.from_dict(raw, cfg_path)

    @classmethod
    def from_dict(cls, raw: dict, config_path: Path | None = None) -> "Config":
        """从内存中的 dict 构造 Config（供保存前校验用，无需落盘）。

        raw 会先做 ${ENV} 展开，避免校验时把占位符当成真实值。
        """
        raw_original = json.loads(json.dumps(raw))  # 深拷贝，保留占位符原文
        raw = _expand_env(raw)
        c = cls(raw=raw, raw_original=raw_original, config_path=config_path or DEFAULT_CONFIG_PATH)
        c.backup_root = _resolve_path(raw.get("backup_root", "backups"))
        c.timestamp_format = raw.get("timestamp_format", "%Y%m%d-%H%M%S")
        c.upload_batch = bool(raw.get("upload_batch", False))

        sch = raw.get("schedule", {})
        c.schedule = ScheduleCfg(
            mode=sch.get("mode", "daily"),
            time=sch.get("time", "03:00"),
            interval_minutes=int(sch.get("interval_minutes", 0)),
            run_on_start=bool(sch.get("run_on_start", False)),
        )

        db = raw.get("database", {})
        sc = db.get("sqlite", {})
        c.sqlite = DatabaseCfg(
            enabled=bool(sc.get("enabled", False)),
            kind="sqlite",
            source=str(sc.get("source", "")),
            filename=sc.get("filename", "kb.sqlite3"),
            retention=Retention.from_dict(sc.get("retention")),
        )
        pc = db.get("postgres", {})
        c.postgres = DatabaseCfg(
            enabled=bool(pc.get("enabled", False)),
            kind="postgres",
            host=pc.get("host", "127.0.0.1"),
            port=int(pc.get("port", 5432)),
            user=pc.get("user", ""),
            password=pc.get("password", ""),
            database=pc.get("database", ""),
            pg_dump_path=pc.get("pg_dump_path", "pg_dump"),
            pg_restore_path=pc.get("pg_restore_path", "pg_restore"),
            fmt=pc.get("format", "custom"),
            retention=Retention.from_dict(pc.get("retention")),
        )

        fc = raw.get("files", {})
        c.files = FilesCfg(
            enabled=bool(fc.get("enabled", False)),
            dirs=[FileDirCfg(name=d["name"], path=d["path"]) for d in fc.get("dirs", [])],
            retention=Retention.from_dict(fc.get("retention")),
        )

        for r in raw.get("remotes", []):
            sc = r.get("sources") or {}
            sch = r.get("schedule") or {}
            c.remotes.append(RemoteCfg(
                name=r.get("name", r.get("type", "remote")),
                type=r.get("type", ""),
                enabled=bool(r.get("enabled", False)),
                retention=Retention.from_dict(r.get("retention")),
                sources=SourcesCfg.from_dict(sc),
                schedule=RemoteScheduleCfg(
                    mode=sch.get("mode", "once"),
                    time=str(sch.get("time", "03:00")),
                    interval_minutes=int(sch.get("interval_minutes", 0)),
                    run_on_start=bool(sch.get("run_on_start", False)),
                ),
                path=r.get("path", ""),
                endpoint=r.get("endpoint", ""),
                bucket=r.get("bucket", ""),
                region=r.get("region", "us-east-1"),
                access_key=r.get("access_key", ""),
                secret_key=r.get("secret_key", ""),
                path_style=bool(r.get("path_style", True)),
                prefix=r.get("prefix", ""),
                host=r.get("host", ""),
                port=int(r.get("port", 22)),
                username=r.get("username", ""),
                password=r.get("password", ""),
                key_path=r.get("key_path", ""),
                remote_dir=r.get("remote_dir", ""),
                url=r.get("url", ""),
            ))

        nc = raw.get("notify", {})
        c.notify = NotifyCfg(
            webhook=nc.get("webhook", ""),
            on_failure_only=bool(nc.get("on_failure_only", True)),
        )

        # 本地保留：取各类型中最大的 max_count，确保本地至少留够
        counts = [c.sqlite.retention.max_count, c.postgres.retention.max_count, c.files.retention.max_count]
        c.local_retention = Retention(max_count=max(counts, default=7))

        return c

    def validate(self) -> list[str]:
        errs: list[str] = []
        if not self.sqlite.enabled and not self.postgres.enabled and not self.files.enabled:
            errs.append("至少启用一种备份源（database.sqlite / database.postgres / files）")
        if self.sqlite.enabled and not self.sqlite.source:
            errs.append("database.sqlite.source 未配置")
        if self.postgres.enabled:
            if not self.postgres.database or not self.postgres.user:
                errs.append("database.postgres 的 user/database 未配置完整")
        if self.files.enabled and not self.files.dirs:
            errs.append("files.enabled=true 但 files.dirs 为空")
        if self.schedule.mode == "interval" and self.schedule.interval_minutes <= 0:
            errs.append("schedule.mode=interval 时 interval_minutes 必须 > 0")
        if self.schedule.mode == "daily":
            try:
                hh, mm = self.schedule.time.split(":")
                assert 0 <= int(hh) <= 23 and 0 <= int(mm) <= 59
            except Exception:
                errs.append("schedule.time 格式应为 HH:MM")
        # 远程目标：无论是否启用，都校验必填字段（空壳目标不允许保存）
        # 用 raw_original 判断，${ENV} 占位符视为已填
        raw_remotes = self.raw_original.get("remotes", []) if self.raw_original else []
        for i, r in enumerate(self.remotes):
            orig = raw_remotes[i] if i < len(raw_remotes) else {}
            def filled(key: str) -> bool:
                v = orig.get(key, getattr(r, key, ""))
                return bool(str(v).strip())
            if r.type == "local" and not filled("path"):
                errs.append(f"远程[{r.name}] local 缺少目录路径")
            if r.type == "s3":
                for k, label in (("endpoint", "endpoint"), ("bucket", "bucket"),
                                 ("access_key", "Access Key"), ("secret_key", "Secret Key")):
                    if not filled(k):
                        errs.append(f"远程[{r.name}] s3 缺少 {label}")
            if r.type == "ssh":
                for k, label in (("host", "主机"), ("username", "用户"), ("remote_dir", "远程目录")):
                    if not filled(k):
                        errs.append(f"远程[{r.name}] ssh 缺少 {label}")
                if not (filled("password") or filled("key_path")):
                    errs.append(f"远程[{r.name}] ssh 缺少密码或私钥路径")
            if r.type == "webdav":
                for k, label in (("url", "URL"), ("username", "用户名"), ("password", "密码")):
                    if not filled(k):
                        errs.append(f"远程[{r.name}] webdav 缺少 {label}")
            if r.type not in ("local", "s3", "ssh", "webdav"):
                errs.append(f"远程[{r.name}] type 未知: {r.type}")
            # 任务级定时
            if r.schedule.mode not in ("daily", "interval", "once"):
                errs.append(f"远程[{r.name}] 定时模式应为 daily/interval/once")
            elif r.schedule.mode == "daily":
                try:
                    hh, mm = r.schedule.time.split(":")
                    assert 0 <= int(hh) <= 23 and 0 <= int(mm) <= 59
                except Exception:
                    errs.append(f"远程[{r.name}] 定时时间格式应为 HH:MM")
            elif r.schedule.mode == "interval" and r.schedule.interval_minutes <= 0:
                errs.append(f"远程[{r.name}] 间隔定时需 interval_minutes > 0")
        return errs
