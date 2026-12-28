from __future__ import annotations

import re

from app.engines.progress_sim import compute_effective_state
from app.engines.timeline_engine import shortest_travel_days
from app.models.schemas import ChapterCard, RegressionIssue
from app.storage.fs_store import NovelFileStore


def run_regression_tests(
    store: NovelFileStore,
    only_chapter_id: str | None = None,
    prose_overrides: dict[str, str] | None = None,
) -> list[RegressionIssue]:
    """Runs all zero-token deterministic Story Regression Tests across the novel (or one chapter)."""
    sb = store.load_storyboard()
    chapters = sorted(sb.chapters, key=lambda c: c.number)
    if only_chapter_id:
        chapters = [c for c in chapters if c.id == only_chapter_id]

    tests = [t for t in store.load_regression_tests() if t.enabled]
    enabled_cats = {t.category for t in tests if t.rule_type == "builtin"}
    chars = store.load_characters()
    deltas = store.load_progress_deltas()
    systems = store.load_power_systems()
    world = store.load_world()
    plot = store.load_plot()
    loc_names = {l.id: l.name for l in world.locations}

    issues: list[RegressionIssue] = []

    # Collect all defined skills for unlock checks
    all_skills: list[str] = []
    for sys_obj in systems:
        for sk in sys_obj.skills:
            if sk.name not in all_skills:
                all_skills.append(sk.name)
    for d in deltas:
        for s in d.skills_unlocked:
            if s not in all_skills:
                all_skills.append(s)

    # Track character last seen location/day across sorted chapters
    all_sorted_chapters = sorted(sb.chapters, key=lambda c: c.number)
    char_last_seen: dict[str, tuple[ChapterCard, str]] = {}

    for ch in all_sorted_chapters:
        prose = (prose_overrides or {}).get(ch.id)
        if prose is None:
            prose = store.load_chapter_prose(ch.id)
        prose_lower = prose.lower()
        is_target = (only_chapter_id is None) or (ch.id == only_chapter_id)

        # 1. Dead / absent character check
        if is_target and "life" in enabled_cats:
            for char in chars:
                eff = compute_effective_state(char, deltas, ch.number, ch.story_day)
                if eff.status in ("dead", "unconscious", "missing"):
                    present_in_meta = char.id in ch.present_character_ids or char.id == ch.pov_character_id
                    mentioned_acting = False
                    if prose_lower:
                        for name in [char.name, *char.aliases]:
                            if not name:
                                continue
                            if re.search(
                                rf"\b{re.escape(name)}\s+(?:said|whispered|shouted|walked|ran|smiled|drew|struck|asked|nodded)\b",
                                prose,
                                re.IGNORECASE,
                            ):
                                mentioned_acting = True
                                break
                    if present_in_meta or mentioned_acting:
                        issues.append(
                            RegressionIssue(
                                test_id="builtin_life",
                                test_name="Dead/Absent Character Continuity",
                                category="life",
                                severity="error",
                                chapter_number=ch.number,
                                message=f"'{char.name}' is marked '{eff.status}' in Ch {ch.number} but appears active.",
                                suggestion="Remove action, add flashback tag, or update character status delta.",
                            )
                        )

        # 2. Knowledge leak check
        if is_target and "knowledge" in enabled_cats and prose_lower:
            present_ids = set(ch.present_character_ids)
            if ch.pov_character_id:
                present_ids.add(ch.pov_character_id)
            for char in chars:
                if char.id not in present_ids:
                    continue
                for kf in char.knowledge:
                    if kf.learned_in_chapter > ch.number:
                        for kw in kf.keywords:
                            if kw.strip() and kw.lower() in prose_lower:
                                issues.append(
                                    RegressionIssue(
                                        test_id="builtin_knowledge",
                                        test_name="Knowledge Leak Check",
                                        category="knowledge",
                                        severity="error",
                                        chapter_number=ch.number,
                                        message=f"Potential knowledge leak: '{char.name}' references '{kw}' before Ch {kf.learned_in_chapter}.",
                                        evidence=f"Secret: {kf.fact}",
                                        suggestion="Reword so character does not know this secret yet, or move learned_in_chapter earlier.",
                                    )
                                )
                                break

        # 3. Skill before unlock check
        if is_target and "unlock" in enabled_cats and prose_lower and all_skills:
            pov_char = next((c for c in chars if c.id == ch.pov_character_id), None)
            if pov_char:
                eff = compute_effective_state(pov_char, deltas, ch.number, ch.story_day)
                unlocked_lower = {s.lower() for s in eff.skills_unlocked}
                for sk_name in all_skills:
                    if sk_name.lower() in unlocked_lower:
                        continue
                    if re.search(rf"\b{re.escape(sk_name)}\b", prose, re.IGNORECASE):
                        issues.append(
                            RegressionIssue(
                                test_id="builtin_unlock",
                                test_name="Skill Unlock Continuity",
                                category="unlock",
                                severity="error",
                                chapter_number=ch.number,
                                message=f"POV '{pov_char.name}' mentions skill '{sk_name}' before it is unlocked (at Ch {ch.number}).",
                                suggestion="Add a ProgressDelta unlocking this skill or remove the skill usage.",
                            )
                        )

        # 3b. Physical trait drift check (eye & hair color)
        if is_target and "trait" in enabled_cats and prose_lower:
            color_words = ("blue", "green", "gray", "grey", "brown", "amber", "hazel", "red", "violet", "black", "gold")
            hair_words = ("black", "dark", "brown", "blonde", "blond", "red", "auburn", "silver", "white", "gray", "grey", "golden")
            for char in chars:
                canon_eye = char.physical.eye_color.strip().lower()
                canon_hair = char.physical.hair.strip().lower()
                for name in [char.name, *char.aliases]:
                    if not name:
                        continue
                    if canon_eye:
                        for tm in re.finditer(
                            rf"\b{re.escape(name)}\b[^.!?]{{0,60}}\b({'|'.join(color_words)})\s+eyes\b",
                            prose,
                            re.IGNORECASE,
                        ):
                            found_color = tm.group(1).lower()
                            norm_found = "gray" if found_color == "grey" else found_color
                            norm_canon = "gray" if canon_eye == "grey" else canon_eye
                            if norm_found != norm_canon:
                                issues.append(
                                    RegressionIssue(
                                        test_id="builtin_trait",
                                        test_name="Physical Trait Drift",
                                        category="trait",
                                        severity="warning",
                                        chapter_number=ch.number,
                                        message=f"Trait drift for '{char.name}': prose says '{found_color} eyes' but canon is '{canon_eye}'.",
                                        evidence=tm.group(0)[:100],
                                        suggestion=f"Update prose to '{canon_eye} eyes' or record a trait_updates ProgressDelta.",
                                    )
                                )
                                break
                    if canon_hair:
                        canon_hair_color = next((hw for hw in hair_words if hw in canon_hair), "")
                        if canon_hair_color:
                            norm_canon_hair = "gray" if canon_hair_color == "grey" else ("blonde" if canon_hair_color == "blond" else canon_hair_color)
                            for tm in re.finditer(
                                rf"\b{re.escape(name)}\b[^.!?]{{0,60}}\b({'|'.join(hair_words)})\s+hair\b",
                                prose,
                                re.IGNORECASE,
                            ):
                                found_hair = tm.group(1).lower()
                                norm_found_hair = "gray" if found_hair == "grey" else ("blonde" if found_hair == "blond" else found_hair)
                                # Treat 'dark' and 'black'/'brown' as compatible to avoid false positives
                                if norm_canon_hair == "dark" and norm_found_hair in ("black", "brown"):
                                    continue
                                if norm_found_hair == "dark" and norm_canon_hair in ("black", "brown"):
                                    continue
                                if norm_found_hair != norm_canon_hair:
                                    issues.append(
                                        RegressionIssue(
                                            test_id="builtin_trait",
                                            test_name="Physical Trait Drift",
                                            category="trait",
                                            severity="warning",
                                            chapter_number=ch.number,
                                            message=f"Trait drift for '{char.name}': prose says '{found_hair} hair' but canon is '{char.physical.hair}'.",
                                            evidence=tm.group(0)[:100],
                                            suggestion=f"Update prose to match '{char.physical.hair}' or record a trait_updates ProgressDelta.",
                                        )
                                    )
                                    break

        # 4. Travel feasibility check
        if ch.location_id:
            for cid in set(ch.present_character_ids + ([ch.pov_character_id] if ch.pov_character_id else [])):
                if cid in char_last_seen:
                    prev_ch, prev_loc = char_last_seen[cid]
                    if prev_loc != ch.location_id and world.edges:
                        gap = ch.story_day - prev_ch.story_day
                        needed = shortest_travel_days(world, prev_loc, ch.location_id)
                        if is_target and "travel" in enabled_cats and needed is not None and gap + 1e-6 < needed:
                            cname = next((c.name for c in chars if c.id == cid), cid)
                            issues.append(
                                RegressionIssue(
                                    test_id="builtin_travel",
                                    test_name="Travel Time Feasibility",
                                    category="travel",
                                    severity="error",
                                    chapter_number=ch.number,
                                    message=(
                                        f"Impossible travel for '{cname}': {loc_names.get(prev_loc, prev_loc)} "
                                        f"-> {loc_names.get(ch.location_id, ch.location_id)} takes {needed:.1f}d, "
                                        f"only {gap:.1f}d elapsed since Ch {prev_ch.number}."
                                    ),
                                    suggestion="Increase chapter story_day or add a faster travel edge.",
                                )
                            )
                char_last_seen[cid] = (ch, ch.location_id)

        # 5. Custom regression tests
        if is_target:
            for tst in tests:
                if tst.rule_type == "builtin":
                    continue
                if ch.number < tst.applies_from_chapter:
                    continue
                if tst.applies_to_chapter is not None and ch.number > tst.applies_to_chapter:
                    continue
                if not tst.pattern:
                    continue
                if tst.rule_type == "must_contain" and tst.pattern.lower() not in prose_lower:
                    issues.append(
                        RegressionIssue(
                            test_id=tst.id,
                            test_name=tst.name,
                            category=tst.category,
                            severity=tst.severity,
                            chapter_number=ch.number,
                            message=f"Required phrase '{tst.pattern}' not found.",
                        )
                    )
                elif tst.rule_type == "must_not_contain" and tst.pattern.lower() in prose_lower:
                    issues.append(
                        RegressionIssue(
                            test_id=tst.id,
                            test_name=tst.name,
                            category=tst.category,
                            severity=tst.severity,
                            chapter_number=ch.number,
                            message=f"Forbidden phrase '{tst.pattern}' found.",
                        )
                    )
                elif tst.rule_type == "regex_forbidden":
                    try:
                        m = re.search(tst.pattern, prose, re.IGNORECASE)
                        if m:
                            issues.append(
                                RegressionIssue(
                                    test_id=tst.id,
                                    test_name=tst.name,
                                    category=tst.category,
                                    severity=tst.severity,
                                    chapter_number=ch.number,
                                    message=f"Forbidden pattern matched: '{m.group(0)[:80]}'.",
                                )
                            )
                    except re.error:
                        pass

    # 6. Rank regression & inventory overdraft checks (novel-level delta replay)
    if "rank" in enabled_cats or "inventory" in enabled_cats:
        for char in chars:
            prev_rank = 0
            resources: dict[str, float] = {}
            for d in sorted([x for x in deltas if x.character_id == char.id], key=lambda x: x.chapter_number):
                new_rank = prev_rank + d.rank_numeric_delta
                if "rank" in enabled_cats and new_rank < prev_rank and not d.rank_reason.strip():
                    issues.append(
                        RegressionIssue(
                            test_id="builtin_rank",
                            test_name="Rank Regression Check",
                            category="rank",
                            severity="warning",
                            chapter_number=d.chapter_number,
                            message=f"Silent rank regression for '{char.name}' ({prev_rank} -> {new_rank}) without reason.",
                            suggestion="Add a rank_reason (e.g., injury, sealing, curse) or fix rank_numeric_delta.",
                        )
                    )
                prev_rank = new_rank

                if "inventory" in enabled_cats:
                    for key, val in d.resource_deltas.items():
                        resources[key] = resources.get(key, 0.0) + val
                        if resources[key] < -1e-6:
                            issues.append(
                                RegressionIssue(
                                    test_id="builtin_inventory",
                                    test_name="Resource / Inventory Overdraft",
                                    category="inventory",
                                    severity="warning",
                                    chapter_number=d.chapter_number,
                                    message=f"Overdraft for '{char.name}': '{key}' dropped to {resources[key]:.1f}.",
                                    suggestion="Ensure resource gain occurs before expenditure.",
                                )
                            )

    # 7. MICE Quotient nesting check
    if "mice" in enabled_cats and plot.mice_threads:
        events: list[tuple[int, str, str, str]] = []
        for mt in plot.mice_threads:
            events.append((mt.opened_chapter, "open", mt.id, mt.title))
            if mt.closed_chapter is not None:
                events.append((mt.closed_chapter, "close", mt.id, mt.title))
        events.sort(key=lambda x: (x[0], 0 if x[1] == "open" else 1))
        stack: list[tuple[str, str]] = []
        for ch_num, kind, mid, title in events:
            if kind == "open":
                stack.append((mid, title))
            elif kind == "close":
                if stack and stack[-1][0] == mid:
                    stack.pop()
                elif any(x[0] == mid for x in stack):
                    top_title = stack[-1][1]
                    issues.append(
                        RegressionIssue(
                            test_id="builtin_mice",
                            test_name="MICE Nesting Order",
                            category="mice",
                            severity="warning",
                            chapter_number=ch_num,
                            message=f"MICE nesting violation: '{title}' closed before inner thread '{top_title}'.",
                            suggestion="Close inner MICE threads before outer threads for stronger emotional resolution.",
                        )
                    )
                    stack = [x for x in stack if x[0] != mid]

    return issues
