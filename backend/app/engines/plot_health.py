from __future__ import annotations

from app.engines.ai_tell_linter import detect_ai_tells
from app.engines.regression_tests import run_regression_tests
from app.engines.style_sheet_lint import lint_style_sheet
from app.engines.timeline_engine import validate_timeline
from app.models.schemas import AuditReport
from app.plugins.manager import run_plugin_linters
from app.storage.fs_store import NovelFileStore, count_words


def run_whole_novel_audit(store: NovelFileStore) -> AuditReport:
    meta = store.load_metadata()
    sb = store.load_storyboard()
    style = store.load_style_sheet()
    plot = store.load_plot()
    world = store.load_world()
    timeline = store.load_timeline()

    chapters = sorted(sb.chapters, key=lambda c: c.number)
    latest_ch = chapters[-1].number if chapters else 1

    total_words = 0
    ai_tell_scores: list[int] = []
    style_warnings: list[dict] = []
    tension_curve: list[dict] = []

    for ch in chapters:
        prose = store.load_chapter_prose(ch.id)
        wc = count_words(prose)
        total_words += wc
        ai_res = detect_ai_tells(prose, style.banned_cliches, style.max_em_dashes_per_1000_words)
        if wc > 0:
            ai_tell_scores.append(ai_res["score"])
        for sw in lint_style_sheet(prose, style):
            style_warnings.append({"chapter_number": ch.number, **sw})
        for pf in run_plugin_linters(prose):
            style_warnings.append(
                {
                    "chapter_number": ch.number,
                    "rule": f"plugin:{pf['plugin_id']}:{pf['rule_id']}",
                    "severity": pf["severity"],
                    "message": f"[{pf['plugin_name']}] {pf['message']}",
                    "count": pf["count"],
                }
            )
        tension_curve.append(
            {
                "chapter_number": ch.number,
                "title": ch.title,
                "tension": ch.tension,
                "word_count": wc,
                "ai_tell_score": ai_res["score"],
            }
        )

    reg_issues = run_regression_tests(store)
    timeline_issues = validate_timeline(timeline, world)

    # Thread-debt scoring
    thread_debt: list[dict] = []
    for thr in plot.open_threads:
        if thr.resolved:
            continue
        gap = max(0, latest_ch - thr.last_touched_chapter)
        debt_score = gap * thr.urgency
        thread_debt.append(
            {
                "thread_id": thr.id,
                "title": thr.title,
                "last_touched_chapter": thr.last_touched_chapter,
                "chapters_dormant": gap,
                "urgency": thr.urgency,
                "debt_score": debt_score,
            }
        )
    thread_debt.sort(key=lambda x: x["debt_score"], reverse=True)

    # Unfired Chekhov's guns / promises
    unfired_promises = [p for p in plot.promises if p.status != "paid"]

    # Recommendations
    recommendations: list[str] = []
    err_count = sum(1 for i in reg_issues if i.severity == "error")
    if err_count:
        recommendations.append(f"Fix {err_count} blocking continuity regression error(s).")
    if timeline_issues:
        recommendations.append(f"Resolve {len(timeline_issues)} timeline/causal conflict(s).")
    if thread_debt and thread_debt[0]["chapters_dormant"] >= 3:
        recommendations.append(f"Consider touching dormant thread '{thread_debt[0]['title']}' (silent {thread_debt[0]['chapters_dormant']} chapters).")
    avg_ai = int(sum(ai_tell_scores) / len(ai_tell_scores)) if ai_tell_scores else 0
    if avg_ai > 30:
        recommendations.append(f"Average AI-Tell risk score is {avg_ai}/100. Run Line Edit or reduce contrast templates/buzzwords.")

    # Health score (0-100)
    penalty = err_count * 12 + (len(reg_issues) - err_count) * 4 + len(timeline_issues) * 8 + min(25, avg_ai // 3)
    health_score = max(0, 100 - penalty)

    return AuditReport(
        novel_id=meta.id,
        total_chapters=len(chapters),
        total_words=total_words,
        health_score=health_score,
        regression_issues=reg_issues,
        ai_tell_summary={
            "average_score": avg_ai,
            "chapters_scanned": len(ai_tell_scores),
        },
        style_warnings=style_warnings,
        thread_debt=thread_debt,
        unfired_promises=unfired_promises,
        tension_curve=tension_curve,
        timeline_issues=timeline_issues,
        recommendations=recommendations,
    )
