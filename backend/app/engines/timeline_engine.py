from __future__ import annotations

import heapq
import itertools
from collections import defaultdict

from app.models.schemas import CalendarConfig, TimelineData, WorldData


def format_story_date(day: float, calendar: CalendarConfig) -> str:
    whole_day = int(day)
    year = (whole_day // max(1, calendar.days_per_year)) + 1
    rem = whole_day % max(1, calendar.days_per_year)
    months = calendar.months or ["Month 1"]
    days_per_month = max(1, calendar.days_per_year // len(months))
    month_idx = min(len(months) - 1, rem // days_per_month)
    dom = (rem % days_per_month) + 1
    base = f"{calendar.era_label} · Y{year} {months[month_idx]} D{dom}"
    if calendar.countdown_target_day is not None:
        left = calendar.countdown_target_day - day
        label = calendar.countdown_label or "Deadline"
        base += f" ({label}: {left:+.1f}d)"
    return base


def shortest_travel_days(world: WorldData, from_loc_id: str, to_loc_id: str) -> float | None:
    """Dijkstra shortest travel time (days) across the World location graph."""
    if from_loc_id == to_loc_id:
        return 0.0
    adj: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for edge in world.edges:
        adj[edge.from_location_id].append((edge.to_location_id, max(0.0, edge.travel_days)))
        if edge.bidirectional:
            adj[edge.to_location_id].append((edge.from_location_id, max(0.0, edge.travel_days)))

    pq: list[tuple[float, str]] = [(0.0, from_loc_id)]
    dist: dict[str, float] = {from_loc_id: 0.0}
    while pq:
        cost, node = heapq.heappop(pq)
        if node == to_loc_id:
            return cost
        if cost > dist.get(node, float("inf")):
            continue
        for nxt, w in adj.get(node, []):
            nc = cost + w
            if nc < dist.get(nxt, float("inf")):
                dist[nxt] = nc
                heapq.heappush(pq, (nc, nxt))
    return None


def validate_timeline(timeline: TimelineData, world: WorldData | None = None) -> list[str]:
    """Deterministic validation of causal DAG cycles, causal ordering, and event travel gaps."""
    issues: list[str] = []
    events_by_id = {e.id: e for e in timeline.events}

    # 1. Cycle detection (DFS 3-color)
    adj: dict[str, list[str]] = defaultdict(list)
    for edge in timeline.causal_edges:
        if edge.from_event_id not in events_by_id or edge.to_event_id not in events_by_id:
            issues.append(f"Causal edge references missing event: {edge.from_event_id} -> {edge.to_event_id}")
            continue
        adj[edge.from_event_id].append(edge.to_event_id)

    color: dict[str, int] = {}

    def dfs(node: str) -> bool:
        color[node] = 1
        for nxt in adj.get(node, []):
            c = color.get(nxt, 0)
            if c == 1:
                return True
            if c == 0 and dfs(nxt):
                return True
        color[node] = 2
        return False

    for eid, ev in events_by_id.items():
        if color.get(eid, 0) == 0 and dfs(eid):
            issues.append(f"Causal paradox: cycle detected involving event '{ev.title}'.")
            break

    # 2. Temporal ordering for causes/requires/blocks edges
    for edge in timeline.causal_edges:
        src = events_by_id.get(edge.from_event_id)
        dst = events_by_id.get(edge.to_event_id)
        if not src or not dst:
            continue
        src_t = (src.story_day, src.story_hour)
        dst_t = (dst.story_day, dst.story_hour)
        if edge.relation in ("causes", "requires") and src_t > dst_t:
            issues.append(
                f"Ordering conflict: '{src.title}' (day {src.story_day}) {edge.relation} "
                f"'{dst.title}' (day {dst.story_day}), but happens later."
            )
        if edge.relation == "deadline" and dst_t > src_t:
            issues.append(
                f"Deadline missed: '{dst.title}' (day {dst.story_day}) passes deadline '{src.title}' (day {src.story_day})."
            )

    # 3. Travel feasibility per character across chronological events
    if world and world.edges:
        char_events: dict[str, list] = defaultdict(list)
        for ev in sorted(timeline.events, key=lambda e: (e.story_day, e.story_hour)):
            if not ev.location_id:
                continue
            for cid in ev.character_ids:
                char_events[cid].append(ev)

        loc_names = {loc.id: loc.name for loc in world.locations}
        for cid, evs in char_events.items():
            for a, b in itertools.pairwise(evs):
                if a.location_id == b.location_id:
                    continue
                gap_days = (b.story_day - a.story_day) + (b.story_hour - a.story_hour) / 24.0
                needed = shortest_travel_days(world, a.location_id, b.location_id)
                if needed is not None and gap_days + 1e-6 < needed:
                    issues.append(
                        f"Impossible travel for character '{cid}': {loc_names.get(a.location_id, a.location_id)} "
                        f"-> {loc_names.get(b.location_id, b.location_id)} requires {needed:.1f}d, "
                        f"but only {gap_days:.1f}d elapsed between '{a.title}' and '{b.title}'."
                    )

    return issues
