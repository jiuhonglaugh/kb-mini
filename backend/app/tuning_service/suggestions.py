"""单库调参建议（规则 T0~T8，只读、可解释；阈值与规则登记表见 common.py）。"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from .. import feedback_service, permissions, profiles, settings_store
from ..config import settings
from ..feedback_service.common import NOT_OUT_OF_SCOPE_SQL
from ..database import get_db
from .common import (
    AUDIT_SAMPLE_MIN,
    LOW_RATIO_TRIGGER,
    MAX_MULTIPLIER,
    MAX_SUGGESTIONS,
    MIN_CALLS_TRACK,
    MIN_NO_HIT_CALLS,
    MIN_SCORE_CLEAR_BELOW,
    MIN_SCORE_RATIO,
    MIN_SCORE_STEP,
    NO_HIT_RATE_TRIGGER,
    OUTDATED_SHARE_TRIGGER,
    REASON_SHARE_TRIGGER,
    SEV_RANK,
    _latest_ab_run,
    _pct,
)


def suggestions(user: dict, kb_id: int, days: Any = None) -> dict:
    """单库调参建议（只读；阈值与证据全部来自窗口内真实数据）。"""
    uid = int(user["id"])
    permissions.require_kb_access(uid, kb_id, "read")
    win = feedback_service._clamp_days(days, int(getattr(settings, "feedback_window_days", 30)))
    labels = feedback_service._last_days(win)
    since = labels[0] + " 00:00:00"
    with get_db() as conn:
        kb_row = conn.execute(
            """SELECT k.*, rp.name AS rerank_profile_name, rp.model AS rerank_profile_model
               FROM knowledge_bases k LEFT JOIN rerank_profiles rp ON rp.id=k.rerank_profile_id
               WHERE k.id=?""",
            (kb_id,),
        ).fetchone()
    if kb_row is None:
        raise HTTPException(status_code=404, detail="知识库不存在")
    kb = dict(kb_row)

    with get_db() as conn:
        fb_rows = [dict(r) for r in conn.execute(
            f"SELECT rating, reason, rerank, cause, doc_names, handled FROM feedback "
            f"WHERE kb_id=? AND created_at>=? AND {NOT_OUT_OF_SCOPE_SQL}",
            (kb_id, since),
        ).fetchall()]
        audit_rows = [dict(r) for r in conn.execute(
            """SELECT COALESCE(rerank,0) AS rr, COUNT(*) AS calls,
                      SUM(CASE WHEN hit_count>0 THEN 1 ELSE 0 END) AS hit_calls,
                      SUM(hit_count) AS hits, SUM(low_count) AS low_hits,
                      AVG(CASE WHEN hit_count>0 THEN top_score END) AS avg_top
               FROM audit_logs
               WHERE kb_id=? AND action IN ('retrieve','ask') AND status='success' AND created_at>=?
               GROUP BY COALESCE(rerank,0)""",
            (kb_id, since),
        ).fetchall()]
        c_row = conn.execute(
            "SELECT COUNT(*) AS chunks, AVG(LENGTH(content)) AS avg_len FROM chunks WHERE kb_id=?",
            (kb_id,),
        ).fetchone()
        doc_count = int(conn.execute(
            "SELECT COUNT(*) FROM documents WHERE kb_id=?", (kb_id,)
        ).fetchone()[0])
        latest_ab = _latest_ab_run(conn, kb_id)

    # ---------- 反馈样本 ----------
    total = len(fb_rows)
    up = sum(1 for r in fb_rows if int(r["rating"]) == 1)
    down = total - up
    helpful_rate = round(up / total, 4) if total else None
    down_unhandled = sum(1 for r in fb_rows if int(r["rating"]) == -1 and not int(r.get("handled") or 0))
    reasons: dict[str, int] = {}
    outdated_docs: dict[str, int] = {}
    for r in fb_rows:
        if int(r["rating"]) != -1:
            continue
        codes = feedback_service.reason_codes(r.get("reason"))
        for c in codes:
            reasons[c] = reasons.get(c, 0) + 1
        if "outdated" in codes:
            for nm in str(r.get("doc_names") or "").split("、"):
                nm = nm.strip()
                if nm:
                    outdated_docs[nm] = outdated_docs.get(nm, 0) + 1

    def share(code: str) -> float:
        return (reasons.get(code, 0) / down) if down else 0.0

    # ---------- 审计召回样本（双轨）----------
    tracks = {
        0: {"calls": 0, "hit_calls": 0, "hits": 0, "low_ratio": None, "avg_top": None},
        1: {"calls": 0, "hit_calls": 0, "hits": 0, "low_ratio": None, "avg_top": None},
    }
    for row in audit_rows:
        rr = 1 if int(row["rr"] or 0) else 0
        calls = int(row["calls"] or 0)
        hit_calls = int(row["hit_calls"] or 0)
        hits = int(row["hits"] or 0)
        low_hits = int(row["low_hits"] or 0)
        tracks[rr] = {
            "calls": calls, "hit_calls": hit_calls, "hits": hits,
            "low_ratio": round(low_hits / hits, 4) if hits else None,
            "avg_top": round(float(row["avg_top"]), 4) if row["avg_top"] is not None else None,
        }
    all_calls = tracks[0]["calls"] + tracks[1]["calls"]
    all_hit_calls = tracks[0]["hit_calls"] + tracks[1]["hit_calls"]
    no_hit_calls = all_calls - all_hit_calls
    no_hit_rate = round(no_hit_calls / all_calls, 4) if all_calls else 0.0
    plain_t, rerank_t = tracks[0], tracks[1]

    # ---------- 当前配置 ----------
    global_mult = max(1, int(getattr(settings, "rerank_candidate_multiplier", 3) or 3))
    global_min = float(getattr(settings, "rerank_min_score", 0.0) or 0.0)
    recall_low_line = float(getattr(settings, "recall_low_score", 0.45))
    rerank_low_line = float(getattr(settings, "rerank_low_score", 0.45))
    kb_bound = kb.get("rerank_profile_id") is not None
    kb_mult = kb.get("rerank_candidate_multiplier")
    kb_min = kb.get("rerank_min_score")
    eff_mult = int(kb_mult) if kb_mult is not None else global_mult
    eff_min = float(kb_min) if kb_min is not None else global_min
    team_id = kb.get("team_id")
    try:
        rec_row = profiles.resolve_rerank_profile(
            uid, team_id, None, int(kb["rerank_profile_id"]) if kb_bound else None,
        )
    except HTTPException:
        rec_row = None
    resolved_profile = None
    if rec_row is not None:
        resolved_profile = {
            "id": int(rec_row["id"]), "name": rec_row["name"] or "",
            "model": rec_row["model"] or "",
        }
    rerank_on_in_settings = bool(settings_store.effective(uid).get("rerank_enabled", True))

    chunks = int(c_row["chunks"] or 0) if c_row else 0
    avg_chunk_len = round(float(c_row["avg_len"] or 0), 1) if c_row and c_row["avg_len"] is not None else 0.0

    sample = {
        "feedback_total": total, "up": up, "down": down,
        "down_ratio": round(down / total, 4) if total else 0.0,
        "helpful_rate": helpful_rate, "down_unhandled": down_unhandled,
        "reasons": [
            {"code": c, "label": feedback_service.REASONS.get(c, c), "count": n}
            for c, n in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "calls": all_calls, "hit_calls": all_hit_calls, "no_hit_calls": no_hit_calls,
        "no_hit_rate": no_hit_rate, "plain": plain_t, "rerank": rerank_t,
        "latest_ab": latest_ab,
        "chunks": chunks, "docs": doc_count, "avg_chunk_len": avg_chunk_len,
        "window_days": win,
    }
    current = {
        "rerank_profile_id": int(kb["rerank_profile_id"]) if kb_bound else None,
        "rerank_profile_name": kb.get("rerank_profile_name") or "",
        "rerank_profile_model": kb.get("rerank_profile_model") or "",
        "rerank_candidate_multiplier": int(kb_mult) if kb_mult is not None else None,
        "rerank_min_score": float(kb_min) if kb_min is not None else None,
        "effective_multiplier": eff_mult,
        "effective_min_score": eff_min,
        "resolved_profile": resolved_profile,
        "rerank_enabled_setting": rerank_on_in_settings,
        "recall_low_line": recall_low_line,
        "rerank_low_line": rerank_low_line,
    }

    out: list[dict] = []

    def add(code: str, severity: str, title: str, summary: str, evidence: list[dict],
            cur_text: str, suggested: str, apply: dict | None = None,
            action: str = "apply", link: dict | None = None) -> None:
        out.append({
            "code": code, "severity": severity, "title": title, "summary": summary,
            "evidence": evidence, "current": cur_text, "suggested": suggested,
            "apply": apply, "action": action, "link": link,
        })

    def _seal() -> dict:
        out.sort(key=lambda s: (SEV_RANK.get(s["severity"], 9), s["code"]))
        return {
            "kb_id": kb_id, "kb_name": kb["name"], "window_days": win,
            "generated_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"),
            "sample": sample, "current": current,
            "suggestions": out[:MAX_SUGGESTIONS],
        }

    # ---------- T0：样本不足 / 待重建 ----------
    if str(kb.get("index_status") or "ready") != "ready":
        add("TR", "info", f"「{kb['name']}」待重建索引",
            "知识库更换过向量化接口，当前索引状态不是 ready；请先重建索引，再查看调参建议。",
            [{"label": "索引状态", "value": str(kb.get("index_status"))}],
            str(kb.get("index_status")), "先到知识库对全部文档重建索引", action="none")
        return _seal()

    enough_fb = total >= int(getattr(settings, "tuning_min_samples", 3) or 3)
    enough_audit = all_calls >= AUDIT_SAMPLE_MIN
    if not enough_fb and not enough_audit:
        add("T0", "info", "样本不足，暂不生成调参建议",
            f"近 {win} 天该库只有 {total} 条反馈、{all_calls} 次检索记录，数据太少，结论不可靠。"
            f"继续使用并收集反馈（至少 {int(getattr(settings, 'tuning_min_samples', 3) or 3)} 条反馈或 "
            f"{AUDIT_SAMPLE_MIN} 次检索）后再来查看。",
            [{"label": "用户反馈", "value": f"{total} 条"}, {"label": "检索/问答", "value": f"{all_calls} 次"}],
            "—", "继续收集反馈与检索记录", action="none")
        return _seal()

    fb_ev = []
    if total:
        fb_ev = [
            {"label": "用户反馈", "value": f"{total} 条（好评 {up} / 差评 {down}）"},
            {"label": "有帮助率", "value": _pct(helpful_rate)},
        ]

    # ---------- T1：未重排轨偏弱 → 绑定重排 ----------
    t1_emitted = False
    if not kb_bound:
        p_calls = plain_t["hit_calls"]
        weak_plain = p_calls >= MIN_CALLS_TRACK and (
            (plain_t["avg_top"] is not None and plain_t["avg_top"] < recall_low_line)
            or (plain_t["low_ratio"] is not None and plain_t["low_ratio"] >= LOW_RATIO_TRIGGER)
        )
        if weak_plain:
            t1_emitted = True
            ev = [
                {"label": "未重排检索", "value": f"命中 {p_calls} 次 / 共 {plain_t['calls']} 次"},
                {"label": "平均 top1 分", "value": f"{plain_t['avg_top']:.2f}（参考线 {recall_low_line}）"},
                {"label": "低分占比", "value": _pct(plain_t["low_ratio"])},
            ]
            if no_hit_calls:
                ev.append({"label": "未命中", "value": f"{no_hit_calls} / {all_calls}（{_pct(no_hit_rate)}）"})
            ev.extend(fb_ev)
            core = (
                f"未重排轨近 {win} 天命中 {p_calls} 次检索，平均 top1 分 {plain_t['avg_top']:.2f}"
                f"（参考线 {recall_low_line}）、低分占比 {_pct(plain_t['low_ratio'])}"
            )
            if rec_row is not None:
                rec_id = int(rec_row["id"])
                rec_name = rec_row["name"] or f"接口#{rec_id}"
                rec_model = rec_row["model"] or ""
                summary = core + "，建议启用重排序精排提升排序质量。"
                if not rerank_on_in_settings:
                    summary += "另外「系统设置 → 检索与切块 → 启用重排序」当前为关闭，应用后还需开启。"
                add("T1", "high", f"为「{kb['name']}」绑定重排序接口", summary, ev,
                    "未绑定重排序接口（走自动解析）",
                    f"绑定「{rec_name}」" + (f"（{rec_model}）" if rec_model else "")
                    + f" · 候选倍率 {eff_mult}",
                    apply={"rerank_profile_id": rec_id, "rerank_candidate_multiplier": eff_mult})
            else:
                add("T1", "high", f"为「{kb['name']}」配置并绑定重排序接口",
                    core + "，但当前没有可用的重排序接口（个人默认 / 团队默认均未配置）。",
                    ev, "未绑定且无可用重排序接口",
                    "先在「系统设置 → 重排序接口」添加接口，再回来为库绑定",
                    action="link", link={"route": "/settings?tab=rerank", "label": "去配置重排序接口"})

    # ---------- T2：漏召回 → 扩大候选池 ----------
    if kb_bound and eff_mult < MAX_MULTIPLIER and (
        (share("not_found") >= REASON_SHARE_TRIGGER and down >= 2)
        or no_hit_rate >= NO_HIT_RATE_TRIGGER
    ):
        new_mult = min(MAX_MULTIPLIER, eff_mult + 2)
        cand_now = min(max(5 * eff_mult, 10), 50)
        cand_new = min(max(5 * new_mult, 10), 50)
        ev = [
            {"label": "未命中", "value": f"{no_hit_calls} / {all_calls}（{_pct(no_hit_rate)}）"},
            {"label": "「没找到相关内容」差评", "value": f"{reasons.get('not_found', 0)} 条（占差评 {_pct(share('not_found'))}）"},
            {"label": "当前候选池", "value": f"倍率 {eff_mult}（Top-5 时约 {cand_now} 条候选）"},
        ]
        add("T2", "medium", f"扩大「{kb['name']}」的重排候选池",
            f"近 {win} 天未命中率 {_pct(no_hit_rate)}，差评中 {_pct(share('not_found'))} 指向「没找到相关内容」，"
            "说明粗排候选池偏小；提高倍率让重排有更多候选可挑。",
            ev, f"候选池倍率 {eff_mult}", f"候选池倍率 {new_mult}（Top-5 时约 {cand_new} 条候选）",
            apply={"rerank_candidate_multiplier": new_mult})

    # ---------- T3A：过滤线过高 → 降低/清空 ----------
    if kb_bound and kb_min is not None and eff_min > 0 and no_hit_calls >= MIN_NO_HIT_CALLS and (
        no_hit_rate >= NO_HIT_RATE_TRIGGER or share("not_found") >= REASON_SHARE_TRIGGER
    ):
        cur_min = round(eff_min, 2)
        new_val = max(0.0, round(cur_min - MIN_SCORE_STEP, 2))
        apply_val = -1 if new_val <= MIN_SCORE_CLEAR_BELOW else new_val
        suggested = (
            "清空库级精排过滤线覆盖（回退全局默认）" if apply_val == -1
            else f"精排过滤线 {cur_min} → {new_val}"
        )
        ev = [
            {"label": "当前过滤线", "value": f"{cur_min}（低于该分的片段会被过滤）"},
            {"label": "未命中", "value": f"{no_hit_calls} / {all_calls}（{_pct(no_hit_rate)}）"},
            {"label": "「没找到相关内容」差评", "value": f"{reasons.get('not_found', 0)} 条（占差评 {_pct(share('not_found'))}）"},
        ]
        add("T3A", "medium", f"降低「{kb['name']}」的精排过滤线",
            f"精排过滤线 {cur_min} 偏高，且已出现 {no_hit_calls} 次未命中；适当降低以免把可用片段提前过滤掉。",
            ev, f"精排过滤线 {cur_min}", suggested, apply={"rerank_min_score": apply_val})

    # ---------- T3B：过滤线过低 → 提升 ----------
    if kb_bound and eff_min <= 0 and down >= 2 and share("irrelevant_source") >= REASON_SHARE_TRIGGER:
        new_min = round(rerank_low_line * MIN_SCORE_RATIO, 2)
        ev = [
            {"label": "当前过滤线", "value": "0（不过滤）"},
            {"label": "「来源不相关」差评", "value": f"{reasons.get('irrelevant_source', 0)} 条（占差评 {_pct(share('irrelevant_source'))}）"},
            {"label": "重排参考线", "value": str(rerank_low_line)},
        ]
        add("T3B", "medium", f"为「{kb['name']}」设置精排过滤线",
            f"差评中 {_pct(share('irrelevant_source'))} 指向「引用的来源不相关」且当前不过滤，"
            f"可设置过滤线（约参考线 × {MIN_SCORE_RATIO}）挡掉低相关片段。",
            ev, "精排过滤线 0（不过滤）", f"精排过滤线 {new_min}", apply={"rerank_min_score": new_min})

    # ---------- T4：检索参数对比指引 ----------
    if not t1_emitted and (
        (down >= 2 and (share("not_found") + share("incomplete")) >= 0.5)
        or no_hit_rate >= NO_HIT_RATE_TRIGGER
    ):
        ev = [{"label": "「没找到/不完整」差评", "value": f"{reasons.get('not_found', 0) + reasons.get('incomplete', 0)} 条（占差评 {_pct(share('not_found') + share('incomplete'))}）"},
              {"label": "未命中", "value": f"{no_hit_calls} / {all_calls}（{_pct(no_hit_rate)}）"}]
        add("T4", "info", "用评测集对比检索参数", "漏召回类差评偏多；建议建评测集对比 top_k、混合检索与重排开关的实际效果，再决定调什么。",
            ev, "检索参数未做对比验证", "在「检索评测」建评测集跑一轮 A/B", action="link",
            link={"route": "/eval", "label": "去检索评测"})

    # ---------- T5：切块检查 ----------
    quality_share = share("wrong_answer") + share("incomplete") + share("irrelevant_source") + share("unclear")
    if down >= 2 and (
        quality_share >= 0.5
        or (rerank_t["low_ratio"] or 0) >= LOW_RATIO_TRIGGER
        or (plain_t["low_ratio"] or 0) >= LOW_RATIO_TRIGGER
    ):
        avg_per_doc = round(chunks / doc_count, 1) if doc_count else 0
        ev = [
            {"label": "平均切块长度", "value": f"{avg_chunk_len} 字"},
            {"label": "平均每文档切块数", "value": str(avg_per_doc)},
            {"label": "当前切块设置", "value": f"chunk_size={kb.get('chunk_size')} / overlap={kb.get('chunk_overlap')}"},
        ]
        add("T5", "info", f"检查「{kb['name']}」的切块设置",
            "答案质量类差评或低分召回偏多，常见原因是切块过长（要点被稀释）或过短（上下文断裂）；"
            "建议在「解析与切块」调整后对文档重建索引，再用评测集验证。",
            ev, "沿用当前切块设置", "到知识库调整切块方法并重建索引", action="link",
            link={"route": f"/kb/{kb_id}", "label": "去知识库调整切块"})

    # ---------- T6：文档过时 ----------
    if down >= 2 and share("outdated") >= OUTDATED_SHARE_TRIGGER:
        top_docs = sorted(outdated_docs.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        ev = [{"label": "「内容已过时」差评", "value": f"{reasons.get('outdated', 0)} 条（占差评 {_pct(share('outdated'))}）"}]
        if top_docs:
            ev.append({"label": "涉及文档", "value": "、".join(f"{n}（{c} 次）" for n, c in top_docs)})
        add("T6", "medium", f"更新「{kb['name']}」的过时文档",
            "多条差评指出内容已过时，这类问题靠调检索参数解决不了，需要更新或替换对应文档后重建索引。",
            ev, "沿用现有文档", "更新过时文档并重建索引", action="manual",
            link={"route": f"/kb/{kb_id}", "label": "去知识库更新文档"})

    # ---------- T7：重排无增益 ----------
    if kb_bound and latest_ab is not None and latest_ab["delta_mrr"] <= 0 and latest_ab["delta_recall"] <= 0:
        ev = [
            {"label": "最新 A/B 评测", "value": f"#{latest_ab['run_id']}（{latest_ab['dataset_name'] or '评测集'}）"},
            {"label": "ΔMRR / ΔRecall@K", "value": f"{latest_ab['delta_mrr']:+.4f} / {latest_ab['delta_recall']:+.4f}"},
            {"label": "平均耗时变化", "value": f"{latest_ab['delta_elapsed_ms']:+d} ms"},
        ]
        add("T7", "info", f"「{kb['name']}」的重排暂无增益，可考虑清空库级绑定",
            f"绑定重排后的最新 A/B 评测（#{latest_ab['run_id']}）MRR 与 Recall@K 均未提升，重排只增加耗时；"
            "建议清空本库的重排绑定，回退到自动解析（个人/团队默认接口）。若仍要使用重排，请先优化评测集再复测。",
            ev, f"绑定「{kb.get('rerank_profile_name') or kb['rerank_profile_id']}」",
            "清空库级重排绑定（回退自动解析）",
            apply={"rerank_profile_id": 0, "rerank_candidate_multiplier": 0, "rerank_min_score": -1})

    # ---------- T8：整体有帮助率偏低 → 汇总提示 ----------
    low_helpful_line = float(getattr(settings, "tuning_low_helpful_rate", 0.6) or 0.6)
    if helpful_rate is not None and total >= int(getattr(settings, "tuning_min_samples", 3) or 3) \
            and helpful_rate < low_helpful_line:
        t8_ev = [
            {"label": "有帮助率", "value": f"{_pct(helpful_rate)}（参考线 {_pct(low_helpful_line)}）"},
            {"label": "用户反馈", "value": f"{total} 条（好评 {up} / 差评 {down}）"},
            {"label": "未处理差评", "value": f"{down_unhandled} 条"},
        ]
        if reasons:
            top_code, top_n = sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))[0]
            top_reason = feedback_service.REASONS.get(top_code, top_code)
            t8_ev.append({"label": "主要差评原因",
                          "value": f"{top_reason}（{top_n} 条，占差评 {_pct(share(top_code))}）"})
        add("T8", "medium", f"「{kb['name']}」的用户有帮助率偏低（{_pct(helpful_rate)}）",
            f"近 {win} 天该库有帮助率 {_pct(helpful_rate)}，低于参考线 {_pct(low_helpful_line)}；"
            f"{down} 条差评中还有 {down_unhandled} 条未处理。整体满意度偏弱，"
            "建议先到「反馈与调优 → 差评工作台」逐条查看原因并处理，再结合下列具体规则调参。",
            t8_ev, f"有帮助率 {_pct(helpful_rate)}",
            f"到「差评工作台」处理未处理差评，把有帮助率提升到 {_pct(low_helpful_line)} 以上",
            action="manual")

    return _seal()
