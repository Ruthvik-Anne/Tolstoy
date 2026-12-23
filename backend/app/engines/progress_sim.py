from __future__ import annotations

from app.models.schemas import (
    Character,
    EffectiveCharacterState,
    InjuryRecord,
    KnowledgeFact,
    PhysicalTraits,
    ProgressDelta,
)


def compute_effective_state(
    character: Character,
    deltas: list[ProgressDelta],
    at_chapter: int,
    at_story_day: float | None = None,
) -> EffectiveCharacterState:
    """Event-sourced replay computing a character's exact state at Chapter N / Story Day D."""
    relevant = sorted(
        [d for d in deltas if d.character_id == character.id and d.chapter_number <= at_chapter],
        key=lambda d: (d.chapter_number, d.story_day),
    )

    state = EffectiveCharacterState(
        character_id=character.id,
        character_name=character.name,
        at_chapter=at_chapter,
        at_story_day=at_story_day if at_story_day is not None else (relevant[-1].story_day if relevant else 0.0),
        status=character.status if (character.status_changed_chapter is None or character.status_changed_chapter <= at_chapter) else "alive",
        location_id=character.current_location_id,
        rank="Base",
        rank_numeric=0,
        physical=PhysicalTraits(**character.physical.model_dump()),
        known_facts=[k for k in character.knowledge if k.learned_in_chapter <= at_chapter],
    )

    active_injuries: list[InjuryRecord] = []
    skills: list[str] = []
    resources: dict[str, float] = {}
    known_ids = {k.id for k in state.known_facts}

    for d in relevant:
        if d.rank_change:
            state.rank = d.rank_change
        state.rank_numeric += d.rank_numeric_delta

        for s in d.skills_unlocked:
            if s not in skills:
                skills.append(s)
        for s in d.skills_lost:
            if s in skills:
                skills.remove(s)

        for key, val in d.resource_deltas.items():
            resources[key] = resources.get(key, 0.0) + val

        state.fatigue = max(0.0, state.fatigue + d.fatigue_delta)
        state.arc_momentum += d.arc_momentum_delta

        if d.injury_added is not None:
            active_injuries.append(InjuryRecord(**d.injury_added.model_dump()))
        if d.injuries_healed:
            healed_set = set(d.injuries_healed)
            active_injuries = [inj for inj in active_injuries if inj.id not in healed_set and inj.description not in healed_set]

        if d.status_change is not None:
            state.status = d.status_change
        if d.location_id is not None:
            state.location_id = d.location_id

        for kf in d.knowledge_added:
            if kf.id not in known_ids:
                state.known_facts.append(KnowledgeFact(**kf.model_dump()))
                known_ids.add(kf.id)

        for tkey, tval in d.trait_updates.items():
            if hasattr(state.physical, tkey) and tkey not in ("scars", "other"):
                setattr(state.physical, tkey, tval)
            else:
                state.physical.other[tkey] = tval

    # Auto-resolve injuries whose recovery period has elapsed by at_story_day
    current_day = state.at_story_day
    remaining_injuries: list[InjuryRecord] = []
    for inj in active_injuries:
        if not inj.healed and at_story_day is not None and current_day >= inj.incurred_day + inj.recovery_days:
            continue
        remaining_injuries.append(inj)

    state.skills_unlocked = skills
    state.resources = resources
    state.active_injuries = remaining_injuries
    return state
