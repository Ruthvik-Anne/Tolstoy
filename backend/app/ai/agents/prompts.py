from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from app.ai.prose import rewrite_problem, tokens_for_words
from app.ai.router import generate_with_role
from app.config import load_settings
from app.engines.ai_tell_linter import detect_ai_tells, repeated_phrases
from app.engines.context_compiler import compile_context, estimate_tokens
from app.engines.regression_tests import run_regression_tests
from app.models.schemas import (
    ChapterCard,
    NarrativeShape,
    SceneCard,
    default_role_routing,
)
from app.storage.fs_store import NovelFileStore


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if m:
        cleaned = m.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


async def generate_setup_questions(pitch: str) -> dict[str, Any]:
    sys_prompt = (
        "You are Tolstoy's Story Architect. Given a plain-language novel pitch, do two things:\n"
        "1. Suggest 3-4 evocative, marketable novel titles tailored to the pitch.\n"
        "2. Ask 3-5 sharp clarifying questions to nail down tone, narrative shape (weak-to-strong, OP, flat, villain, "
        "slice-of-life, ensemble, time loop, mystery), stakes, and whether a power system is needed.\n"
        "Return strict JSON with keys: suggested_titles (list of 3-4 strings), detected_shape (str), "
        "has_power_system (bool), questions (list of strings)."
    )
    res = await generate_with_role("planner", sys_prompt, f"Pitch:\n{pitch}")
    try:
        parsed = _extract_json(res["text"])
    except Exception:
        parsed = {
            "suggested_titles": [],
            "detected_shape": "custom",
            "has_power_system": False,
            "questions": [
                "What tone and psychic distance do you want (gritty close-3rd, dry omniscient, cozy slice-of-life, etc.)?",
                "How should the protagonist's arc move (weak-to-strong, OP from chapter 1, flat/steadfast, corruption, anti-hero)?",
                "Does this world have an explicit power/magic system with rules and ranks?",
                "What is the immediate hook and cliffhanger energy for Chapter 1?",
            ],
        }
    return {"raw": res["text"], "cost_usd": res["cost_usd"], **parsed}


async def generate_story_bible(pitch: str, answers: str, title: str) -> dict[str, Any]:
    sys_prompt = (
        "You are Tolstoy's Story Architect. From the writer's world plot and story direction, return a strict JSON starter bible with keys: "
        "genre (str), tone (str), narrative_shape (one of: weak_to_strong, op_protagonist, flat_steadfast, corruption_negative, "
        "villain_antihero, ensemble, slice_of_life, time_loop, mystery_thriller, custom), has_power_system (bool), "
        "characters (list of {name, role, persona, backstory, capabilities, voice_quirks:[]}), "
        "locations (list of {name, region, climate, description, sensory_texture:[]}), "
        "rules (list of {title, layer:'hard_invariant'|'soft_norm'|'secret', description}), "
        "chapters (list of {number, title, brief, tension:1-10, cliffhanger_tag}), "
        "style_anchors (list of str).\n"
        "For each character: persona = temperament, voice & how they act; backstory = history that shaped them; "
        "capabilities = skills, powers, strengths & limits."
    )
    user_prompt = f"Title: {title}\nPitch: {pitch}\nDirector Answers:\n{answers}"
    res = await generate_with_role("planner", sys_prompt, user_prompt)
    data = _extract_json(res["text"])
    valid_shapes = {s.value for s in NarrativeShape}
    if data.get("narrative_shape") not in valid_shapes:
        data["narrative_shape"] = "custom"
    return {"bible": data, "cost_usd": res["cost_usd"]}


SUMMARY_BACKFILL_LIMIT = 5
# Above this, one reply reliably comes back short or cut off on small models.
SEGMENT_THRESHOLD_WORDS = 1200
# Cloud models write a normal chapter well in one pass, and each extra pass re-sends the context.
CLOUD_SEGMENT_THRESHOLD_WORDS = 3000

WRITER_RULES = (
    "You are Tolstoy's Primary Web Novel Writer. The human is the Director / Editor-in-Chief.\n"
    "Write serialized fiction that a reader cannot tell was assembled from an outline:\n"
    "- Dramatize in scene: action, speech and concrete sensory detail from the POV character's senses only.\n"
    "- Each scene has a want, an obstacle, and an ending that changes the situation. Do not tidy it up.\n"
    "- Let dialogue carry subtext; people dodge, interrupt and want different things. Do not name emotions.\n"
    "- Never invent a resolution, power, memory or fact the canon below does not allow.\n"
    "- Do not recap earlier chapters, and do not end on a moral or a summary of feelings.\n"
    "STRICTLY AVOID AI clichés ('It wasn't X, it was Y', delve, tapestry, testament, beacon, shadows danced, heart skipped a beat).\n"
    "Respect every canon rule, character knowledge boundary, and living style sheet anchor below."
)


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


async def ensure_summaries(store: NovelFileStore, chapter: ChapterCard) -> float:
    """Summarizes earlier chapters whose prose changed, so later drafts remember them.

    Call before loading a storyboard you intend to save. Returns the cost. A failure
    only means that chapter falls back to its brief.
    """
    meta = store.load_metadata()
    stale: list[tuple[ChapterCard, str]] = []
    for prior in sorted(store.load_storyboard().chapters, key=lambda c: c.number, reverse=True):
        if prior.number >= chapter.number:
            continue
        prose = store.load_chapter_prose(prior.id).strip()
        if len(prose.split()) >= 120 and prior.summary_hash != _digest(prose):
            stale.append((prior, prose))
        if len(stale) >= SUMMARY_BACKFILL_LIMIT:
            break

    cost = 0.0
    done: dict[str, tuple[str, str]] = {}
    for prior, prose in stale:
        try:
            res = await generate_with_role(
                "state_updater",
                "Summarize this novel chapter for the author's continuity notes in at most 90 words: "
                "who did what, what changed, what was revealed and to whom, and how it ends. Plain sentences only.",
                f"Chapter {prior.number}: {prior.title}\n\n{prose[:60000]}",
                novel_id=meta.id,
                chapter_id=prior.id,
            )
        except Exception:  # noqa: BLE001
            break
        cost += float(res.get("cost_usd", 0.0))
        done[prior.id] = (" ".join(res["text"].split()[:130]), _digest(prose))

    if done:
        sb = store.load_storyboard()
        for c in sb.chapters:
            if c.id in done:
                c.summary, c.summary_hash = done[c.id]
        store.save_storyboard(sb)
    return cost


async def plan_beats(store: NovelFileStore, chapter: ChapterCard, target_words: int) -> tuple[list[SceneCard], float]:
    """Expands a one-line brief into scene cards. Returns ([], cost) if the reply is unusable."""
    meta = store.load_metadata()
    packet = compile_context(store, chapter, token_budget=3000)
    count = max(2, min(4, round(target_words / 700)))
    res = await generate_with_role(
        "planner",
        f"Break the chapter into exactly {count} scenes that escalate, each caused by the one before. "
        "Stay inside the brief and canon; do not resolve anything reserved for later chapters. "
        'Return strict JSON: {"beats": [{"title": "...", "goal": "...", "conflict": "...", "outcome": "..."}]}.\n\n'
        + packet.cacheable_prefix,
        f"{packet.dynamic_context}\n\nCHAPTER {chapter.number}: {chapter.title}\nBrief: {chapter.brief}",
        novel_id=meta.id,
        chapter_id=chapter.id,
    )
    cost = float(res.get("cost_usd", 0.0))
    try:
        raw = _extract_json(res["text"])["beats"][:count]
        beats = [
            SceneCard(
                title=str(b.get("title") or f"Scene {i + 1}"),
                goal=str(b.get("goal", "")),
                conflict=str(b.get("conflict", "")),
                disaster_or_outcome=str(b.get("outcome", "")),
                pov_character_id=chapter.pov_character_id,
                order=i,
            )
            for i, b in enumerate(raw)
        ]
    except Exception:  # noqa: BLE001
        return [], cost
    return beats, cost


def _scene_brief(scene: SceneCard) -> str:
    parts = [
        f"{scene.title} ({scene.mode.value}, psychic distance {scene.psychic_distance}/5, tension {scene.tension}/10)",
        f"What happens: {scene.summary}" if scene.summary else "",
        f"POV wants: {scene.goal}" if scene.goal else "",
        f"In the way: {scene.conflict}" if scene.conflict else "",
        f"Ends with: {scene.disaster_or_outcome}" if scene.disaster_or_outcome else "",
        f"Reaction anchor: {scene.reaction_anchor}" if scene.reaction_anchor else "",
        f"Subtext: {scene.subtext_note}" if scene.subtext_note else "",
    ]
    return "\n".join(p for p in parts if p)


def _overused_wording(store: NovelFileStore, chapter: ChapterCard) -> list[str]:
    sb = store.load_storyboard()
    recent = sorted((c for c in sb.chapters if c.number < chapter.number), key=lambda c: c.number)[-3:]
    names = frozenset(
        w for c in store.load_characters() for n in [c.name, *c.aliases] for w in n.lower().split()
    )
    return repeated_phrases([store.load_chapter_prose(c.id) for c in recent], ignore=names)[:8]


async def draft_chapter(
    store: NovelFileStore,
    chapter: ChapterCard,
    extra_direction: str = "",
    token_budget: int = 6000,
    target_words: int | None = None,
    scenes: list[SceneCard] | None = None,
) -> dict[str, Any]:
    meta = store.load_metadata()
    packet = compile_context(store, chapter, token_budget=token_budget)
    target = max(300, min(target_words or meta.target_chapter_words, 8000))
    plan = sorted(scenes if scenes is not None else chapter.scenes, key=lambda s: s.order)
    sys_prompt = f"{WRITER_RULES}\n\n{packet.cacheable_prefix}"

    header = (
        f"{packet.dynamic_context}\n\n"
        f"CHAPTER {chapter.number}: {chapter.title}\n"
        f"Mode: {chapter.mode.value} | Target tension: {chapter.tension}/10\n"
        f"Brief:\n{chapter.brief}\n"
        + (f"Director extra note:\n{extra_direction}\n" if extra_direction else "")
    )
    overused = _overused_wording(store, chapter)
    if overused:
        header += "Wording already overused in recent chapters; find new phrasing: " + "; ".join(overused) + "\n"
    ending = "End on a sharp hook." + (f" Cliffhanger: {chapter.cliffhanger_tag}." if chapter.cliffhanger_tag else "")
    if chapter.hook_note:
        ending += f" Hook note: {chapter.hook_note}"

    cfg = load_settings()
    writer = cfg.providers.get((cfg.routing.get("writer") or default_role_routing()["writer"]).provider_id)
    local = writer is None or writer.kind == "ollama"
    threshold = SEGMENT_THRESHOLD_WORDS if local else CLOUD_SEGMENT_THRESHOLD_WORDS
    segmented = len(plan) >= 2 and target >= threshold
    segments: list[str] = []
    cost = 0.0
    truncated = False
    model = provider_id = ""

    async def write(user_prompt: str, words: int) -> dict[str, Any]:
        nonlocal cost, model, provider_id
        res = await generate_with_role(
            "writer",
            sys_prompt,
            user_prompt,
            novel_id=meta.id,
            chapter_id=chapter.id,
            cached_tokens=estimate_tokens(packet.cacheable_prefix),
            max_tokens=tokens_for_words(words),
        )
        cost += float(res.get("cost_usd", 0.0))
        model, provider_id = res["model"], res["provider_id"]
        return res

    steps = len(plan) if segmented else 1
    words = target // steps
    for i in range(steps):
        task = header
        if segmented:
            written = "\n\n".join(segments)
            task += f"\nWrite ONLY scene {i + 1} of {steps}, about {words} words.\n{_scene_brief(plan[i])}\n"
            if written:
                task += f"\nTHE CHAPTER SO FAR ENDS (continue from here, never repeat it):\n{written[-3000:]}\n"
            task += ending if i == steps - 1 else "Stop when this scene ends; the next scene follows."
        else:
            if plan:
                task += "\nSCENES, in order:\n" + "\n\n".join(_scene_brief(s) for s in plan) + "\n"
            task += f"\nWrite the complete chapter, about {words} words. {ending}"
        task += "\nReply with story prose only."
        res = await write(task, words)
        text = res["text"].strip()
        cut = bool(res.get("truncated"))
        have = len(text.split())
        # One continuation for a reply cut off mid-flow or well under length.
        if cut or 150 <= have < words * 0.7:
            more = await write(
                f"{header}\nThe passage below stops too early. Continue from its exact last word with about "
                f"{max(200, words - have)} more words; do not repeat or restart it.\n\nPASSAGE:\n{text[-4000:]}",
                max(200, words - have),
            )
            text = f"{text}{' ' if cut else chr(10) * 2}{more['text'].strip()}"
            cut = bool(more.get("truncated"))
        truncated = truncated or cut
        segments.append(text)

    return {
        "prose": "\n\n".join(segments),
        "context_tokens": packet.total_tokens,
        "cacheable_tokens": packet.cacheable_tokens,
        "cost_usd": cost,
        "model": model,
        "provider_id": provider_id,
        "target_words": target,
        "segments": len(segments),
        "truncated": truncated,
    }


async def _guarded_rewrite(
    store: NovelFileStore,
    chapter: ChapterCard,
    prose: str,
    sys_prompt: str,
    user_prompt: str,
) -> dict[str, Any]:
    """Asks for a full-chapter rewrite and only hands it back if it is safe to apply."""
    meta = store.load_metadata()
    style = store.load_style_sheet()
    res = await generate_with_role(
        "patch",
        sys_prompt,
        user_prompt,
        novel_id=meta.id,
        chapter_id=chapter.id,
        max_tokens=tokens_for_words(len(prose.split())),
    )
    new = res["text"].strip()
    problem = rewrite_problem(prose, new, chapter.locked_spans, bool(res.get("truncated")))
    if not problem:
        before = run_regression_tests(store, only_chapter_id=chapter.id, prose_overrides={chapter.id: prose})
        after = run_regression_tests(store, only_chapter_id=chapter.id, prose_overrides={chapter.id: new})
        old_tells = detect_ai_tells(prose, style.banned_cliches, style.max_em_dashes_per_1000_words)["score"]
        new_tells = detect_ai_tells(new, style.banned_cliches, style.max_em_dashes_per_1000_words)["score"]
        if sum(i.severity == "error" for i in after) > sum(i.severity == "error" for i in before):
            problem = "it introduced a continuity error"
        elif new_tells > old_tells:
            problem = "it made the AI-tell score worse"
    return {
        "prose": prose if problem else new,
        "repaired": not problem,
        "reason": f"Kept the original: {problem}." if problem else "",
        "cost_usd": res["cost_usd"],
        "model": res.get("model", ""),
    }


async def auto_repair_chapter(
    store: NovelFileStore,
    chapter: ChapterCard,
    prose: str,
) -> dict[str, Any]:
    """Feeds deterministic Regression Test & AI-Tell failures back to the AI to repair."""
    style = store.load_style_sheet()
    reg_issues = run_regression_tests(store, only_chapter_id=chapter.id)
    ai_res = detect_ai_tells(prose, style.banned_cliches, style.max_em_dashes_per_1000_words)
    if not reg_issues and ai_res["score"] < 20:
        return {"prose": prose, "repaired": False, "reason": "No blocking issues found.", "cost_usd": 0.0}

    traces: list[str] = []
    for ri in reg_issues:
        traces.append(f"- [{ri.severity.upper()}/{ri.category}] {ri.message} {ri.suggestion}")
    for af in ai_res["findings"]:
        traces.append(f"- [AI-TELL/{af['rule']}] {af['message']}")

    sys_prompt = (
        "You are Tolstoy's Auto-Repair Editor. Revise the chapter prose to fix EVERY listed continuity error and AI-Tell "
        "while preserving plot, voice, length and any locked phrases. Return ONLY the full repaired chapter."
    )
    user_prompt = (
        "ISSUES TO FIX:\n" + "\n".join(traces) + "\n\n"
        + (f"LOCKED SPANS (preserve verbatim): {chapter.locked_spans}\n\n" if chapter.locked_spans else "")
        + f"CURRENT PROSE:\n{prose}"
    )
    res = await _guarded_rewrite(store, chapter, prose, sys_prompt, user_prompt)
    return {**res, "issues_addressed": len(traces) if res["repaired"] else 0}


async def revise_chapter(store: NovelFileStore, chapter: ChapterCard, prose: str, critique: str) -> dict[str, Any]:
    """Applies critic notes to the whole chapter, behind the same safety checks as repair."""
    sys_prompt = (
        "You are Tolstoy's Revision Editor. Rewrite the chapter to address the critic's concrete notes. "
        "Ignore notes that contradict the brief or canon. Keep events, POV, voice and length; change no more than "
        "the notes require. Return ONLY the full chapter."
    )
    user_prompt = (
        f"Brief: {chapter.brief}\n\nCRITIC NOTES:\n{critique}\n\n"
        + (f"LOCKED SPANS (preserve verbatim): {chapter.locked_spans}\n\n" if chapter.locked_spans else "")
        + f"CURRENT PROSE:\n{prose}"
    )
    return await _guarded_rewrite(store, chapter, prose, sys_prompt, user_prompt)


async def delta_patch_pin(
    store: NovelFileStore,
    chapter: ChapterCard,
    selected_text: str,
    instruction: str,
) -> dict[str, Any]:
    meta = store.load_metadata()
    sys_prompt = (
        "You are Tolstoy's Delta Patch Agent (Pin -> Patch -> Learn). "
        "Rewrite ONLY the selected excerpt according to the Director's fix pin instruction. "
        "Also infer a short 1-sentence style/preference rule if reusable. "
        "Return strict JSON: {\"patched\": \"...\", \"learned_rule\": \"...\"}."
    )
    user_prompt = f"Selected text:\n{selected_text}\n\nDirector fix pin:\n{instruction}"
    res = await generate_with_role("patch", sys_prompt, user_prompt, novel_id=meta.id, chapter_id=chapter.id)
    try:
        parsed = _extract_json(res["text"])
        patched = str(parsed.get("patched", res["text"])).strip()
        learned = str(parsed.get("learned_rule", "")).strip()
    except Exception:
        patched = res["text"].strip()
        learned = ""
    return {"patched": patched, "learned_rule": learned, "cost_usd": res["cost_usd"]}


async def run_spark_action(
    store: NovelFileStore,
    chapter: ChapterCard,
    selected_text: str,
    action: str,
) -> dict[str, Any]:
    prompts = {
        "sensory_texture": "Deepen the grounded sensory texture (smell, sound, temperature, physical friction) without purple prose.",
        "sharpen_subtext": "Replace direct emotion-telling with layered subtext, evasions, and tiny physical leaks.",
        "escalate_tension": "Raise the stakes, compress sentence rhythm, and sharpen conflict momentum.",
        "three_twists": "Propose 3 distinct, canon-consistent alternate plot twists for this beat (numbered 1-3).",
        "punch_cliffhanger": "Rewrite this ending beat into a sharper, harder-to-stop-reading serialized cliffhanger.",
    }
    directive = prompts.get(action, action)
    if ":" in action:
        from app.plugins.manager import get_plugin_spark_actions

        matched = next((sa for sa in get_plugin_spark_actions() if sa["id"] == action), None)
        if matched:
            directive = matched["directive"]
    meta = store.load_metadata()
    res = await generate_with_role(
        "patch",
        "You are Tolstoy's Director Spark Assistant. Follow the directive concisely.",
        f"Directive: {directive}\n\nExcerpt:\n{selected_text}",
        novel_id=meta.id,
        chapter_id=chapter.id,
    )
    return {"result": res["text"].strip(), "action": action, "cost_usd": res["cost_usd"]}


async def run_rehearsal(store: NovelFileStore, chapter: ChapterCard, character_ids: list[str], prompt: str) -> dict[str, Any]:
    meta = store.load_metadata()
    chars = [c for c in store.load_characters() if c.id in character_ids]
    profiles = "\n".join(
        f"- {c.name}: wants='{c.want}', hiding/lie='{c.lie}', voice={c.voice_quirks}, "
        f"knows={[k.fact for k in c.knowledge if k.learned_in_chapter <= chapter.number][:5]}"
        for c in chars
    )
    sys_prompt = (
        "Run a brief in-character roleplay rehearsal. Keep each actor strictly limited to what they KNOW at this chapter. "
        "Maximize real friction, evasions, and subtext."
    )
    res = await generate_with_role(
        "critic",
        sys_prompt,
        f"Actors (Ch {chapter.number}):\n{profiles}\n\nScenario:\n{prompt}",
        novel_id=meta.id,
        chapter_id=chapter.id,
    )
    return {"transcript": res["text"].strip(), "cost_usd": res["cost_usd"]}


async def run_subtext_primer(store: NovelFileStore, chapter: ChapterCard, scene_goal: str) -> dict[str, Any]:
    meta = store.load_metadata()
    res = await generate_with_role(
        "critic",
        "Write a crisp 3-line Method-Acting Subtext Primer card for the POV character: Wants / Hiding / Physical leak.",
        f"Chapter {chapter.number} ({chapter.title})\nBrief: {chapter.brief}\nGoal: {scene_goal}",
        novel_id=meta.id,
        chapter_id=chapter.id,
    )
    return {"card": res["text"].strip(), "cost_usd": res["cost_usd"]}


async def run_critic_pass(store: NovelFileStore, chapter: ChapterCard, prose: str, persona: str = "beta_reader") -> dict[str, Any]:
    meta = store.load_metadata()
    if persona == "referee":
        sys_prompt = "You are a strict World & Power Systems Referee. Flag rule loopholes, unearned power jumps, and suggest tactical fixes."
    else:
        sys_prompt = "You are a Hostile Beta-Reader. Ruthlessly flag boring spots, fake-out hooks, convenient wins, and AI tells. Be concrete."
    packet = compile_context(store, chapter, token_budget=3000)
    res = await generate_with_role(
        "critic",
        sys_prompt + " Judge against the brief and canon. List at most 6 problems, worst first, quoting the line.",
        f"CANON:\n{packet.cacheable_prefix}\n\n{packet.dynamic_context}\n\n"
        f"Chapter {chapter.number}: {chapter.title}\nBrief: {chapter.brief}\n\n{prose[:60000]}",
        novel_id=meta.id,
        chapter_id=chapter.id,
    )
    return {"persona": persona, "critique": res["text"].strip(), "cost_usd": res["cost_usd"]}


async def run_editorial_pass(store: NovelFileStore, chapter: ChapterCard, prose: str, pass_type: str = "line_edit") -> dict[str, Any]:
    directives = {
        "dev_edit": "Perform a Developmental Edit: evaluate structure, pacing, Scene/Sequel balance, stakes, and arc payoff. Give concrete edit notes.",
        "line_edit": "Perform a Line Edit: tighten prose rhythm, cut clichés and filter words, sharpen verbs and sensory grounding. Return edited prose.",
        "copyedit": "Perform a Copyedit against the Living Style Sheet (spellings, capitalization, punctuation, consistency). Return corrected prose.",
        "proofread": "Perform a Proofread: fix typos, grammar slips, homophones, and punctuation errors only. Return clean prose.",
    }
    meta = store.load_metadata()
    style = store.load_style_sheet()
    res = await generate_with_role(
        "writer" if pass_type in ("line_edit", "copyedit", "proofread") else "critic",
        directives.get(pass_type, directives["line_edit"]) + f"\nStyle dictionary: {style.dictionary}.",
        f"Chapter {chapter.number}: {chapter.title}\n\n{prose[:60000]}",
        novel_id=meta.id,
        chapter_id=chapter.id,
        # Edit passes hand back the whole chapter; dev edit only returns notes.
        max_tokens=None if pass_type == "dev_edit" else tokens_for_words(len(prose.split())),
    )
    return {"pass_type": pass_type, "result": res["text"].strip(), "cost_usd": res["cost_usd"]}


async def extract_state_deltas(store: NovelFileStore, chapter: ChapterCard, prose: str) -> dict[str, Any]:
    meta = store.load_metadata()
    chars = [{"id": c.id, "name": c.name} for c in store.load_characters()]
    sys_prompt = (
        "You are Tolstoy's Dynamic State Updater. Read the approved chapter prose and extract structured state changes as JSON:\n"
        '{"deltas": [{"character_id": "...", "summary": "...", "rank_change": null, "rank_numeric_delta": 0, '
        '"skills_unlocked": [], "status_change": null, "resource_deltas": {}, "fatigue_delta": 0}], '
        '"new_facts": [{"character_id": "...", "fact": "...", "keywords": [], "truth_status": "true"}], '
        '"timeline_note": "..."}'
    )
    user_prompt = f"Known characters: {json.dumps(chars)}\nChapter {chapter.number}: {chapter.title}\n\n{prose[:60000]}"
    res = await generate_with_role("state_updater", sys_prompt, user_prompt, novel_id=meta.id, chapter_id=chapter.id)
    try:
        proposed = _extract_json(res["text"])
    except Exception:
        proposed = {"deltas": [], "new_facts": [], "timeline_note": res["text"][:400]}
    return {"proposed": proposed, "cost_usd": res["cost_usd"]}
