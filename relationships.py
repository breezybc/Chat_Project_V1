"""Relationship state (Phase 4.2): how each AI character feels about everyone.

Each directed pair (Bonnie -> Maddie is separate from Maddie -> Bonnie) has
six measures:

    trust        -100..100  can rely on them and believe them
    warmth       -100..100  liking, affection
    respect      -100..100  rates their ability or strength
    attraction   -100..100  romantic interest; only for pairs whose card sets it
    familiarity     0..100  how well they know each other; only rises
    tension         0..100  short-term heat after conflict; fades

Only the AI characters' views are tracked. The user character's feelings
belong to the user and are never recorded.

How it changes: after each response batch, one JSON call labels what
happened between people, from the fixed EVENTS list (who did what to whom,
whether others saw it, and how much it matters to the target, 0-2). The
model only labels; the arithmetic is here, so it stays predictable:

    change = EVENTS[type][measure] x MATTERS[matters] x pace

- The target's view of the actor changes. Witnesses (AI characters present
  for a public event) change their view of the actor at half strength.
- Each measure except tension moves at most WINDOW_CAP per pair per in-story
  day (a day ends at a time skip, or after WINDOW_MESSAGES messages). Tension
  can spike in one scene; it fades instead.
- Trust, warmth and attraction can't rise above familiarity + 20 (or the
  card's starting value, if higher): strangers don't become close in a day.
- Tension fades by TENSION_FADE per in-story day or per FADE_MESSAGES messages.
- Persuasion feeds in too: being won over fairly raises trust; being
  pressured into giving in costs trust and adds tension (agency.py reports it).

The state stores changes from the cards' starting values, never absolute
values, so tuning a card mid-story still takes effect. It is a plain dict
saved with every message like the scene state, so /undo, /retry and /fork
restore it exactly.
"""

import copy
import json

from text_utils import as_bool, clamp_int, render_messages

DIMENSIONS = ("trust", "warmth", "respect", "attraction", "familiarity", "tension")
# Card values for these use the -2..2 bands.
BANDED = ("trust", "warmth", "respect", "attraction")
BAND_CENTERS = {-2: -75, -1: -40, 0: 0, 1: 40, 2: 75}
RANGES = {dim: (-100, 100) for dim in BANDED} | {"familiarity": (0, 100), "tension": (0, 100)}

# Familiarity for a card relationship entry that doesn't set one: the card
# describes them, so they know each other somewhat.
DEFAULT_FAMILIARITY = 40
PACE = {"slow": 0.5, "normal": 1.0, "fast": 1.5}
MATTERS = {0: 0.0, 1: 1.0, 2: 2.0}
WITNESS_SHARE = 0.5
WINDOW_CAP = 25
WINDOW_MESSAGES = 40
TENSION_FADE = 15
FADE_MESSAGES = 20
FAMILIARITY_PER_EVENT = 2
LIKING_ABOVE_FAMILIARITY = 20
REASONS_KEPT = 2
MAX_EVENTS = 6
CONTEXT_MESSAGES = 4

# What each event does to the TARGET's view of the ACTOR, at matters = 1.
EVENTS = {
    "helped":              {"trust": 8, "warmth": 8},
    "defended":            {"trust": 10, "warmth": 10, "respect": 3},
    "praised":             {"warmth": 6, "respect": 2},
    "impressed":           {"respect": 8},
    "teased_playfully":    {"warmth": 3, "familiarity": 2},
    "kept_secret":         {"trust": 15},
    "kept_promise":        {"trust": 12},
    "shared_vulnerable":   {"warmth": 8, "trust": 6, "familiarity": 5},
    "apologized":          {"tension": -20, "trust": 3},
    "flirted":             {"attraction": 8, "familiarity": 2},
    "beat_fairly":         {"respect": 8, "tension": 6},
    "mocked":              {"warmth": -4, "tension": 8},
    "insulted":            {"warmth": -8, "tension": 12},
    "humiliated_publicly": {"warmth": -12, "trust": -6, "tension": 25},
    "rejected":            {"warmth": -6, "tension": 8},
    "excluded":            {"warmth": -6, "tension": 6},
    "broke_promise":       {"trust": -15, "warmth": -6},
    "lied_caught":         {"trust": -15, "warmth": -5},
    "betrayed_confidence": {"trust": -20, "warmth": -10, "tension": 15},
    "cheated":             {"respect": -12, "trust": -12, "tension": 20},
    "sabotaged":           {"respect": -10, "trust": -15, "tension": 20},
    "threatened":          {"trust": -8, "warmth": -6, "tension": 15},
}
EVENT_HINTS = {
    "helped": "did something useful for them",
    "defended": "stood up for them against someone else",
    "praised": "complimented them sincerely",
    "impressed": "showed real skill or nerve they noticed",
    "teased_playfully": "friendly teasing both enjoy",
    "kept_secret": "kept something private for them",
    "kept_promise": "did what they promised",
    "shared_vulnerable": "opened up about something personal",
    "apologized": "apologized sincerely",
    "flirted": "flirted with them",
    "beat_fairly": "beat them in a fair contest",
    "mocked": "made fun of them, with an edge",
    "insulted": "insulted them",
    "humiliated_publicly": "embarrassed them in front of others",
    "rejected": "turned them down or pushed them away",
    "excluded": "left them out on purpose",
    "broke_promise": "broke a promise to them",
    "lied_caught": "was caught lying to them",
    "betrayed_confidence": "told others something said in confidence",
    "cheated": "cheated against them",
    "sabotaged": "secretly worked against them",
    "threatened": "threatened them",
}
# Persuasion outcomes (agency.py): the persuaded character's view of the proposer.
PERSUASION = {
    "convinced": {"trust": 6, "respect": 3},
    "reluctant": {"respect": 2},
    "pressured": {"trust": -5, "tension": 10},
    "dug_in":    {"tension": 8},
}

WORDS = {
    "trust": {2: "trusts completely", 1: "trusts", -1: "doesn't trust", -2: "deeply distrusts"},
    "warmth": {2: "adores", 1: "likes", -1: "dislikes", -2: "can't stand"},
    "respect": {2: "rates very highly", 1: "respects", -1: "looks down on", -2: "has no respect for"},
    "attraction": {2: "is strongly drawn to", 1: "is attracted to", -1: "is put off by", -2: "is repelled by"},
}


def band(value):
    """-100..100 to the -2..2 bands that prompts and agency use."""
    if value <= -60:
        return -2
    if value <= -20:
        return -1
    if value < 20:
        return 0
    if value < 60:
        return 1
    return 2


def _clamp(dim, value):
    low, high = RANGES[dim]
    return max(low, min(high, value))


def baseline(entry):
    """Starting values for one card relationship entry (None: no entry)."""
    values = {dim: 0 for dim in DIMENSIONS}
    if entry is None:
        return values
    for dim in BANDED:
        if dim in entry:
            values[dim] = BAND_CENTERS[entry[dim]]
    values["familiarity"] = entry.get("familiarity", DEFAULT_FAMILIARITY)
    values["tension"] = entry.get("tension", 0)
    return values


def empty_state():
    return {"day": 0, "messages": 0, "window_start": 0, "faded_at": 0, "pairs": {}}


def _key(viewer, other):
    return f"{viewer}>{other}"


class Relationships:
    def __init__(self, characters, user, pace="normal"):
        self.profiles = {profile["name"]: profile for profile in characters}
        self.viewers = list(self.profiles)
        self.user_name = user["name"]
        self.people = self.viewers + [self.user_name]
        self.pace = PACE.get(pace, 1.0)
        self.baselines, self.attraction_on = {}, set()
        for viewer, profile in self.profiles.items():
            cards = profile.get("relationships") or {}
            for other in self.people:
                if other == viewer:
                    continue
                entry = cards.get(other)
                self.baselines[(viewer, other)] = baseline(entry)
                if entry and "attraction" in entry:
                    self.attraction_on.add((viewer, other))
        self.state = empty_state()

    # ----- state -------------------------------------------------------------

    def reset(self):
        self.state = empty_state()

    def restore(self, state):
        self.state = copy.deepcopy(state) if state else empty_state()

    def snapshot(self):
        return copy.deepcopy(self.state)

    def _pair(self, viewer, other):
        return self.state["pairs"].setdefault(
            _key(viewer, other), {"delta": {}, "window": {}, "reasons": []}
        )

    def value(self, viewer, other, dim):
        base = self.baselines.get((viewer, other))
        if base is None:
            return 0
        pair = self.state["pairs"].get(_key(viewer, other), {})
        return _clamp(dim, base[dim] + pair.get("delta", {}).get(dim, 0))

    def band(self, viewer, other, dim):
        return band(self.value(viewer, other, dim))

    def tracks(self, viewer, other):
        return (viewer, other) in self.baselines

    # ----- arithmetic ----------------------------------------------------------

    def _change(self, viewer, other, dim, amount):
        """Apply one change with every cap. Returns what was actually applied."""
        if not amount or not self.tracks(viewer, other):
            return 0
        if dim == "attraction" and (viewer, other) not in self.attraction_on:
            return 0
        if dim == "familiarity" and amount < 0:
            return 0
        pair = self._pair(viewer, other)
        window = pair["window"].get(dim, 0)
        if dim != "tension":    # tension is short-term heat: it spikes, then fades
            amount = max(-WINDOW_CAP - window, min(WINDOW_CAP - window, amount))
        current = self.value(viewer, other, dim)
        target = _clamp(dim, current + amount)
        if dim in ("trust", "warmth", "attraction") and amount > 0:
            limit = max(
                self.baselines[(viewer, other)][dim],
                self.value(viewer, other, "familiarity") + LIKING_ABOVE_FAMILIARITY,
            )
            target = max(current, min(target, limit))
        applied = target - current
        if applied:
            pair["delta"][dim] = pair["delta"].get(dim, 0) + applied
            pair["window"][dim] = window + applied
        return applied

    def _apply(self, viewer, other, effects, factor, reason):
        changes = []
        for dim, base_amount in effects.items():
            scale = 1.0 if dim == "familiarity" else factor
            applied = self._change(viewer, other, dim, int(round(base_amount * scale)))
            if applied:
                changes.append({"viewer": viewer, "other": other, "dimension": dim, "change": applied})
        if reason and changes:
            reasons = self._pair(viewer, other)["reasons"]
            reasons.append(reason)
            del reasons[:-REASONS_KEPT]
        return changes

    def apply_event(self, event, witnesses=()):
        """Apply one validated event. Returns the changes made."""
        actor, target, kind = event["actor"], event["target"], event["type"]
        factor = MATTERS[event["matters"]] * self.pace
        reason = self._reason(event)
        effects = EVENTS[kind]
        changes = []
        if target in self.profiles:
            changes += self._apply(
                target, actor, {**effects, "familiarity": max(FAMILIARITY_PER_EVENT, effects.get("familiarity", 0))},
                factor, reason,
            )
        if actor in self.profiles:
            changes += self._apply(actor, target, {"familiarity": FAMILIARITY_PER_EVENT}, 1.0, None)
        if event["public"]:
            seen = {dim: amount for dim, amount in effects.items() if dim not in ("familiarity", "attraction")}
            for witness in witnesses:
                if witness in (actor, target) or witness not in self.profiles:
                    continue
                changes += self._apply(witness, actor, seen, factor * WITNESS_SHARE, reason)
        return changes

    def _reason(self, event):
        text = event.get("reason") or f"{event['actor']} {EVENT_HINTS[event['type']]} {event['target']}"
        return f"{text} (day {self.state['day'] + 1})"

    def apply_persuasion(self, outcomes):
        """`outcomes` from agency.py: [(name, proposer, outcome)]."""
        changes = []
        for name, proposer, outcome in outcomes:
            effects = PERSUASION.get(outcome)
            if effects and self.tracks(name, proposer):
                reason = {
                    "convinced": f"{proposer} won {name} over fairly",
                    "reluctant": f"{proposer} talked {name} round, against {name}'s first instinct",
                    "pressured": f"{name} felt worn down into agreeing with {proposer}",
                    "dug_in": f"{proposer} kept pushing {name} after a clear no",
                }[outcome]
                changes += self._apply(name, proposer, effects, self.pace, f"{reason} (day {self.state['day'] + 1})")
        return changes

    def advance(self, messages=0, days=0):
        """Move the clock: tension fades and the per-day caps reset."""
        state = self.state
        state["messages"] += messages
        fades = days
        while state["messages"] - state["faded_at"] >= FADE_MESSAGES:
            state["faded_at"] += FADE_MESSAGES
            fades += 1
        if days:
            state["faded_at"] = state["messages"]
        if fades:
            for viewer, other in self.baselines:
                if self.value(viewer, other, "tension") > 0:
                    pair = self._pair(viewer, other)
                    current = self.value(viewer, other, "tension")
                    pair["delta"]["tension"] = pair["delta"].get("tension", 0) - min(current, TENSION_FADE * fades)
        if days or state["messages"] - state["window_start"] >= WINDOW_MESSAGES:
            state["window_start"] = state["messages"]
            for pair in state["pairs"].values():
                pair["window"] = {}
        state["day"] += days

    # ----- the events call -----------------------------------------------------

    def detect_events(self, new_messages, earlier, present, ask):
        """Ask the model what happened between people in `new_messages`.
        Returns validated events."""
        system_prompt = self._events_system_prompt(present)
        prompt = (
            "EARLIER (context only; don't report events from here):\n"
            f"{render_messages(earlier) or '(nothing)'}\n\n"
            f"NEW MESSAGES (report events from these only):\n{render_messages(new_messages)}"
        )
        try:
            data = json.loads(ask(system_prompt, prompt))
        except (json.JSONDecodeError, TypeError):
            return []
        events = data.get("events") if isinstance(data, dict) else None
        return self._validate(events if isinstance(events, list) else [])

    def _validate(self, raw_events):
        names = {name.casefold(): name for name in self.people}
        events = []
        for item in raw_events:
            if not isinstance(item, dict):
                continue
            actor = names.get(str(item.get("actor", "")).strip().casefold())
            target = names.get(str(item.get("target", "")).strip().casefold())
            kind = str(item.get("type", "")).strip().lower().replace(" ", "_")
            if not actor or not target or actor == target or kind not in EVENTS:
                continue
            events.append({
                "actor": actor,
                "target": target,
                "type": kind,
                "public": as_bool(item.get("public"), True),
                "matters": clamp_int(item.get("matters"), 0, 2, 1),
                "reason": " ".join(str(item.get("reason") or "").split())[:120].rstrip(" .;"),
            })
        return events[:MAX_EVENTS]

    def process_batch(self, new_messages, earlier, present, ask):
        """Label and apply one batch's events, then move the clock.
        Returns {"events": [...], "changes": [...]}."""
        events = self.detect_events(new_messages, earlier[-CONTEXT_MESSAGES:], present, ask)
        changes = []
        witnesses = [name for name in present if name in self.profiles]
        for event in events:
            changes += self.apply_event(event, witnesses)
        self.advance(messages=len(new_messages))
        return {"events": events, "changes": changes}

    def _events_system_prompt(self, present):
        catalog = "\n".join(f"- {kind}: {hint}" for kind, hint in EVENT_HINTS.items())
        cast = []
        for name, profile in self.profiles.items():
            cares = "; ".join(profile.get("values", [])[:2]) or "not stated"
            fears = "; ".join(profile.get("fears", [])[:2]) or "not stated"
            cast.append(f"- {name}: cares about {cares}. Fears {fears}.")
        here = ", ".join(present) if present else "unknown"
        return f"""You label what happened between people in a story, for a relationship tracker. You do not write story.

PEOPLE: {", ".join(self.people)} ({self.user_name} is played by the user)
AI CHARACTERS (what each cares about and fears):
{chr(10).join(cast)}
PRESENT IN THE SCENE: {here}

EVENT TYPES (actor does this to target):
{catalog}

RULES:
- Report only things that clearly happen in the NEW MESSAGES, between two people from PEOPLE. Ignore people not listed.
- Ordinary chat, small talk and plain disagreement are not events. Most batches have 0 to 2 events.
- One event per action. If two people trade insults, that is two events, one each way.
- Judge an action by what the actor actually said or did, not by how others took it. Praising one person can be a jab at another: report each separately.
- Something a character only thinks, or says about someone who isn't there, is not an event (unless it's a betrayal of a confidence).
- "public": true if others in the scene could see or hear it.
- "matters": how much it matters to the target, judged by what the target cares about and fears: 0 shrugs it off, 1 normal, 2 cuts deep or means a lot.
- "reason": what happened, in at most 12 words, with names, past tense.

Return JSON only:
{{"events": [{{"actor": "Name", "target": "Name", "type": "mocked", "public": true, "matters": 1, "reason": "Maddie mocked Bonnie's sprint numbers in front of the team"}}]}}
If nothing relationship-relevant happened: {{"events": []}}"""

    # ----- words for prompts and commands ----------------------------------------

    def describe_view(self, viewer, other):
        parts = []
        for dim in BANDED:
            if dim == "attraction" and (viewer, other) not in self.attraction_on:
                continue
            words = WORDS[dim].get(self.band(viewer, other, dim))
            if words:
                parts.append(words)
        familiarity = self.value(viewer, other, "familiarity")
        if familiarity < 15:
            parts.append("barely knows")
        elif familiarity >= 80:
            parts.append("knows inside out")
        text = ", ".join(parts) if parts else "neutral about"
        tension = self.value(viewer, other, "tension")
        if tension >= 60:
            text += "; furious right now"
        elif tension >= 30:
            text += "; tense right now"
        elif tension >= 15:
            text += "; a little on edge"
        shifts = self._shifts(viewer, other)
        if shifts:
            text += f" ({shifts} than at the start)"
        return text

    def _shifts(self, viewer, other):
        words = {"trust": ("more trusting", "less trusting"),
                 "warmth": ("warmer", "cooler"),
                 "respect": ("more respectful", "less respectful")}
        found = []
        for dim, (up, down) in words.items():
            start = band(self.baselines[(viewer, other)][dim])
            now = self.band(viewer, other, dim)
            if now != start:
                found.append(up if now > start else down)
        return ", ".join(found)

    def reasons(self, viewer, other):
        return list(self.state["pairs"].get(_key(viewer, other), {}).get("reasons", []))

    def feelings_block(self, viewer, others):
        """Prompt block: the viewer's current feelings toward `others`."""
        lines = []
        for other in others:
            if not self.tracks(viewer, other):
                continue
            line = f"- {other}: {self.describe_view(viewer, other)}."
            recent = self.reasons(viewer, other)
            if recent:
                line += " Recently: " + "; ".join(recent) + "."
            lines.append(line)
        if not lines:
            return ""
        return (
            f"{viewer.upper()}'S FEELINGS RIGHT NOW (let them shape tone and choices; "
            "show them through behaviour, never name them):\n" + "\n".join(lines)
        )

    def router_note(self, eligible, present):
        """Tension the router should know about: who is likely to speak up."""
        lines = []
        for viewer in eligible:
            for other in present:
                if other != viewer and self.tracks(viewer, other):
                    tension = self.value(viewer, other, "tension")
                    if tension >= 30:
                        heat = "furious with" if tension >= 60 else "tense with"
                        lines.append(f"{viewer} is {heat} {other}")
        if not lines:
            return ""
        return ("TENSION RIGHT NOW (a character with tension toward someone present is "
                "likely to speak up or push back): " + "; ".join(lines) + ".")

    def describe(self, name=None):
        """Readable matrix for /relationships."""
        viewers = [name] if name else self.viewers
        out = []
        for viewer in viewers:
            out.append(f"{viewer}:")
            for other in self.people:
                if other == viewer or not self.tracks(viewer, other):
                    continue
                numbers = ", ".join(
                    f"{dim} {self.value(viewer, other, dim):+d}" if dim in BANDED
                    else f"{dim} {self.value(viewer, other, dim)}"
                    for dim in DIMENSIONS
                    if dim != "attraction" or (viewer, other) in self.attraction_on
                )
                out.append(f"  -> {other}: {self.describe_view(viewer, other)}")
                out.append(f"     {numbers}")
                for reason in self.reasons(viewer, other):
                    out.append(f"     - {reason}")
        return "\n".join(out)
