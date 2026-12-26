#!/usr/bin/env python3
"""从代码生成参考文档（接口清单 / 审计动作 / 调参规则），并校验文档没有落后于代码。

用法（在 kb-app 目录下执行）：
  python tools/gen_docs.py --write   # 重新生成 docs/*.md，并刷新《部署与使用文档》里标记区块内的规则表
  python tools/gen_docs.py --check   # 只校验；发现文档与代码不一致时打印原因并以非 0 退出（测试/CI 用）

生成来源（都是代码里的单一来源）：
- docs/接口清单.md   ← FastAPI 应用实际注册的路由（app.main:app）+ mcp_server 的 MCP 工具
- docs/审计动作.md   ← backend/app/audit_actions/ 包（registry.py 的 AUDIT_ACTIONS / groups.py 的 GROUPS）
- docs/调参规则.md   ← backend/app/tuning_service/ 包（common.py 的 RULES 注册表）
- 《部署与使用文档.md》中 <!-- gen:rules:start --> … <!-- gen:rules:end --> 区块 ← 同 RULES

注意：导入 app.main 会读取 backend/.env 等配置，但不会启动服务、不访问数据库。
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

KB_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = KB_DIR / "backend"
DOCS_DIR = KB_DIR / "docs"
USAGE_DOC = KB_DIR / "部署与使用文档.md"

MARK_START = "<!-- gen:rules:start -->"
MARK_END = "<!-- gen:rules:end -->"

GEN_NOTE = "> 本文件由 `tools/gen_docs.py` 根据代码自动生成，请勿手工修改；改完代码后在 `kb-app/` 下执行 `python tools/gen_docs.py --write` 重新生成。"


def _load_backend():
    """把 backend/ 加入 sys.path 并加载需要的模块（只加载一次）。"""
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    import os

    os.environ.setdefault("KB_SERVE_FRONTEND", "0")
    from app import audit_actions, tuning_service  # noqa: E402

    return audit_actions, tuning_service


def _cell(text: str) -> str:
    """Markdown 表格单元格转义：去换行、转义竖线。"""
    s = " ".join(str(text or "").split())
    return s.replace("|", "\\|") or "—"


# ---------------- 调参规则 ----------------
def build_rules_table() -> str:
    _, ts = _load_backend()
    lines = [
        "| 代码 | 名称 | 默认级别 | 建议形式 | 触发条件（简述） |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in ts.RULES:
        lines.append(
            f"| {r['code']} | {_cell(r['name'])} | {r['severity']} | "
            f"{_cell(ts.RULE_MODES.get(r['mode'], r['mode']))} | {_cell(r['trigger'])} |"
        )
    return "\n".join(lines) + "\n"


def build_rules_md() -> str:
    _, ts = _load_backend()
    parts = [
        "# 调参规则表（自动生成）",
        "",
        GEN_NOTE,
        "",
        "> 数据源：`backend/app/tuning_service/common.py` 的 `RULES` 注册表（`app.tuning_service` 包统一再导出）；"
        "实际触发逻辑在 `suggestions.py` 的 `suggestions()`，阈值常量位于 `common.py`。"
        "`backend/docs_gen_test.py` 会校验代码里每个 `add(code, severity, ...)` 与 `RULES` 一一对应、默认级别一致。",
        "",
        "| 建议形式 | 含义 |",
        "| --- | --- |",
        "| 可一键应用 | 带 `apply` 变更，点击即写入知识库（仅 `rerank_profile_id` / `rerank_candidate_multiplier` / `rerank_min_score`，需库 manage 权限） |",
        "| 跳转指引 | 不给变更，只给 `link` 跳到对应页面处理 |",
        "| 人工处理 | 只汇总提示（无 `apply` 无 `link`），需人工去页面处理 |",
        "| 仅提示 | 样本不足或待重建，不出建议 |",
        "",
        "## 规则清单",
        "",
        build_rules_table().rstrip(),
        "",
        "## 相关环境变量与系统参数",
        "",
        "- `TUNING_MIN_SAMPLES`（默认 3）：反馈样本达到该数量才出规则；",
        "- `TUNING_LOW_HELPFUL_RATE`（默认 0.6）：T8「整体有帮助率偏低」的参考线；",
        "- `FEEDBACK_WINDOW_DAYS`（默认 30）：规则统计窗口。以上三项均可在「系统设置 → 系统参数」热生效。",
        "",
    ]
    return "\n".join(parts)


# ---------------- 审计动作 ----------------
def build_audit_md() -> str:
    aa, _ = _load_backend()
    parts = [
        "# 审计动作字典（自动生成）",
        "",
        GEN_NOTE,
        "",
        f"> 共 {len(aa.AUDIT_ACTIONS)} 个动作；数据源：`backend/app/audit_actions/` 包（`registry.py` 的 `AUDIT_ACTIONS`、`groups.py` 的 `GROUPS`，`app.audit_actions` 统一再导出）。"
        "审计日志页的中文标签与说明通过 `GET /api/audit/actions` 读取同一份字典，前端不再另维护。"
        "`backend/docs_gen_test.py` 会静态扫描全部 `auth.audit(...)` 调用，要求每个动作都在此登记。",
        "",
        "新增审计动作时：先在 `audit_actions/actions_*.py` 对应分组里登记（动作名 / 中文标签 / 说明 / 分组），再在代码里 `auth.audit(..., \"动作名\", ...)`。",
        "",
    ]
    for g in aa.GROUPS:
        items = [a for a in aa.AUDIT_ACTIONS if a["group"] == g]
        if not items:
            continue
        parts += [
            f"## {g}（{len(items)}）",
            "",
            "| 动作名 | 中文标签 | 说明 |",
            "| --- | --- | --- |",
        ]
        for a in items:
            parts.append(f"| `{a['code']}` | {_cell(a['label'])} | {_cell(a['desc'])} |")
        parts.append("")
    return "\n".join(parts)


# ---------------- 接口清单 ----------------
def _mcp_tools() -> list[tuple[str, str]]:
    """静态解析 mcp_server 模块/包里用 @mcp.tool() 注册的工具：[(名字, 说明首行)]。"""
    src = BACKEND_DIR / "app" / "mcp_server.py"
    pkg = BACKEND_DIR / "app" / "mcp_server"
    files = [src] if src.is_file() else sorted(pkg.glob("*.py")) if pkg.is_dir() else []
    out: list[tuple[str, str]] = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            decorated = False
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "tool":
                    decorated = True
                if isinstance(dec, ast.Attribute) and dec.attr == "tool":
                    decorated = True
            if not decorated:
                continue
            doc = (ast.get_docstring(node) or "").strip().splitlines()
            out.append((node.name, doc[0].strip() if doc else ""))
    return out


def _iter_api_routes(routes, prefix: str = ""):
    """展开 app.routes 里的全部 APIRoute（补全嵌套 include_router 的路径前缀）。

    新版 FastAPI（0.16x / Starlette 1.x）不再把 include_router 的路由平铺进 app.routes，
    而是包成 _IncludedRouter（内部 original_router）；路由器内部再 include 子路由时会再嵌套一层，
    且子路由的 route.path 是相对路径（如 /settings），完整前缀在该 _IncludedRouter 的
    include_context.prefix（已累计到顶层，如 /api/admin）。这里递归展开并补全路径以兼容新旧版本。
    """
    from types import SimpleNamespace

    from fastapi.routing import APIRoute, APIRouter

    for r in routes:
        if isinstance(r, APIRoute):
            path = r.path
            if prefix and not path.startswith(prefix):
                path = prefix + path
            if path == r.path:
                yield r
            else:
                yield SimpleNamespace(
                    path=path, methods=r.methods, description=r.description,
                    summary=r.summary, endpoint=r.endpoint,
                )
            continue
        inner = getattr(r, "original_router", None)
        if inner is not None and hasattr(inner, "routes"):
            ctx = getattr(r, "include_context", None)
            sub_prefix = getattr(ctx, "prefix", "") or prefix
            yield from _iter_api_routes(inner.routes, sub_prefix)
            continue
        if isinstance(r, APIRouter):
            yield from _iter_api_routes(r.routes, prefix + (getattr(r, "prefix", "") or ""))


def build_api_inventory() -> list[tuple[str, str, str, str]]:
    """返回按 (路径, 方法) 排序的 /api 路由：(方法, 路径, 说明, 处理函数)。"""
    _load_backend()
    from app.main import app

    rows: list[tuple[str, str, str, str]] = []
    for r in _iter_api_routes(app.routes):
        if not r.path.startswith("/api/"):
            continue
        desc = (r.description or r.summary or "").strip().splitlines()
        desc = desc[0].strip() if desc else ""
        handler = f"{r.endpoint.__module__.split('.')[-1]}.{r.endpoint.__name__}"
        for m in sorted(r.methods or ()):
            if m in ("GET", "POST", "PUT", "DELETE", "PATCH"):
                rows.append((m, r.path, desc, handler))
    rows.sort(key=lambda x: (x[1], x[0]))
    return rows


def build_api_md() -> str:
    rows = build_api_inventory()
    methods: dict[str, int] = {}
    for m, *_ in rows:
        methods[m] = methods.get(m, 0) + 1
    summary = " · ".join(f"{k} {v}" for k, v in sorted(methods.items()))
    tools = _mcp_tools()
    parts = [
        "# 接口清单（自动生成）",
        "",
        GEN_NOTE,
        "",
        f"> 数据源：FastAPI 应用实际注册的路由（`/api/*`），共 {len(rows)} 个（{summary}）。"
        "人工说明、权限要求与示例见《部署与使用文档》附录 A 与运行实例的 `/docs`（Swagger）。",
        "",
        "| 方法 | 路径 | 说明 | 处理函数 |",
        "| --- | --- | --- | --- |",
    ]
    for m, path, desc, handler in rows:
        parts.append(f"| {m} | `{path}` | {_cell(desc)} | `{handler}` |")
    parts += [
        "",
        f"## MCP 工具（{len(tools)} 个，挂在 `/mcp`）",
        "",
        "| 工具名 | 说明 |",
        "| --- | --- |",
    ]
    for name, desc in tools:
        parts.append(f"| `{name}` | {_cell(desc)} |")
    parts.append("")
    return "\n".join(parts)


# ---------------- 文件与标记区块 ----------------
def targets() -> dict[Path, str]:
    """全部自动生成产物：文件 → 期望内容。"""
    return {
        DOCS_DIR / "接口清单.md": build_api_md(),
        DOCS_DIR / "审计动作.md": build_audit_md(),
        DOCS_DIR / "调参规则.md": build_rules_md(),
    }


def _embedded_expected(usage_text: str) -> tuple[str, str]:
    """把《部署与使用文档》中 gen:rules 区块替换为最新表，返回 (期望全文, 当前区块内容)。"""
    if MARK_START not in usage_text or MARK_END not in usage_text:
        raise SystemExit(f"{USAGE_DOC.name} 缺少自动生成标记 {MARK_START} / {MARK_END}")
    a = usage_text.index(MARK_START) + len(MARK_START)
    b = usage_text.index(MARK_END)
    current = usage_text[a:b]
    fresh = "\n" + build_rules_table().rstrip() + "\n"
    return usage_text[:a] + fresh + usage_text[b:], current


def write_all() -> int:
    changed = 0
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    for path, content in targets().items():
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old != content:
            path.write_text(content, encoding="utf-8")
            changed += 1
            print(f"[write] {path.relative_to(KB_DIR)}")
        else:
            print(f"[ok]    {path.relative_to(KB_DIR)}（无变化）")
    usage = USAGE_DOC.read_text(encoding="utf-8")
    expected, current = _embedded_expected(usage)
    if expected != usage:
        USAGE_DOC.write_text(expected, encoding="utf-8")
        changed += 1
        print(f"[write] {USAGE_DOC.name}（规则表区块已刷新）")
    else:
        print(f"[ok]    {USAGE_DOC.name}（规则表区块无变化）")
    print(f"完成：{changed} 处已更新")
    return 0


def check() -> int:
    problems: list[str] = []
    for path, content in targets().items():
        rel = path.relative_to(KB_DIR)
        if not path.exists():
            problems.append(f"缺少生成文件：{rel}（运行 python tools/gen_docs.py --write）")
            continue
        if path.read_text(encoding="utf-8") != content:
            problems.append(f"文档落后于代码：{rel} 与生成结果不一致（运行 python tools/gen_docs.py --write）")
    usage = USAGE_DOC.read_text(encoding="utf-8")
    try:
        expected, _ = _embedded_expected(usage)
        if expected != usage:
            problems.append(f"文档落后于代码：{USAGE_DOC.name} 的规则表区块与 RULES 不一致")
    except SystemExit as e:
        problems.append(str(e))
    if problems:
        for p in problems:
            print("[FAIL]", p)
        return 1
    rows = build_api_inventory()
    print(f"[ok] 文档与代码一致：接口 {len(rows)} 个，docs/ 三份生成文件与使用文档规则表均为最新")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="从代码生成参考文档 / 校验文档一致性")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true", help="重新生成 docs/*.md 与使用文档规则表区块")
    g.add_argument("--check", action="store_true", help="只校验文档是否与代码一致（不一致退出码 1）")
    args = ap.parse_args()
    return write_all() if args.write else check()


if __name__ == "__main__":
    sys.exit(main())
