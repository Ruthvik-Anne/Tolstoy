from __future__ import annotations

import json
import re
from typing import Any

from app.ai.router import generate_with_role
from app.engines.ai_tell_linter import detect_ai_tells
from app.engines.context_compiler import compile_context, estimate_tokens
from app.engines.regression_tests import run_regression_tests
from app.models.schemas import (
    ChapterCard,
    NarrativeShape,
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


async def draft_chapter(
    store: NovelFileStore,
    chapter: ChapterCard,
    extra_direction: str = "",
    token_budget: int = 6000,
) -> dict[str, Any]:
    meta = store.load_metadata()
    packet = compile_context(store, chapter, token_budget=token_budget)
    sys_prompt = (
        "You are Tolstoy's Primary Web Novel Writer. The human is the Director / Editor-in-Chief.\n"
        "Write vivid, serialized fiction prose with asymmetric sentence cadence, grounded sensory details, "
        "subtext over direct emotion-telling, and a sharp ending hook.\n"
        "STRICTLY AVOID AI clichés ('It wasn't X, it was Y', delve, tapestry, testament, beacon, shadows danced, heart skipped a beat).\n"
        "Respect every canon rule, character knowledge boundary, and living style sheet anchor below.\n\n"
        f"{packet.cacheable_prefix}"
    )
    user_prompt = (
        f"{packet.dynamic_context}\n\n"
        f"CHAPTER {chapter.number}: {chapter.title}\n"
        f"Mode: {chapter.mode.value} | Target tension: {chapter.tension}/10 | Cliffhanger: {chapter.cliffhanger_tag or 'none'}\n"
        f"Brief:\n{chapter.brief}\n"
        + (f"Hook note: {chapter.hook_note}\n" if chapter.hook_note else "")
        + (f"Director extra note:\n{extra_direction}\n" if extra_direction else "")
        + "\nWrite the complete chapter prose only (no meta commentary)."
    )
    res = await generate_with_role(
        "writer",
        sys_prompt,
        user_prompt,
        novel_id=meta.id,
        chapter_id=chapter.id,
        cached_tokens=estimate_tokens(packet.cacheable_prefix),
    )
    return {
        "prose": res["text"].strip(),
        "context_tokens": packet.total_tokens,
        "cacheable_tokens": packet.cacheable_tokens,
        "cost_usd": res["cost_usd"],
        "model": res["model"],
        "provider_id": res["provider_id"],
    }


async def auto_repair_chapter(
    store: NovelFileStore,
    chapter: ChapterCard,
    prose: str,
) -> dict[str, Any]:
    """Feeds deterministic Regression Test & AI-Tell failures back to the AI to repair."""
    meta = store.load_metadata()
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
        "while preserving plot, voice, and any locked phrases. Return ONLY the repaired prose."
    )
    user_prompt = (
        "ISSUES TO FIX:\n" + "\n".join(traces) + "\n\n"
        + (f"LOCKED SPANS (preserve verbatim): {chapter.locked_spans}\n\n" if chapter.locked_spans else "")
        + f"CURRENT PROSE:\n{prose}"
    )
    res = await generate_with_role("patch", sys_prompt, user_prompt, novel_id=meta.id, chapter_id=chapter.id)
    return {
        "prose": res["text"].strip(),
        "repaired": True,
        "issues_addressed": len(traces),
        "cost_usd": res["cost_usd"],
        "model": res["model"],
    }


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
    res = await generate_with_role(
        "critic",
        sys_prompt,
        f"Chapter {chapter.number}: {chapter.title}\n\n{prose[:8000]}",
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
        f"Chapter {chapter.number}: {chapter.title}\n\n{prose[:12000]}",
        novel_id=meta.id,
        chapter_id=chapter.id,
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
    user_prompt = f"Known characters: {json.dumps(chars)}\nChapter {chapter.number}: {chapter.title}\n\n{prose[:10000]}"
    res = await generate_with_role("state_updater", sys_prompt, user_prompt, novel_id=meta.id, chapter_id=chapter.id)
    try:
        proposed = _extract_json(res["text"])
    except Exception:
        proposed = {"deltas": [], "new_facts": [], "timeline_note": res["text"][:400]}
    return {"proposed": proposed, "cost_usd": res["cost_usd"]}
