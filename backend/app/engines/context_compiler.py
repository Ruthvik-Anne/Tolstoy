from __future__ import annotations

import hashlib
import re

from app.engines.progress_sim import compute_effective_state
from app.models.schemas import (
    ChapterCard,
    ContextItem,
    ContextPacket,
    PlotData,
    Storyboard,
)
from app.storage.fs_store import NovelFileStore


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _matches_keywords(haystack: str, keywords: list[str]) -> str | None:
    lower = haystack.lower()
    for kw in keywords:
        k = kw.strip().lower()
        # Whole words (plus plural/possessive), so "Al" does not fire on "also".
        if k and re.search(rf"(?<![a-z0-9]){re.escape(k)}(?:e?s|'s|’s)?(?![a-z0-9])", lower):
            return kw
    return None


STORY_SO_FAR_TOKENS = 1500


def _story_so_far(chapters: list[ChapterCard]) -> str:
    """Most recent chapters first claim the budget; printed in reading order."""
    lines: list[str] = []
    used = 0
    for c in sorted(chapters, key=lambda c: c.number, reverse=True):
        # An unwritten chapter's brief is a plan, not something that happened.
        gist = c.summary or (c.brief if c.word_count else "")
        if not gist:
            continue
        line = f"- Ch {c.number} {c.title}: {gist.strip()}"
        used += estimate_tokens(line)
        if used > STORY_SO_FAR_TOKENS:
            break
        lines.append(line)
    return "STORY SO FAR:\n" + "\n".join(reversed(lines)) if lines else ""


def _plan_block(chapter: ChapterCard, sb: Storyboard, plot: PlotData, char_names: dict[str, str]) -> list[tuple[str, str, str]]:
    """(source, title, text) for where this chapter sits in the plan."""
    blocks: list[tuple[str, str, str]] = []
    position: list[str] = []
    volume = next((v for v in sb.volumes if v.id == chapter.volume_id), None)
    arc = next((a for a in sb.arcs if a.id == chapter.arc_id), None)
    if volume and volume.summary:
        position.append(f"VOLUME [{volume.title}]: {volume.summary}")
    if arc and arc.summary:
        position.append(f"CURRENT ARC [{arc.title}]: {arc.summary}")
    if chapter.pov_character_id in char_names:
        position.append(f"POV CHARACTER: {char_names[chapter.pov_character_id]} (stay inside this head)")
    later = sorted((c for c in sb.chapters if c.number > chapter.number), key=lambda c: c.number)
    if later and later[0].brief:
        position.append(f"NEXT CHAPTER, DO NOT WRITE OR RESOLVE IT YET: {later[0].brief}")
    if position:
        blocks.append(("plot:position", "Arc position & POV", "\n".join(position)))

    due = [f"- {p.title} (planted Ch {p.planted_chapter}, {p.status}): {p.promise_text}"
           for p in plot.promises if p.status != "paid" and p.planted_chapter <= chapter.number]
    mice = [f"- [{m.type}] {m.title}: {m.description}"
            for m in plot.mice_threads if m.status != "closed" and m.opened_chapter <= chapter.number]
    debts: list[str] = []
    if due:
        debts.append("UNPAID PROMISES TO THE READER (advance only what the brief calls for):\n" + "\n".join(due[-6:]))
    if mice:
        debts.append("OPEN STORY THREADS, innermost last (close in reverse order):\n" + "\n".join(mice[-6:]))
    if debts:
        blocks.append(("plot:debts", "Promises & open threads", "\n".join(debts)))
    return blocks


def compile_context(
    store: NovelFileStore,
    chapter: ChapterCard,
    token_budget: int = 6000,
    pinned_ids: set[str] | None = None,
    excluded_ids: set[str] | None = None,
    previous_chapter_tail_chars: int = 1600,
) -> ContextPacket:
    """
    Zero-token Triggered Lorebook Context Compiler.
    Places stable cacheable prefix (style sheet, voice anchors, hard world rules) FIRST
    for 50-90% prompt-cache savings, then packs Must-Have / Relevant / Optional items within budget.
    """
    pinned_ids = pinned_ids or set()
    excluded_ids = excluded_ids or set()

    meta = store.load_metadata()
    style = store.load_style_sheet()
    world = store.load_world()
    chars = store.load_characters()
    char_names = {c.id: c.name for c in chars}
    npc_groups = store.load_npc_groups()
    deltas = store.load_progress_deltas()
    systems = store.load_power_systems()
    plot = store.load_plot()
    sb = store.load_storyboard()

    items: list[ContextItem] = []

    # ------------------------------------------------------------------
    # 1. STABLE CACHEABLE PREFIX (immutable/rarely changing canon)
    # ------------------------------------------------------------------
    style_lines = [
        f"NOVEL: {meta.title} ({meta.genre}, shape={meta.narrative_shape.value})",
        f"PREMISE: {meta.premise}" if meta.premise else "",
        f"TONE: {meta.tone}" if meta.tone else "",
        f"DICTIONARY: {style.dictionary}",
    ]
    if style.voice_anchors:
        style_lines.append("VOICE ANCHORS:\n- " + "\n- ".join(style.voice_anchors))
    if style.capitalization_rules:
        style_lines.append("CAPITALIZATION:\n- " + "\n- ".join(style.capitalization_rules))
    if style.punctuation_rules:
        style_lines.append("PUNCTUATION:\n- " + "\n- ".join(style.punctuation_rules))
    if style.banned_cliches:
        style_lines.append("AVOID CLICHES: " + ", ".join(style.banned_cliches[:25]))
    if style.feedback_memory:
        style_lines.append("DIRECTOR PREFERENCES (learned):\n- " + "\n- ".join(style.feedback_memory[-15:]))

    style_block = "\n".join(line for line in style_lines if line)
    items.append(
        ContextItem(
            source="style_sheet",
            title="Living Style Sheet & Voice Anchors",
            tier="must_have",
            cacheable=True,
            reason="Always included at stable cacheable prefix",
            tokens=estimate_tokens(style_block),
            content=style_block,
        )
    )

    for rule in world.rules:
        if rule.layer == "hard_invariant" or rule.always_include:
            text = f"HARD RULE [{rule.title}]: {rule.description}"
            items.append(
                ContextItem(
                    source=f"world_rule:{rule.id}",
                    title=f"Rule: {rule.title}",
                    tier="must_have",
                    cacheable=True,
                    reason="Hard world invariant (cacheable)",
                    tokens=estimate_tokens(text),
                    content=text,
                )
            )

    # ------------------------------------------------------------------
    # 2. TRIGGER TEXT (for SillyTavern-style keyword/cascading Lorebook)
    # ------------------------------------------------------------------
    scene_text = " ".join(
        [chapter.title, chapter.brief, chapter.hook_note, chapter.cliffhanger_tag]
        + [f"{s.title} {s.summary} {s.goal} {s.conflict}" for s in chapter.scenes]
    )
    trigger_corpus = scene_text

    # ------------------------------------------------------------------
    # 3. DYNAMIC CONTEXT: Characters (present + keyword-triggered + cascading)
    # ------------------------------------------------------------------
    present_set = set(chapter.present_character_ids)
    if chapter.pov_character_id:
        present_set.add(chapter.pov_character_id)
    for scn in chapter.scenes:
        if scn.pov_character_id:
            present_set.add(scn.pov_character_id)
        present_set.update(scn.character_ids)

    included_char_ids: set[str] = set()
    for ch in chars:
        src = f"character:{ch.id}"
        if src in excluded_ids:
            continue
        is_present = ch.id in present_set
        kw_hit = _matches_keywords(trigger_corpus, [ch.name, *ch.aliases, *ch.trigger_keywords])
        if is_present or ch.always_include or kw_hit or src in pinned_ids:
            eff = compute_effective_state(ch, deltas, chapter.number, chapter.story_day)
            recent_facts = sorted(eff.known_facts, key=lambda k: k.learned_in_chapter)[-8:]
            known_lines = [f"  - [{k.truth_status}] {k.fact}" for k in recent_facts]
            injury_lines = [f"{i.description} ({i.severity})" for i in eff.active_injuries]
            rel_lines = [
                f"  - -> {char_names.get(r.target_character_id, r.target_character_id)}: {r.label}"
                + (f" ({r.notes})" if r.notes else "")
                for r in ch.relationships
            ]
            phys = eff.physical
            phys_parts = [
                f"eyes: {phys.eye_color}" if phys.eye_color else "",
                f"hair: {phys.hair}" if phys.hair else "",
                f"build: {phys.build}" if phys.build else "",
                f"scars: {', '.join(phys.scars)}" if phys.scars else "",
                f"clothing: {phys.clothing_default}" if phys.clothing_default else "",
            ]
            phys_line = ", ".join(p for p in phys_parts if p)
            arc_parts = [
                f"ghost={ch.ghost}" if ch.ghost else "",
                f"wound={ch.wound}" if ch.wound else "",
                f"lie={ch.lie}" if ch.lie else "",
                f"truth={ch.truth}" if ch.truth else "",
                f"want={ch.want}" if ch.want else "",
                f"need={ch.need}" if ch.need else "",
            ]
            arc_line = " | ".join(p for p in arc_parts if p)
            c_text = (
                f"CHARACTER: {ch.name} ({ch.role}, status={eff.status}, rank={eff.rank})\n"
                + (f"  Persona: {ch.persona}\n" if ch.persona else f"  Summary: {ch.summary}\n" if ch.summary else "")
                + (f"  Backstory: {ch.backstory}\n" if ch.backstory else "")
                + (f"  Capabilities: {ch.capabilities}\n" if ch.capabilities else "")
                + (f"  Physical: {phys_line}\n" if phys_line else "")
                + (f"  Arc: {arc_line}\n" if arc_line else "")
                + (f"  Voice: {', '.join(ch.voice_quirks)}\n" if ch.voice_quirks else "")
                + (f"  Subtext rules: {'; '.join(ch.subtext_rules)}\n" if ch.subtext_rules else "")
                + ("  Relationships:\n" + "\n".join(rel_lines) + "\n" if rel_lines else "")
                + (f"  Skills unlocked: {', '.join(eff.skills_unlocked)}\n" if eff.skills_unlocked else "")
                + (f"  Active injuries: {', '.join(injury_lines)}\n" if injury_lines else "")
                + (f"  Known facts (at Ch {chapter.number}):\n" + "\n".join(known_lines) + "\n" if known_lines else "")
            ).strip()
            reason = (
                "Present in chapter" if is_present
                else f"Triggered by '{kw_hit}'" if kw_hit
                else "Pinned" if src in pinned_ids
                else "Always include"
            )
            items.append(
                ContextItem(
                    source=src,
                    title=f"Character: {ch.name}",
                    tier="must_have" if is_present or src in pinned_ids else "relevant",
                    cacheable=False,
                    reason=reason,
                    tokens=estimate_tokens(c_text),
                    content=c_text,
                )
            )
            included_char_ids.add(ch.id)
            trigger_corpus += " " + c_text

    # ------------------------------------------------------------------
    # 3b. NPC Groups (tracked by class, e.g. academy co-students, townsfolk)
    # ------------------------------------------------------------------
    for grp in npc_groups:
        src = f"npc_group:{grp.id}"
        if src in excluded_ids:
            continue
        is_here = grp.location_id is not None and grp.location_id == chapter.location_id
        kw_hit = _matches_keywords(trigger_corpus, [grp.name, *grp.trigger_keywords])
        if is_here or kw_hit or src in pinned_ids:
            text = f"NPC GROUP [{grp.name}]: {grp.description}"
            items.append(
                ContextItem(
                    source=src,
                    title=f"NPCs: {grp.name}",
                    tier="relevant",
                    reason="Chapter location" if is_here else (f"Triggered by '{kw_hit}'" if kw_hit else "Pinned"),
                    tokens=estimate_tokens(text),
                    content=text,
                )
            )

    # ------------------------------------------------------------------
    # 4. World Locations, Factions, Soft Rules & Items (triggered)
    # ------------------------------------------------------------------
    for loc in world.locations:
        src = f"location:{loc.id}"
        if src in excluded_ids:
            continue
        is_here = loc.id == chapter.location_id or any(s.location_id == loc.id for s in chapter.scenes)
        kw_hit = _matches_keywords(trigger_corpus, [loc.name, *loc.trigger_keywords])
        if is_here or kw_hit or src in pinned_ids:
            text = (
                f"LOCATION: {loc.name} ({loc.region}, {loc.climate})\n"
                f"  {loc.description}"
                + (f"\n  Sensory: {', '.join(loc.sensory_texture)}" if loc.sensory_texture else "")
            )
            items.append(
                ContextItem(
                    source=src,
                    title=f"Location: {loc.name}",
                    tier="must_have" if is_here else "relevant",
                    reason="Chapter location" if is_here else f"Triggered by '{kw_hit}'",
                    tokens=estimate_tokens(text),
                    content=text,
                )
            )

    for fac in world.factions:
        src = f"faction:{fac.id}"
        if src in excluded_ids:
            continue
        kw_hit = _matches_keywords(trigger_corpus, [fac.name, *fac.trigger_keywords])
        if kw_hit or src in pinned_ids:
            text = f"FACTION: {fac.name} — Agenda: {fac.agenda} (Power {fac.power_level}/10)"
            items.append(
                ContextItem(
                    source=src,
                    title=f"Faction: {fac.name}",
                    tier="relevant",
                    reason=f"Triggered by '{kw_hit}'" if kw_hit else "Pinned",
                    tokens=estimate_tokens(text),
                    content=text,
                )
            )

    for rule in world.rules:
        if rule.layer == "hard_invariant" or rule.always_include:
            continue
        src = f"world_rule:{rule.id}"
        if src in excluded_ids:
            continue
        kw_hit = _matches_keywords(trigger_corpus, [rule.title, *rule.keywords])
        if kw_hit or src in pinned_ids:
            text = f"WORLD RULE ({rule.layer}) [{rule.title}]: {rule.description}"
            items.append(
                ContextItem(
                    source=src,
                    title=f"Rule: {rule.title}",
                    tier="relevant",
                    reason=f"Triggered by '{kw_hit}'" if kw_hit else "Pinned",
                    tokens=estimate_tokens(text),
                    content=text,
                )
            )

    # Power systems (if any triggered or story uses one)
    for sys_obj in systems:
        src = f"system:{sys_obj.id}"
        if src in excluded_ids:
            continue
        skill_text = ", ".join(s.name for s in sys_obj.skills[:12])
        text = (
            f"POWER SYSTEM: {sys_obj.name}\n"
            f"  Ranks: {' -> '.join(sys_obj.ranks)}\n"
            + (f"  Hard limits: {'; '.join(sys_obj.hard_limits)}\n" if sys_obj.hard_limits else "")
            + (f"  Skills: {skill_text}" if skill_text else "")
        )
        items.append(
            ContextItem(
                source=src,
                title=f"System: {sys_obj.name}",
                tier="relevant",
                reason="Active power system",
                tokens=estimate_tokens(text),
                content=text,
            )
        )

    # Dormant / Open Plot threads
    open_threads = [t for t in plot.open_threads if not t.resolved]
    if open_threads:
        top = sorted(open_threads, key=lambda t: (chapter.number - t.last_touched_chapter, t.urgency), reverse=True)[:5]
        text = "ACTIVE PLOT THREADS:\n" + "\n".join(
            f"- [{t.urgency}/10, last Ch {t.last_touched_chapter}] {t.title}: {t.description}" for t in top
        )
        items.append(
            ContextItem(
                source="plot:threads",
                title="Active Plot Threads",
                tier="optional",
                reason="Top urgent / dormant threads",
                tokens=estimate_tokens(text),
                content=text,
            )
        )

    so_far = _story_so_far([c for c in sb.chapters if c.number < chapter.number])
    if so_far:
        items.append(
            ContextItem(
                source="plot:story_so_far",
                title="Story So Far",
                tier="must_have",
                reason="Long-range memory of earlier chapters",
                tokens=estimate_tokens(so_far),
                content=so_far,
            )
        )

    for src, title, text in _plan_block(chapter, sb, plot, char_names):
        if src in excluded_ids:
            continue
        items.append(
            ContextItem(
                source=src,
                title=title,
                tier="must_have" if src == "plot:position" else "relevant",
                reason="Story plan",
                tokens=estimate_tokens(text),
                content=text,
            )
        )

    # Previous chapter tail for seamless continuity
    prev_chapters = [c for c in sb.chapters if c.number < chapter.number]
    if prev_chapters:
        prev = max(prev_chapters, key=lambda c: c.number)
        prev_prose = store.load_chapter_prose(prev.id).strip()
        if prev_prose:
            tail = prev_prose[-previous_chapter_tail_chars:]
            text = f"PREVIOUS CHAPTER ENDING (Ch {prev.number}: {prev.title}):\n{tail}"
            items.append(
                ContextItem(
                    source=f"prev_chapter:{prev.id}",
                    title=f"Ending of Ch {prev.number}: {prev.title}",
                    tier="must_have",
                    reason="Immediate continuity anchor",
                    tokens=estimate_tokens(text),
                    content=text,
                )
            )

    # ------------------------------------------------------------------
    # 5. Pack within token budget by priority tier
    # ------------------------------------------------------------------
    tier_order = {"must_have": 0, "relevant": 1, "optional": 2}
    used = 0
    for item in sorted(items, key=lambda i: (not i.cacheable, tier_order[i.tier])):
        if item.tier == "must_have" or used + item.tokens <= token_budget:
            item.included = True
            used += item.tokens
        else:
            item.included = False

    cacheable_parts = [i.content for i in items if i.included and i.cacheable]
    dynamic_parts = [i.content for i in items if i.included and not i.cacheable]

    cacheable_prefix = "\n\n".join(cacheable_parts)
    dynamic_context = "\n\n".join(dynamic_parts)
    prefix_hash = hashlib.sha256(cacheable_prefix.encode("utf-8")).hexdigest()[:16]

    return ContextPacket(
        chapter_id=chapter.id,
        chapter_number=chapter.number,
        token_budget=token_budget,
        total_tokens=estimate_tokens(cacheable_prefix) + estimate_tokens(dynamic_context),
        cacheable_tokens=estimate_tokens(cacheable_prefix),
        cacheable_prefix_hash=prefix_hash,
        cacheable_prefix=cacheable_prefix,
        dynamic_context=dynamic_context,
        items=items,
    )
