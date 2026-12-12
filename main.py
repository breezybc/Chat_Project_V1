"""Terminal front end for the story engine.

The engine (`Conversation`) never prints; this module renders its events and
turns typed commands into engine calls. A web UI can replace this file.
"""

import json
import logging
import os
import re
import shutil
import sys
from pathlib import Path

# The engine's modules are in engine/ (Dec 11 tidy-up).
sys.path.insert(0, str(Path(__file__).resolve().parent / "engine"))

from agency import LEVEL_NAMES
from card_edits import (
    CARD_BOOKKEEPING,
    apply_changes,
    changes_between as card_changes_between,
    field_differences,
    CARD_SIZE_GUIDE,
    EVOLVE_MIN_MESSAGES,
    CardEditError,
    bake_card,
    card_size,
    effective_card,
    inbox_notes,
    is_pinned,
    propose_evolution,
    read_card,
    record_changes,
    sort_notes,
    write_card,
)
from character_arcs import describe_changes
from character_state import LEVEL_WORDS
from conversation import Conversation
import llm_client
import perception
import terminal_ui as ui
import time_skip
from length_profiles import LENGTH_MODES
from storage import DEFAULT_DB_PATH, Store
from story_pack import STORIES_DIR, load_all_packs


THINK_PREFIX = "!think"
LENGTH_ALIASES = {"/brief": "low", "/long": "high", "/auto": "auto"}
RECAP_MESSAGES = 6
INVISIBLE_CHARACTERS = dict.fromkeys(map(ord, "﻿​‌‍⁠"))

HELP = f"""
Commands:
/continue [place] - let the characters carry on; with a place, run an off-screen scene there
/skip <when>[, <place>] - jump ahead in time, as if you narrated the scene header: night,
                    evening, next morning, tomorrow night, 2 days, a week, Saturday...
                    (/skip next morning, the film room). Everyone is placed plausibly.
/retry            - regenerate the latest AI replies, keeping your message
/undo             - permanently delete your last turn and every reply to it
/info             - show the turn, story day, last scene's effort, thinking and other settings
/scene            - show where everyone is and who is with you
/decisions        - show open decisions and where each character stands
/relationships [name] - how each AI character feels about everyone, and why
/memories [name]  - what the story remembers, by layer: what happened, what people know,
                    and feelings (each person's own); with a name, what they know and feel
/think [on|off]   - toggle thinking
/length <mode>    - auto | low | medium | high  (aliases: /auto, /brief, /long)
/narrator [on|off]- toggle narration beats (side characters still answer)
/pov [on|off]     - show only what your character perceives (on), or every message;
                    /continue at another place always shows everything
/model [name]     - show the models, or switch every call to an installed Ollama model
                    (this run only); /model intimate <name|off> for explicit turns
/stories          - list stories
/story <id|title> - switch to a story (resumes its latest conversation)
/threads [all]    - list this story's saved playthroughs (all: every story's)
/new [name]       - start a new playthrough of this story (/reset does the same); before
                    turn 1, /bake <name>: <change> sets how a character starts in it
/load <id|name>   - switch to a saved playthrough
/rename <name>    - rename this playthrough
/delete <id|name> - permanently delete another playthrough (asks first)
/fork [turn]      - copy this playthrough (optionally only up to a turn) and switch to it
/save <name>      - name a save point here, to come back to later
/saves            - list this playthrough's save points
/restore <name>   - copy this playthrough as it was at a save point and switch to the copy
/reload           - re-read the story packs and sort any notes in the cards' "inbox"; card
                    edits reach new playthroughs, and this one only with /card update
/add <name>: <note> - add something to a character in this playthrough only (before
                    turn 1: how they start in it); you approve where it goes
/evolve [name]    - review the changes the engine suggests from how characters have
                    been changing (or, with none waiting, from the recent story);
                    you accept, edit or reject each one (it applies here only)
/milestones [on|off] - offer /evolve at time skips and chapter ends
/state [name]     - each character's mood, what they're set on, and how they're changing
/changes <name>   - the change ledger: what was noticed, confirmed, suggested and accepted
/meanwhile [on|off] - on /continue, when nobody with you has anything to say, let a
                    character away from you act on their reasons in a short cut-away
/card <name>      - show a character as they are in this playthrough, and what changed
/card edit <name> - edit this playthrough's copy of a character's card in a file; only
                    this playthrough changes (/undo takes the change back with the turn)
/card update <name> - take edits made to the story's card file since this playthrough
                    copied it; you pick which fields
/bake <name>: <change> - change a character in this playthrough, from the next message
                    on (earlier messages keep who they were; /undo takes it back);
                    before turn 1 it sets how they start in this playthrough
/bake <name> [playthrough] - fold a card's changes into the story's card file; with
                    "playthrough", this playthrough's changes too (new playthroughs
                    start from that version; running ones keep their copy)
/color [on|off]   - colored speaker names and dimmed narration (off when NO_COLOR is set
                    or the output isn't a terminal)
/debug            - show why the router picks each speaker, each decision check,
                    relationship events and changes, new memories, each fix to a reply,
                    and who perceived each message (every message is shown in full)
/help [topic]     - the most used commands; /help play | settings | inspect | characters |
                    story | all, or /help /<command> for one command
/quit             - exit

Prefix a message, /continue or /retry with {THINK_PREFIX} to think for that turn only.
Ctrl+C while characters are replying cancels the turn without saving it.
Up arrow recalls earlier lines; Tab completes commands and character names."""

# /help groups (Dec 11): plain /help shows "start"; the rest by name.
HELP_TOPICS = {
    "start": ["/continue", "/skip", "/retry", "/undo", "/info", "/scene", "/card", "/help", "/quit"],
    "play": ["/continue", "/skip", "/retry", "/undo", "/save", "/saves", "/restore"],
    "settings": ["/think", "/length", "/narrator", "/pov", "/meanwhile", "/milestones", "/model",
                 "/color", "/debug"],
    "inspect": ["/info", "/scene", "/decisions", "/relationships", "/memories", "/state", "/changes",
                "/debug"],
    "characters": ["/card", "/add", "/evolve", "/bake", "/reload", "/milestones"],
    "story": ["/stories", "/story", "/threads", "/new", "/load", "/rename", "/delete", "/fork",
              "/save", "/saves", "/restore"],
}
COMMAND_ALIASES = ["/reset", *LENGTH_ALIASES]
KNOWN_COMMANDS = sorted({key.split()[0] for key in ui.help_entries(HELP)} | set(COMMAND_ALIASES))
# Words Tab offers after a command, before character names.
COMMAND_WORDS = {
    "/card": ["edit", "update"],
    "/help": [*HELP_TOPICS.keys(), "all"],
    "/length": list(LENGTH_MODES),
    "/bake": ["playthrough"],
    "/threads": ["all"],
    **{command: ["on", "off"] for command in ("/think", "/narrator", "/pov", "/meanwhile",
                                                "/milestones", "/color")},
}
CURRENT_NAMES = []  # the open playthrough's character names (open_conversation fills it)
HISTORY_PATH = Path(__file__).resolve().parent / "data" / "input_history.txt"


def print_segments(speaker, segments):
    voiced = next((segment for segment in segments if segment.get("voice")), None)
    if voiced:
        role = f", {voiced['role']}" if voiced.get("role") else ""
        extra = f" (as {voiced['voice']}{role})"
        print(f"\n{ui.speaker(speaker, extra=extra)}")
    else:
        print(f"\n{ui.speaker(speaker)}")
    for segment in segments:
        if segment["type"] == "narration":
            print(ui.narration(segment["text"]))
        else:
            print(segment["text"])


def motif_line(event):
    """/debug: the motifs of the last turns (error 76), one line:
    [motifs, last 20 turns: "spinning his football" 9 (Malik 5, Bonnie 3, Maddie 1); ...]"""
    parts = []
    for item in event["motifs"]:
        by = ", ".join(f"{name} {uses}" for name, uses in item["by"].items())
        parts.append(f'"{item["phrase"]}" {item["uses"]} ({by})')
    return f"[motifs, last {event['turns']} turns: {'; '.join(parts)}]"


def print_perception(speaker, record):
    """/debug: how a message reached people (perception.py)."""
    if record:
        print(f"[perception, {speaker}: {perception.describe(record)}]")


class Renderer:
    """Prints engine events. With /pov on, a message is shown as the user
    character perceived it ("view"), or not at all; /debug shows everything."""

    def __init__(self):
        self.debug = False
        self.last_status = None  # the latest batch's turn, scene effort and thinking, for /info
        self.milestone = None  # the latest milestone, until it's offered
        self.muffled = set()   # muffled voices shown since the last message heard or seen

    def __call__(self, event):
        kind = event["type"]
        if kind == "milestone":
            self.milestone = event["reason"]
        elif kind == "message":
            if event.get("pov") and not self.debug:
                view = event.get("view")
                muffled = (view or {}).get("muffled")
                if muffled:
                    # Voices through an open door: once per voice, not once a message.
                    key = (muffled["place"], tuple(muffled["voices"]))
                    if key not in self.muffled:
                        self.muffled.add(key)
                        print_segments(view["speaker"], view["segments"])
                elif view:
                    self.muffled = set()
                    print_segments(view["speaker"], view["segments"])
            else:
                self.muffled = set()
                print_segments(event["speaker"], event["segments"])
            if self.debug:
                print_perception(event["speaker"], event.get("perception"))
        elif kind == "perception":
            if self.debug:
                print_perception(event["speaker"], event.get("record"))
        elif kind == "route":
            if self.debug:
                who = event["speaker"] + (f" as {event['voice']}" if event.get("voice") else "")
                print(
                    f"\n[router: {who} ({event['intensity']}, {event['focus']}) "
                    f"- {event['reason']}]"
                )
        elif kind == "batch_status":
            # Dec 11 (Eric): the turn, scene effort and thinking show only in
            # /info (and /debug). An off-screen scene still says where it is.
            self.last_status = event
            if self.debug:
                print(f"\n[{status_line(event)}]")
            elif event.get("location"):
                print(f"\n{ui.system('[Off-screen: ' + event['location'] + ']')}")
        elif kind == "end":
            # Dec 11 (Eric's QOL ask): printed nearly every turn, so /debug only.
            if self.debug:
                print("\n[The interaction has naturally concluded.]")
                if event.get("reason"):
                    print(f"[Router: {event['reason']}]")
        elif kind == "example":
            if self.debug:
                print(f"\n[example for {event['speaker']}: {event['name']}]")
        elif kind == "limit":
            if self.debug:
                print(f"\n[Response limit reached: {event['count']} AI responses for a {event['tier']} scene.]")
        elif kind == "notice":
            print(f"\n{ui.system('[' + event['text'] + ']')}")
        elif kind == "decision":
            if self.debug:
                print_decision_event(event)
        elif kind == "echo":
            if self.debug:
                what = "regenerating" if event["action"] == "retried" else "cut from the reply"
                copied = "; ".join(
                    f'"{line}"' + (f" ({source})" if source else " (voice line)")
                    for line, source in zip(event["lines"], event["sources"])
                )
                print(f"\n[echo: {event['speaker']} repeated {copied}; {what}]")
        elif kind == "control":
            if self.debug:
                what = "regenerating" if event["action"] == "retried" else "cut from the reply"
                lines = "; ".join(f'"{line}"' for line in event["lines"])
                print(f"\n[{event['speaker']} described your reaction: {lines}; {what}]")
        elif kind == "secret":
            if self.debug:
                what = "regenerating" if event["action"] == "retried" else "cut from the reply"
                lines = "; ".join(f'"{line}"' for line in event["lines"])
                print(f"\n[secret: {event['speaker']} gave away a private fact in front of "
                      f"{', '.join(event['unaware'])}: {lines}; {what}]")
        elif kind == "mixup":
            if self.debug:
                what = "regenerating" if event["action"] == "retried" else "cut from the reply"
                lines = "; ".join(
                    f'"{line}" ({owner}\'s{", not known to them" if k == "unknown" else ""})'
                    for line, owner, k in zip(event["lines"], event["owners"], event["kinds"]))
                print(f"\n[mix-up: {event['speaker']} mixed up whose fact is whose: {lines}; {what}]")
        elif kind == "intimacy":
            if self.debug:
                why = f" ({event['reason']})" if event.get("reason") else ""
                print(f"\n[intimate scene: {event['mode']}{why}; {', '.join(event['people'])}]")
        elif kind == "absent":
            if self.debug:
                what = "regenerating" if event["action"] == "retried" else "cut from the reply"
                parts = []
                for line, name, why in zip(event["lines"], event["names"], event["kinds"]):
                    note = "isn't in this scene" if why == "side" else "isn't here"
                    parts.append(f'"{line}" ({name} {note})')
                print(f"\n[absent: {event['speaker']} treated someone not here as present: {'; '.join(parts)}; {what}]")
        elif kind == "motifs":
            if self.debug:
                print(f"\n{motif_line(event)}")
        elif kind == "reach":
            if self.debug:
                what = "regenerating" if event["action"] == "retried" else "cut from the reply"
                parts = [f'"{line}" ({pair}: different rows)' for line, pair in zip(event["lines"], event["pairs"])]
                print(f"\n[car: {event['speaker']} had people in different rows touch: {'; '.join(parts)}; {what}]")
        elif kind == "choice":
            if self.debug:
                reasons = f"; own reasons: {'; '.join(event['reasons'])}" if event["reasons"] else ""
                print(f"\n[choice: {event['speaker']} was asked to choose (\"{event['quote']}\") "
                      f"and makes a pick of their own{reasons}]")
        elif kind == "no_pick":
            if self.debug:
                what = "regenerated with a pick" if event["action"] == "retried" else "the retry made none either; kept"
                print(f"\n[no pick: {event['speaker']} was asked to choose and made no pick: "
                      f"\"{event['reply'][:160]}\"; {what}]")
        elif kind == "overused":
            if self.debug:
                print(f"\n[overused lately, noted for {event['speaker']}: {', '.join(event['words'])}]")
        elif kind == "relationships":
            if self.debug:
                for item in event["events"]:
                    seen = "public" if item["public"] else "private"
                    print(f"\n[relationship event: {item['actor']} {item['type']} {item['target']} "
                          f"({seen}, matters {item['matters']}) - {item['reason']}]")
                    if item.get("evidence"):
                        source = item.get("said_by") or "?"
                        if item.get("narrated"):
                            source += "'s narration"
                        print(f'[  evidence ({source}): "{item["evidence"]}"]')
                    # Error 78: speaker, target, subject and confidence.
                    aimed = f"answers {item['addressed']}" if item.get("addressed") else "answers ?"
                    about = f', about "{item["about"]}"' if item.get("about") else ""
                    print(f"[  speaker {item.get('said_by') or '?'} -> target {item['target']} ({aimed}){about}; "
                          f"confidence {item.get('confidence', 'high')}]")
                    if item.get("relabelled_from"):
                        print(f"[  the model said {item['relabelled_from']}; signs: {', '.join(item.get('signs') or [])}]")
                    if item.get("ambiguous"):
                        print(f"[  ambiguous, half strength: {'; '.join(item.get('why') or [])}]")
                    if item.get("target_aware") is False:
                        print(f"[  {item['target']} didn't perceive it: only witnesses change]")
                for item in event.get("dropped", []):
                    print(f"\n[relationship event dropped: {item['actor']} {item['type']} {item['target']} "
                          f"- {item.get('why', '')}]")
                by_pair = {}
                for change in event["changes"]:
                    key = f"{change['viewer']} -> {change['other']}"
                    by_pair.setdefault(key, []).append(f"{change['dimension']} {change['change']:+d}")
                for key, parts in by_pair.items():
                    print(f"[  {key}: {', '.join(parts)}]")
        elif kind == "state":
            if self.debug:
                print_state_event(event)
        elif kind == "retired":
            for line in event["lines"]:
                print(f"\n[{event['name']} no longer holds the hard line: {line}]")
        elif kind == "proposals":
            counts = {}
            for item in event["proposals"]:
                counts[item["who"]] = counts.get(item["who"], 0) + 1
            for name, count in counts.items():
                print(f"\n[{name}: {plural(count, 'suggested change')} from how {name} has been changing "
                      f"{'waits' if count == 1 else 'wait'} for /evolve {name}.]")
        elif kind == "meanwhile":
            print(f"\n[Meanwhile, at {event['location']}...]")
            if self.debug:
                print(f"[initiative: {event['speaker']} acts on: {event['aim']}]")
        elif kind == "memory":
            if self.debug:
                for item in event["added"]:
                    print(f"\n[memory ({item['kind']}, importance {item['importance']}): {item['text']} "
                          f"- known by {', '.join(item['knowers'])}]")
                for item in event["resolved"]:
                    print(f"[promise {item['status']}: {item['text']}]")
                for item in event["shared"]:
                    print(f"[{', '.join(item['with'])} learned: {item['text']}]")
                for item in event.get("reinforced") or []:
                    print(f"[remembered again ({item['times']} times so far): {item['text']}]")
                for item in event.get("updated") or []:
                    print(f"[fact updated: {item['old']} -> {item['new']}]")
                if event["summary"]:
                    print(f"[chapter summary of {event['summary']['merged']} memories: {event['summary']['text']}]")
        elif kind == "feelings":
            if self.debug:
                for item in event.get("felt") or []:
                    again = f", {item['times']} times" if item.get("times", 1) > 1 else ""
                    print(f"\n[feeling: {item['owner']} {item['feeling']} {item['about']} "
                          f"(strength {item['strength']}{again}): {item['text']}]")
                for item in event.get("settled") or []:
                    print(f"[feeling settled: {item['owner']} {item['feeling']} {item['about']} - {item['how']}]")
        elif kind == "time_skip":
            if self.debug:
                when = f"{plural(event['days'], 'day')} later" if event["days"] else "same day"
                if event.get("part"):
                    when += f", {event['part']}"
                asked = f"; asked the model about {', '.join(event['asked'])}" if event.get("asked") else ""
                print(f"\n[time skip: {when}{asked}]")
                for name, item in event["placements"].items():
                    where = item["location"] or "not placed"
                    if item["location"] and item.get("inferred"):
                        where = f"probably {where}"
                    notes = [item["basis"]] + (["asleep"] if item.get("asleep") else
                                               [item["doing"]] if item.get("doing") else []) \
                        + ([f"up for: {item['acting_on']}"] if item.get("acting_on") else [])
                    notes = f" ({'; '.join(notes)})" if item["location"] else ""
                    print(f"[  {name}: {where}{notes}]")
                for name, why in event.get("dropped") or []:
                    print(f"[  answer refused{' for ' + name if name else ''}: {why}]")
        elif kind == "cleanup":
            if self.debug:
                parts = []
                if event["narration"]:
                    parts.append(f"moved {plural(event['narration'], 'unmarked narration sentence')} out of speech")
                if event["removed"]:
                    parts.append("dropped lines written for others: " + "; ".join(event["removed"]))
                if event.get("first_person"):
                    parts.append(f"rewrote {plural(event['first_person'], 'first-person narration beat')} in the third person")
                if event.get("second_person"):
                    parts.append(f"rewrote \"you\" in {plural(event['second_person'], 'narration beat')} "
                                 "as your character")
                if event.get("foreign"):
                    parts.append(f"removed {plural(event['foreign'], 'run')} of non-Latin characters")
                if event.get("tics"):
                    parts.append(f"cut {plural(event['tics'], 'tagged-on tic')} ({', '.join(event['words'])})")
                print(f"\n[cleanup: {event['speaker']}: {', '.join(parts)}]")


def print_state_event(event):
    """/debug: what a batch changed in the characters' state (character_state.py)."""
    for name, before, after in event.get("moods") or []:
        was = f"; was {before['mood']}" if before and before["mood"] != after["mood"] else ""
        print(f"\n[mood: {name} is {LEVEL_WORDS.get(after['level'], '')}{after['mood']}"
              + (f", because {after['cause']}" if after["cause"] else "") + f"{was}]")
    for name in event.get("ended") or []:
        print(f"[mood: {name} has settled]")
    for name, condition, before, after in event.get("conditions") or []:
        print(f"[condition: {name}'s {condition} {'worse' if after > before else 'better'}: level {before} -> {after}]")
    for name, aim in event.get("aims") or []:
        print(f"[aim: {name} is set on: {aim}]")
    for name in event.get("done") or []:
        print(f"[aim: {name}'s aim is done or dropped]")
    confirmed = {entry["id"] for entry in event.get("confirmed") or []}
    for entry in event.get("noticed") or []:
        what = "confirmed" if entry["id"] in confirmed else entry["status"]
        print(f"[change {what}: {entry['who']}: {entry['text']}]")
    for name, what, why in event.get("dropped") or []:
        print(f"[scene review dropped, {name}: {what} ({why})]")


def print_decision_event(event):
    """Debug view of the decision check. In normal play, positions show only
    through what the characters say and do."""
    if event.get("proposer"):
        print(f"\n[{event['proposer']} puts a plan to the others]")
    if event.get("passed_on"):
        print(f"\n[decision: \"{event['passed_on']}\" is someone else's call, passed on; not a proposal]")
    if event.get("routine"):
        print(f"\n[decision: \"{event['routine']}\" is routine; everyone can go along]")
    for decision in event.get("decisions", []):
        positions = "; ".join(
            f"{name}: {p['stance']} ({LEVEL_NAMES[p['level']]})"
            + (f" - {p['concern']}" if p["concern"] else "")
            for name, p in decision["positions"].items()
        )
        print(
            f"\n[decision #{decision['id']}: \"{decision['summary']}\" "
            f"({decision['significance']}) | {positions}]"
        )
    for decision_id, name in event.get("softened", []):
        print(f"\n[decision #{decision_id}: {name} has softened with time]")
    for decision_id in event.get("withdrawn", []):
        print(f"\n[decision #{decision_id}: withdrawn]")


def on_off(value):
    return "on" if value else "off"


def status_line(event):
    """One batch's status: turn, where (if off-screen), scene effort, thinking."""
    scene = event["tier"].upper()
    if event["focus"] == "action":
        scene += " ACTION"
    where = f" | Off-screen: {event['location']}" if event.get("location") else ""
    line = (f"Turn {event['turn']}{where} | Scene: {scene} ({event['source']}) | "
            f"thinking {on_off(event['thinking'])}")
    if event["tier"] == "high" and not event["thinking"]:
        line += f" | /think on or prefix {THINK_PREFIX} for deeper replies"
    return line


def print_info(conversation, renderer=None):
    """/info: the playthrough's status and settings (Dec 11: these no longer
    print on every turn)."""
    print(f"\n{conversation.story['title']} | {conversation.thread_title} (#{conversation.thread_id})")
    print(f"  Turn {conversation.current_turn} | story day {conversation.memory.day + 1}")
    try:
        where = conversation.scene_manager.active_location()
    except Exception:
        where = None
    if where:
        print(f"  You are at: {where}")
    last = getattr(renderer, "last_status", None)
    if last:
        print(f"  Last scene: {status_line(last)}")
    print(f"  Thinking {on_off(conversation.thinking)} | length {conversation.length_mode} | "
          f"narrator {on_off(conversation.narrator_enabled)} | pov {on_off(conversation.pov)}")
    print(f"  Meanwhile {on_off(conversation.meanwhile)} | milestones {on_off(conversation.milestones)} | "
          f"debug {on_off(getattr(renderer, 'debug', False))} | color {on_off(ui.colour_enabled())}")
    explicit = llm_client.INTIMATE_MODEL or "same as main"
    print(f"  Model {llm_client.MODEL} | explicit turns: {explicit}")


def print_setting(name, value):
    """Confirm one changed setting; /info shows them all."""
    shown = on_off(value) if isinstance(value, bool) else value
    print(f"\n[{name} {shown}]")


def open_conversation(store, thread_id, renderer, quiet=False):
    conversation = Conversation(store, thread_id, on_event=renderer)
    ui.USER_NAME = conversation.user_character["name"]
    # For Tab completion: this playthrough's characters, the user's last.
    CURRENT_NAMES[:] = [profile["name"] for profile in conversation.story["characters"]] + [ui.USER_NAME]
    if quiet:
        return conversation
    print(f"\n=== {conversation.story['title']} | {conversation.thread_title} (#{thread_id}) ===")
    recap = conversation.recent_messages(RECAP_MESSAGES)
    if recap and conversation.pov:
        # What the user character perceived; off-screen scenes in full.
        user = conversation.user_character["name"]
        recap = [entry if entry.get("focus_location") is not None
                 else next(iter(perception.view_for([entry], user, user_name=user)), None)
                 for entry in recap]
        recap = [entry for entry in recap if entry]
    if recap:
        print("\n--- Recap ---")
        for entry in recap:
            print_segments(entry["speaker"], entry["segments"])
        print("\n--- End of recap ---")
    elif conversation.story.get("premise"):
        print(f"\n{conversation.story['premise']}")
    print("\n[/info shows the turn, story day and settings.]")
    for warning in conversation.arc_warnings:
        print(f"\n[Playthrough change warning: {warning}]")
    return conversation


def reload_report(old, new):
    """Lines saying what /reload found for this playthrough (Dec 11: it keeps
    its own copy of the cards, so card edits reach it only by /card update):
    characters new to the story, cards that now differ from this
    playthrough's copy, and whether story.json changed."""
    lines = []
    for name in new.new_card_copies:
        lines.append(f"{name} is new in this story: this playthrough has a copy of their card now.")
    for name in old.original_cards:
        if name not in new.original_cards:
            lines.append(f"{name} is no longer in this story.")
    for name in new.original_cards:
        if name in new.new_card_copies:
            continue
        fields = [field for field, _, _ in new.card_differences(name)]
        if fields:
            lines.append(f"{name}'s card differs from this playthrough's copy ({', '.join(fields)}): "
                         f"/card update {name} takes it in.")
    if old.story["settings"] != new.story["settings"] or old.story.get("premise") != new.story.get("premise"):
        lines.append("story.json changed (it applies here from the next message).")
    return lines


def sync_packs(store, review_inbox=True):
    """Import every story pack, first sorting any notes waiting in the cards'
    inboxes (you approve each one). Returns the loaded packs."""
    packs, errors = load_all_packs()
    if review_inbox and review_inboxes(packs):
        packs, errors = load_all_packs()
    for error in errors:
        print(f"\n[Story pack problem: {error}]")
    for pack in packs:
        for warning in pack.get("warnings", []):
            print(f"\n[Story pack warning ({pack['title']}): {warning}]")
        store.sync_pack(pack)
    return packs


# ----- card edits: inbox, /add and /evolve -----------------------------------

def ask_choice(question, options, default):
    """Ask until one of `options` (single letters) is typed; Enter = default."""
    while True:
        answer = input(f"{question} [{default}]: ").strip().lower()[:1] or default
        if answer in options:
            return answer
        print(f"  Type one of: {', '.join(options)}")


def show_change(change):
    print(f"  {change['field'] or '?'} | {change['action']}")
    if change.get("old"):
        print(f"    - {change['old']}")
    if change.get("text"):
        print(f"    + {change['text']}")
    if change.get("reason"):
        print(f"    why: {change['reason']}")
    if change.get("conflict"):
        print(f"    ! {change['conflict']}")
    if change.get("problem"):
        print(f"    ! can't use this: {change['problem']}")
    for caution in change.get("cautions") or []:
        print(f"    ? check: {caution}")


def edit_texts(changes):
    for change in changes:
        if change["action"] == "remove":
            continue
        new = input(f"  New text for {change['field']} (Enter keeps it): ").strip()
        if new:
            change["text"] = new


def review_note(name, result, from_inbox):
    """Review the model's placement of one note. Returns (accepted changes,
    whether the note is handled and can leave the inbox)."""
    print(f"\n{name}: \"{result['note']}\"")
    for change in result["changes"]:
        show_change(change)
    usable = [c for c in result["changes"] if c["action"] != "none" and not c["problem"]]
    keep = ["k"] if from_inbox else []
    if not usable:
        if not from_inbox:
            print("  Nothing to add.")
            return [], True
        choice = ask_choice("  (r)emove the note from the inbox, (k)eep it for later", ["r", "k"], "k")
        return [], choice == "r"
    labels = "(a)ccept, (e)dit text, (r)eject" + (", (k)eep in inbox for later" if keep else "")
    choice = ask_choice(f"  {labels}", ["a", "e", "r"] + keep, "a")
    if choice == "k":
        return [], False
    if choice == "r":
        return [], True
    if choice == "e":
        edit_texts(usable)
    accepted = [
        {**change, "by": "user", "pinned": True, "reason": f"your note: \"{result['note']}\""}
        for change in usable
    ]
    return accepted, True


def save_card_changes(name, path, changes, consumed=()):
    if not changes and not consumed:
        return False
    ids = record_changes(path, changes, consumed)
    if ids:
        listed = ", ".join(f"#{i}" for i in ids)
        print(
            f"\n[{name}: saved change {listed} in {path.name}. It applies from the next "
            "message, in every conversation of this story. To take a change back, delete "
            "it from \"changes\" in the card and /reload.]"
        )
    size = card_size(effective_card(read_card(path))[0])
    if size > CARD_SIZE_GUIDE:
        print(f"[{name}'s card is now {size} characters; the guide is about {CARD_SIZE_GUIDE}.]")
    return True


def cast_names(pack):
    return [c["name"] for c in pack["characters"]] + [pack["user_character"]["name"]]


def review_inboxes(packs):
    """Sort and review every card's inbox. Returns True if any card changed."""
    changed = False
    for pack in packs:
        for name, path in pack.get("card_files", {}).items():
            try:
                data = read_card(path)
            except CardEditError:
                continue  # the pack loader reports broken files
            notes = inbox_notes(data)
            if not notes:
                continue
            print(f"\n[{name} has {len(notes)} note(s) in the inbox. Sorting...]")
            try:
                results = sort_notes(effective_card(data)[0], notes, cast_names(pack))
            except KeyboardInterrupt:
                print("\n[Cancelled. The notes stay in the inbox.]")
                return changed
            except Exception as error:
                print(f"\n[Couldn't sort {name}'s inbox ({error}). The notes stay there.]")
                continue
            accepted, consumed = [], []
            try:
                for result in results:
                    changes, handled = review_note(name, result, from_inbox=True)
                    accepted.extend(changes)
                    if handled:
                        consumed.append(result["note"])
            except (EOFError, KeyboardInterrupt):
                print("\n[Stopped reviewing. Nothing more is saved for this card.]")
                return save_card_changes(name, path, accepted, consumed) or changed
            changed = save_card_changes(name, path, accepted, consumed) or changed
    return changed


def find_pack(packs, conversation):
    return next((p for p in packs if p["title"] == conversation.story["title"]), None)


def find_card(pack, name):
    wanted = name.strip().casefold()
    for card_name, path in pack["card_files"].items():
        if card_name.casefold() == wanted:
            return card_name, path
    return None, None


def handle_add(packs, conversation, argument):
    """/add <name>: <note>. Changes the character in this playthrough only
    (Eric, Dec 11: each playthrough has its own copy of the cards; the
    story's card file changes by editing it, its inbox, or /bake). Before
    turn 1 it sets how they start in this playthrough. Returns False (the
    card file never changes)."""
    name, sep, note = argument.partition(":")
    if not sep or not name.strip() or not note.strip():
        print("\nUsage: /add <name>: <what to add>   e.g. /add Bonnie: terrified of deep water")
        return False
    pack = find_pack(packs, conversation)
    cast = cast_names(pack) if pack else conversation.character_names + [conversation.user_character["name"]]
    card_name = find_card_name(conversation, name)
    if not card_name:
        print(f"\nNo character called '{name.strip()}' in this story.")
        return False
    if card_name == conversation.user_character["name"]:
        # You: your copy of the card, which the story doesn't change.
        print(f"\n[Sorting your note into this playthrough's copy of {card_name}'s card...]")
        current = conversation.cards[card_name]
        result = sort_notes(current, [note.strip()], cast)[0]
        accepted, _ = review_note(card_name, result, from_inbox=False)
        if accepted:
            edited, warnings = apply_changes(current, accepted)
            for warning in warnings:
                print(f"  [{warning}]")
            conversation.edit_card_copy(card_name, edited)
            print(f"\n[Your character has changed in this playthrough's copy of the card only.]")
        return False
    if not conversation.history:
        print(f"\n[Sorting your note into how {card_name} starts in this playthrough...]")
        result = sort_notes(conversation.profile(card_name), [note.strip()], cast)[0]
        accepted, _ = review_note(card_name, result, from_inbox=False)
        if accepted:
            conversation.accept_arc_changes(card_name, accepted)
            print(starting_change_note(card_name))
        return False
    print(f"\n[Sorting your note into {card_name} as they are in this playthrough...]")
    result = sort_notes(conversation.profile(card_name), [note.strip()], cast)[0]
    accepted, _ = review_note(card_name, result, from_inbox=False)
    if accepted:
        conversation.accept_arc_changes(card_name, accepted)
        print(
            f"\n[{card_name} has changed in this playthrough only, from the next message on. "
            f"/card {card_name} lists it; /undo of your last turn takes it back with the turn. "
            f"/bake {card_name} playthrough would write it into the story's card, which new "
            f"playthroughs start from.]"
        )
    return False


def find_card_name(conversation, name):
    """A character with a card in this playthrough (you included), matched
    case-insensitively."""
    wanted = name.strip().casefold()
    return next((n for n in conversation.cards if n.casefold() == wanted
                 and (n in conversation.character_names or n == conversation.user_character["name"])), None)


def _short(value, limit=160):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def card_edit_path(conversation, name):
    folder = DEFAULT_DB_PATH.parent / "card_edits" / f"playthrough_{conversation.thread_id}"
    return folder / f"{re.sub(r'[^A-Za-z0-9_-]+', '_', name).strip('_').lower() or 'card'}.json"


def edit_card_copy(conversation, argument):
    """/card edit <name>: write this playthrough's version of the character to
    a file, wait while you edit it, then show what changed and, on yes, make
    it so in this playthrough only. Text fields, lists, relationship notes
    and trust become changes made here (undone with the turn); other fields
    go in this playthrough's copy of the card. Returns True if anything
    changed."""
    name = find_card_name(conversation, argument) if argument else None
    if not name:
        names = [*conversation.character_names, conversation.user_character["name"]]
        print(f"\nUsage: /card edit <name>  ({', '.join(names)})")
        return False
    is_user = name == conversation.user_character["name"]
    current = conversation.cards[name] if is_user else conversation.profile(name)
    written = {key: value for key, value in current.items() if key not in CARD_BOOKKEEPING}
    path = card_edit_path(conversation, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(written, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n{name}, as they are in this playthrough, is in:\n  {path}")
    if hasattr(os, "startfile"):
        try:
            os.startfile(path)   # opens it in your default editor for .json (Windows)
        except OSError:
            pass
    print("Edit and save it. Only this playthrough changes; the story's card file doesn't.")
    while True:
        answer = input("Press Enter when you've saved it (or type cancel): ").strip().lower()
        if answer == "cancel":
            print("[Nothing changed.]")
            return False
        try:
            edited = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            print(f"  [The file isn't valid JSON yet: {error}. Fix it and press Enter again.]")
            continue
        if not isinstance(edited, dict):
            print("  [The file should hold one { … } object. Fix it and press Enter again.]")
            continue
        if str(edited.get("name") or name) != name:
            print(f"  [Renaming isn't possible here: keep \"name\": \"{name}\". Fix it and press Enter again.]")
            continue
        break
    edited["name"] = name
    for key in CARD_BOOKKEEPING:
        if key in current:
            edited[key] = current[key]
    if is_user:
        differences = field_differences(current, edited)
        changes, other = [], differences
    else:
        changes, other = card_changes_between(current, edited)
    if not changes and not other:
        print("[No changes.]")
        return False
    print(f"\n{name} in this playthrough:")
    for change in changes:
        show_change(change)
    for field, before, after in other:
        print(f"  {field} (in this playthrough's copy of the card)")
        print(f"    was: {_short(before)}")
        print(f"    now: {_short(after)}")
    if ask_choice("Make these changes? (y)es, (n)o", ["y", "n"], "y") != "y":
        print("[Nothing changed.]")
        return False
    conversation.edit_card_copy(name, edited)
    when = "from the next message on" if conversation.history else "from the start"
    undo = (" /undo of your last turn takes back the text changes with the turn; changes to the "
            "copy of the card itself stay." if conversation.history and changes and not is_user else "")
    print(f"\n[{name} has changed in this playthrough only, {when}.{undo}]")
    return True


def update_card_copy(conversation, argument):
    """/card update <name>: the fields where the story's card file now
    differs from this playthrough's copy; you pick which to take in. What
    changed in this playthrough stays on top. Returns True if anything
    changed."""
    name = find_card_name(conversation, argument) if argument else None
    if not name:
        names = [*conversation.character_names, conversation.user_character["name"]]
        print(f"\nUsage: /card update <name>  ({', '.join(names)})")
        return False
    differences = conversation.card_differences(name)
    if not differences:
        print(f"\n[{name}'s card file matches this playthrough's copy.]")
        return False
    print(f"\n{name}'s card file differs from this playthrough's copy in "
          f"{plural(len(differences), 'field')}:")
    chosen, take_all = [], False
    for field, here, there in differences:
        print(f"\n  {field}")
        print(f"    this playthrough's copy: {_short(here)}")
        print(f"    card file:               {_short(there)}")
        if take_all:
            chosen.append(field)
            continue
        answer = ask_choice("  Take the card file's version? (y)es, (n)o, (a)ll the rest", ["y", "n", "a"], "y")
        if answer in ("y", "a"):
            chosen.append(field)
        take_all = answer == "a"
    if not chosen:
        print("[Nothing changed.]")
        return False
    conversation.update_card_copy(name, chosen)
    print(f"\n[{name}'s copy in this playthrough now has the card file's {', '.join(chosen)}, from the "
          f"next message on. What changed in this playthrough stays on top. /undo doesn't take this back.]")
    return True


def find_character(conversation, name):
    """An AI character's name in this story, matched case-insensitively."""
    wanted = name.strip().casefold()
    return next((n for n in conversation.character_names if n.casefold() == wanted), None)


def handle_evolve(conversation, argument):
    """/evolve [name]: changes to the characters in this playthrough only.
    The engine's waiting suggestions (from the change ledger,
    character_state.py) come first; with none, confirmed ledger entries are
    turned into suggestions now; with none of those either, the recent
    story is reviewed. Returns True if anyone changed."""
    if not conversation.history:
        print("\nThere is no story yet to learn from.")
        return False
    if len(conversation.history) < EVOLVE_MIN_MESSAGES:
        print(
            f"\n[Only {plural(len(conversation.history), 'message')} of story so far. "
            "Suggestions may read too much into a single scene; reject anything that isn't earned.]"
        )
    if argument:
        name = find_character(conversation, argument)
        if not name:
            print(f"\nNo AI character called '{argument}' in this story.")
            return False
        names = [name]
    else:
        names = list(conversation.character_names)
    changed = False
    for name in names:
        try:
            changed = evolve_one(conversation, name) or changed
        except KeyboardInterrupt:
            print(f"\n[Stopped. Nothing more was saved for {name}.]")
            break
    conversation.mark_reviewed()
    return changed


def evolve_one(conversation, name):
    state = conversation.character_state
    if conversation.track_changes and not state.proposals(name) and state.waiting(name):
        print(f"\n[Suggesting changes to {name} from how {name} has been changing...]")
        conversation.propose_now(name)
    waiting = state.proposals(name)
    if waiting:
        return review_proposals(conversation, name, waiting)
    return evolve_from_story(conversation, name)


def review_proposals(conversation, name, waiting):
    """Review the engine's waiting suggestions for `name`: accept, edit,
    reject, or leave one for later. Returns True if `name` changed."""
    entries = {entry["id"]: entry for entry in conversation.character_state.ledger(name)}
    answers = []
    try:
        for item in waiting:
            change = dict(item["change"])
            print(f"\n{name} (suggested from how {name} has been changing):")
            show_change(change)
            for entry_id in item["entries"]:
                entry = entries.get(entry_id)
                if entry:
                    scenes = conversation.character_state.occasions(entry)
                    print(f"    seen in {plural(scenes, 'scene')}: {entry['text']}")
            # A suggestion with something to check defaults to reject.
            default = "r" if change.get("cautions") else "a"
            choice = ask_choice("  (a)ccept, (e)dit text, (r)eject, (l)ater", ["a", "e", "r", "l"], default)
            if choice == "l":
                continue
            if choice == "e":
                edit_texts([change])
            answers.append((item["id"], {**change, "by": "engine", "pinned": False} if choice != "r" else None))
    except (EOFError, KeyboardInterrupt):
        print("\n[Stopped reviewing. The rest still wait for /evolve.]")
    if not answers:
        return False
    conversation.settle_proposals(name, answers)
    accepted = sum(1 for _, change in answers if change)
    if accepted:
        print(
            f"\n[{name} has changed in this playthrough, from the next message on. "
            "/undo of your last turn takes it back; other playthroughs and the card "
            f"file are unchanged. /card {name} shows the result.]"
        )
    if len(answers) > accepted:
        print(f"[{plural(len(answers) - accepted, 'suggestion')} rejected. The engine won't suggest "
              "it again unless new evidence comes.]")
    return accepted > 0


def evolve_from_story(conversation, name):
    """The review of the recent story (no ledger entries to go on)."""
    card = conversation.card_profile(name)
    current = conversation.profile(name)
    cast = conversation.character_names + [conversation.user_character["name"]]
    # Your own changes are pinned: the card's, and those you made for this
    # playthrough with /add.
    protected = (card.get("pinned") or []) + [
        change["text"] for change in conversation.arc_changes(name)
        if is_pinned(change) and change.get("text")
    ]
    print(f"\n[Reviewing the story for changes to {name}...]")
    proposals = propose_evolution(
        current, protected, conversation.history, cast,
        original=card, memories=conversation.remembered(name),
        facts=conversation.story["settings"]["plot"]["fixed_facts"],
        known=conversation.memory.active() if conversation.remember else (),
    )
    usable = [p for p in proposals if not p["problem"]]
    for proposal in proposals:
        if proposal["problem"]:
            print(f"\n{name} (skipped):")
            show_change(proposal)
    if not usable:
        print(f"[No changes suggested for {name}.]")
        return False
    accepted = []
    for proposal in usable:
        print(f"\n{name}:")
        show_change(proposal)
        # A suggestion with something to check defaults to reject.
        default = "r" if proposal.get("cautions") else "a"
        choice = ask_choice("  (a)ccept, (e)dit text, (r)eject", ["a", "e", "r"], default)
        if choice == "r":
            continue
        if choice == "e":
            edit_texts([proposal])
        accepted.append({**proposal, "by": "engine", "pinned": False})
    if not accepted:
        return False
    conversation.accept_arc_changes(name, accepted)
    print(
        f"\n[{name} has changed in this playthrough, from the next message on. "
        "/undo of your last turn takes it back; other playthroughs and the card "
        f"file are unchanged. /card {name} shows the result.]"
    )
    return True


def offer_milestone(conversation, renderer):
    """After a turn that reached a milestone, offer a character review: of the
    changes the engine suggested from the change ledger (character_state.py),
    or, in a story with the ledger off, of the recent story."""
    reason, renderer.milestone = renderer.milestone, None
    if not reason or not conversation.milestones:
        return
    if conversation.track_changes:
        waiting = conversation.character_state.proposals()
        if not waiting:
            return
        names = [name for name in conversation.character_names if any(p["who"] == name for p in waiting)]
        print(f"\n[Milestone: {reason}. {plural(len(waiting), 'suggested change')} for "
              f"{', '.join(names)} {'waits' if len(waiting) == 1 else 'wait'} for your review.]")
        try:
            choice = ask_choice("Review now? (y)es, (n)ot now", ["y", "n"], "y")
        except (EOFError, KeyboardInterrupt):
            choice = "n"
        if choice == "y":
            run_engine_action(lambda: handle_evolve(conversation, ""))
        else:
            print("[They'll wait. /evolve any time; /milestones off stops these offers.]")
        return
    if conversation.messages_since_review < EVOLVE_MIN_MESSAGES:
        return
    print(f"\n[Milestone: {reason}. A good moment to see how the characters have changed.]")
    try:
        choice = ask_choice("Review now? (y)es, (n)ot now", ["y", "n"], "y")
    except (EOFError, KeyboardInterrupt):
        choice = "n"
    if choice == "y":
        run_engine_action(lambda: handle_evolve(conversation, ""))
    else:
        conversation.mark_reviewed()
        print("[Skipped. /evolve any time; /milestones off stops these offers.]")


def show_card(conversation, argument):
    """/card <name>: the character as they are in this playthrough."""
    name = find_character(conversation, argument) if argument else None
    if not name:
        print(f"\nUsage: /card <name>  ({', '.join(conversation.character_names)})")
        return
    profile = conversation.profile(name)
    pinned = profile.get("pinned") or []

    def mark(text):
        return f"{text}  [pinned]" if any(p and p in text for p in pinned) else text

    print(f"\n{name}, as they are in this playthrough:")
    for field in ("description", "appearance", "personality", "under_stress", "speech_style"):
        if profile.get(field):
            print(f"  {field}: {mark(profile[field])}")
    for field in ("voice_lines", "goals", "values", "fears", "hard_lines", "persuaded_by",
                  "secrets", "knowledge"):
        if profile.get(field):
            print(f"  {field}:")
            for item in profile[field]:
                print(f"    - {mark(item)}")
    for other, entry in (profile.get("relationships") or {}).items():
        if entry.get("note"):
            print(f"  relationships.{other}: {mark(entry['note'])}")
    changes = conversation.arc_changes(name)
    if changes:
        print(f"\nChanged in this playthrough ({plural(len(changes), 'change')}):")
        for line in describe_changes(changes):
            print(line)
    else:
        print("\n[No changes in this playthrough yet.]")


def handle_bake(packs, conversation, argument):
    """/bake <name>: <change> changes an AI character in this playthrough
    (Eric, Dec 8); /bake <name> [playthrough] folds a card's changes into its
    written fields. Returns True if the card file changed."""
    if ":" in argument:
        return bake_playthrough(packs, conversation, argument)
    words = argument.split()
    with_playthrough = bool(words) and words[-1].lower() == "playthrough"
    name_text = " ".join(words[:-1] if with_playthrough else words)
    pack = find_pack(packs, conversation)
    card_name, path = find_card(pack, name_text) if pack and name_text else (None, None)
    if not card_name:
        print("\nUsage: /bake <name> [playthrough]")
        return False
    if with_playthrough and card_name not in conversation.character_names:
        print(f"\n{card_name} is your character; only AI characters change in a playthrough.")
        return False
    data = read_card(path)
    extra = conversation.arc_changes(card_name) if with_playthrough else []
    try:
        baked, differences = bake_card(data, extra)
    except CardEditError as error:
        print(f"\n[Can't bake {card_name}: {error}]")
        return False
    if not differences and not data.get("changes"):
        print(f"\n[{card_name}'s card has nothing to bake.]")
        return False
    print(f"\n{card_name}: the written fields will become:")
    for field, before, after in differences:
        print(f"  {field}")
        print(f"    was: {before}")
        print(f"    now: {after}")
    print(
        f"\nThis rewrites {path.name}: its change list is cleared and its pinned text moves "
        f"to \"pinned\". New playthroughs of {conversation.story['title']} start from this "
        f"version; playthroughs already started keep their own copy (/card update {card_name} "
        f"takes it in). The old file is kept as {path.name}.bak."
    )
    if ask_choice("Bake? (y)es, (n)o", ["y", "n"], "n") != "y":
        print("[Nothing changed.]")
        return False
    shutil.copyfile(path, path.with_name(path.name + ".bak"))
    write_card(path, baked)
    print(f"\n[Baked {card_name} into {path.name}.]")
    return True


def bake_playthrough(packs, conversation, argument):
    """/bake <name>: <change>. The change is filed into the character's fields
    (you approve it, as with /add) and becomes part of them in this
    playthrough from the next message on: earlier messages keep who they
    were, and /undo of your last turn takes it back. Your change is pinned,
    so the engine's suggestions can't reword it. Returns False (no card file
    changes)."""
    name_text, _, change = argument.partition(":")
    change = change.strip()
    user = conversation.user_character["name"]
    if name_text.strip().casefold() == user.casefold():
        print(f"\n{user} is your character: you decide who {user} is as you write.")
        return False
    name = find_character(conversation, name_text) if name_text.strip() else None
    if not name or not change:
        print("\nUsage: /bake <name>: <change>   e.g. /bake Bonnie: admits Maddie is faster over 40 yards")
        return False
    pack = find_pack(packs, conversation)
    cast = cast_names(pack) if pack else conversation.character_names + [user]
    if not conversation.history:
        print(f"\n[Working your change into how {name} starts in this playthrough...]")
        result = sort_notes(conversation.profile(name), [change], cast)[0]
        accepted, _ = review_note(name, result, from_inbox=False)
        if accepted:
            conversation.accept_arc_changes(name, accepted)
            print(starting_change_note(name))
        return False
    print(f"\n[Working your change into {name} as they are in this playthrough...]")
    result = sort_notes(conversation.profile(name), [change], cast)[0]
    accepted, _ = review_note(name, result, from_inbox=False)
    if accepted:
        conversation.accept_arc_changes(name, accepted)
        print(
            f"\n[{name} has changed in this playthrough, from the next message on; earlier messages "
            f"keep who {name} was. /undo of your last turn takes it back, and /card {name} lists it. "
            f"/bake {name} playthrough would write it into the story's card, which new playthroughs start from.]"
        )
    return False


def starting_change_note(name):
    return (
        f"\n[{name} starts this playthrough changed; the card and other playthroughs are "
        f"unchanged. It stays for the whole playthrough (/undo doesn't remove it), and copies "
        f"made with /fork or /restore keep it. /card {name} lists it; /bake {name} playthrough "
        f"would write it into the story's card, which new playthroughs start from.]"
    )


def run_engine_action(action):
    """Run an engine call, reporting cancellation and errors."""
    try:
        return action()
    except KeyboardInterrupt:
        print("\n[Cancelled. Nothing was changed.]")
    except ValueError as error:
        print(f"\n{error}")
    except Exception as error:
        print(f"\nError: {error}")
        print("Check that Ollama is running and the model is installed.")
    return None


def parse_toggle(argument, current):
    if argument in ("", "toggle"):
        return not current
    if argument in ("on", "off"):
        return argument == "on"
    return None


def handle_model_command(argument):
    """/model: show or switch the main model, or the explicit-turn model.
    Takes effect from the next call. The new model is loaded right away, so
    the wait (and any error) comes now rather than mid-turn."""
    words = argument.split()
    intimate = bool(words) and words[0].lower() == "intimate"
    if intimate:
        words = words[1:]
    try:
        installed = llm_client.installed_models()
    except Exception as error:  # Ollama not running, etc.
        print(f"\nCan't reach Ollama: {error}")
        return
    if not words:
        explicit = llm_client.INTIMATE_MODEL or f"same as main ({llm_client.MODEL})"
        print(f"\n[model {llm_client.MODEL} | explicit turns: {explicit}]")
        print("Installed: " + ", ".join(installed))
        print("Usage: /model <name>  |  /model intimate <name|off>")
        return
    if len(words) > 1:
        print("\nUsage: /model <name>  |  /model intimate <name|off>")
        return
    if intimate and words[0].lower() in ("off", "none"):
        llm_client.set_intimate_model(None)
        print(f"\n[explicit turns: same as main ({llm_client.MODEL})]")
        return
    model = llm_client.resolve_model(words[0])
    if model is None:
        print(f"\nNo installed model called '{words[0]}'. Installed: {', '.join(installed)}")
        return
    if intimate:
        # Not preloaded: that would push the main model out of the GPU, and
        # this one loads by itself at the next explicit turn.
        llm_client.set_intimate_model(model)
        print(f"\n[explicit turns: {model}; everything else stays on {llm_client.MODEL}]")
        print("Each explicit turn swaps models in the GPU, which adds a load each way.")
        return
    print(f"\nLoading {model}...")
    try:
        llm_client.preload(model)
    except Exception as error:
        print(f"Couldn't load {model}: {error}. Nothing changed.")
        return
    llm_client.set_model(model)
    print(f"[model {model}]")


def handle_length_command(conversation, argument):
    if argument not in LENGTH_MODES:
        print(f"\nUsage: /length {'|'.join(LENGTH_MODES)}")
        return
    conversation.set_length_mode(argument)
    print_setting("length", conversation.length_mode)


def plural(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


def thread_line(thread, current_id, with_story=False):
    """One playthrough in /threads: its name, how far it has got, what makes
    it its own (starting changes, save points) and when it was last used."""
    marker = "*" if thread["id"] == current_id else " "
    details = [thread["story_title"]] if with_story else []
    details.append(plural(thread["turns"], "turn"))
    if thread["turns"]:
        details.append(f"day {thread['day'] + 1}")
    started = sorted((thread["settings"].get("start_changes") or {}))
    if started:
        details.append(f"starts changed: {', '.join(started)}")
    points = len(thread["settings"].get("save_points") or [])
    if points:
        details.append(plural(points, "save point"))
    if thread["forked_from"]:
        details.append(f"copied from #{thread['forked_from']}")
    details.append(f"last used {thread['updated_at'][:16]}")
    return f"{marker} #{thread['id']}  {thread['title']}  [{', '.join(details)}]"


def print_threads(store, current_id, story=None):
    """/threads: the playthroughs of `story` (a story dict), or every story's."""
    threads = store.list_threads(story["id"] if story else None)
    if not threads:
        print("\nNo saved playthroughs.")
        return
    title = f"Playthroughs of {story['title']}:" if story else "Saved playthroughs:"
    print(f"\n{title}")
    for thread in threads:
        print(thread_line(thread, current_id, with_story=story is None))
    if story:
        others = len(store.list_threads()) - len(threads)
        if others:
            print(f"[{plural(others, 'more playthrough')} in other stories: /threads all]")


def print_save_points(conversation):
    points = conversation.live_save_points()
    if not points:
        print("\n[No save points in this playthrough. /save <name> makes one.]")
        return
    print(f"\nSave points in {conversation.thread_title}:")
    for point in points:
        print(f"  {point['label']}  [turn {point['turn']}, day {point.get('day', 0) + 1}]")
    print("[/restore <name> copies the playthrough as it was there; this one is kept.]")


def delete_playthrough(store, conversation, argument):
    """/delete <id|name>: permanently delete another playthrough of any story,
    after you type its name."""
    thread_id = store.find_thread(argument) if argument else None
    if thread_id is None:
        print("\nUsage: /delete <id|name>  (see /threads all)")
        return
    if thread_id == conversation.thread_id:
        print("\n[You're in that playthrough. /load another one first, then delete it.]")
        return
    thread = store.get_thread(thread_id)
    print(
        f"\nThis permanently deletes #{thread_id} {thread['title']}: its messages, memories, "
        f"character changes and save points. Copies made from it are kept."
    )
    answer = input(f"Type its name ({thread['title']}) to delete it, or Enter to keep it: ").strip()
    if answer.casefold() != thread["title"].casefold():
        print("[Kept.]")
        return
    store.delete_thread(thread_id)
    print(f"[Deleted #{thread_id} {thread['title']}.]")


def print_stories(store, current_story_id):
    print("\nStories:")
    for story in store.list_stories():
        marker = "*" if story["id"] == current_story_id else " "
        print(f"{marker} #{story['id']}  {story['title']}  [{plural(story['threads'], 'conversation')}]")


def main():
    logging.basicConfig(level=logging.WARNING, format="\n[warning: %(message)s]")
    # STORY_ENGINE_DB points at a different database file, e.g. for testing.
    store = Store(os.environ.get("STORY_ENGINE_DB") or DEFAULT_DB_PATH)
    packs = sync_packs(store)
    thread_id = store.latest_thread()
    if thread_id is None:
        if not packs:
            print(f"No story packs found in {STORIES_DIR}. Add one and run again.")
            return
        thread_id = store.create_thread(store.find_story(packs[0]["title"]))
    renderer = Renderer()

    print("=" * 45)
    print("            STORY ENGINE")
    print("=" * 45)
    print(ui.grouped_help(HELP, HELP_TOPICS))
    conversation = open_conversation(store, thread_id, renderer)
    ui.setup_input(KNOWN_COMMANDS, COMMAND_WORDS, lambda: CURRENT_NAMES, str(HISTORY_PATH))

    while True:
        try:
            user_input = input(f"\n{conversation.user_character['name']}: ")
            # Drop invisible characters (byte-order marks, zero-width spaces)
            # that pasted or piped text can carry; they would hide a leading "/".
            user_input = user_input.translate(INVISIBLE_CHARACTERS).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nEnding conversation.")
            break
        if not user_input:
            continue

        think_once = False
        if user_input.lower().startswith(THINK_PREFIX):
            think_once = True
            user_input = user_input[len(THINK_PREFIX):].strip()
            if not user_input:
                print(f"\nAdd a message after {THINK_PREFIX}.")
                continue

        command, _, argument = user_input.partition(" ")
        command = command.lower()
        argument = argument.strip()

        if not command.startswith("/"):
            if run_engine_action(lambda: conversation.user_message(user_input, think_once=think_once)):
                offer_milestone(conversation, renderer)
            renderer.milestone = None
            continue

        if command == "/quit":
            print("Ending conversation.")
            break
        elif command == "/help":
            print(ui.grouped_help(HELP, HELP_TOPICS, argument))
        elif command == "/color":
            value = parse_toggle(argument.lower(), ui.colour_enabled())
            if value is None:
                print("\nUsage: /color [on|off]")
            else:
                ui.set_colour(value)
                print_setting("color", value)
        elif command == "/continue":
            result = run_engine_action(
                lambda: conversation.continue_conversation(
                    think_once=think_once, location=argument or None
                )
            )
            if result is False:
                print("\nThere is no conversation to continue yet.")
            elif result:
                offer_milestone(conversation, renderer)
            renderer.milestone = None
        elif command == "/skip":
            header = time_skip.header_for(argument)
            if not header:
                print("\nUsage: /skip <when>[, <place>]  (night, evening, next morning, tomorrow night, "
                      "2 days, a week, Saturday...; e.g. /skip next morning, the film room)")
            else:
                text = f"*{header}.*"
                print(f"\n{text}")
                if run_engine_action(lambda: conversation.user_message(text, think_once=think_once)):
                    offer_milestone(conversation, renderer)
                renderer.milestone = None
        elif command == "/retry":
            if run_engine_action(lambda: conversation.retry(think_once=think_once)) is False:
                print("\nThere is nothing to retry yet.")
            renderer.milestone = None
        elif command == "/undo":
            if conversation.undo_last_turn():
                print(f"\nLast turn permanently deleted. Now at turn {conversation.current_turn}.")
            else:
                print("\nThere is no previous turn to undo.")
        elif command == "/info":
            print_info(conversation, renderer)
        elif command == "/scene":
            print("\nCurrent scene state:")
            print(conversation.scene_manager.describe())
            rooms = conversation.scene_manager.rooms_summary()
            if rooms:
                print(rooms)
        elif command == "/decisions":
            if not conversation.agency_enabled:
                print("\nCharacter agency is off for this story.")
            else:
                print(f"\n{conversation.agency.describe()}")
        elif command == "/relationships":
            if not conversation.track_relationships:
                print("\nRelationship tracking is off for this story.")
            else:
                names = {name.casefold(): name for name in conversation.relationships.viewers}
                name = names.get(argument.strip().casefold()) if argument.strip() else None
                if argument.strip() and name is None:
                    print(f"\nNo AI character called '{argument.strip()}'. "
                          f"Try: {', '.join(conversation.relationships.viewers)}.")
                else:
                    print(f"\n{conversation.relationships.describe(name)}")
        elif command == "/memories":
            if not conversation.remember:
                print("\nMemory is off for this story.")
            else:
                people = conversation.memory.people
                names = {name.casefold(): name for name in people}
                name = names.get(argument.strip().casefold()) if argument.strip() else None
                if argument.strip() and name is None:
                    print(f"\nNo one called '{argument.strip()}'. Try: {', '.join(people)}.")
                else:
                    print(f"\n{conversation.memory.describe(name)}")
        elif command == "/think":
            value = parse_toggle(argument.lower(), conversation.thinking)
            if value is None:
                print("\nUsage: /think [on|off]")
            else:
                conversation.set_thinking(value)
                print_setting("thinking", conversation.thinking)
        elif command == "/narrator":
            value = parse_toggle(argument.lower(), conversation.narrator_enabled)
            if value is None:
                print("\nUsage: /narrator [on|off]")
            else:
                conversation.set_narrator(value)
                print_setting("narrator", conversation.narrator_enabled)
        elif command == "/pov":
            value = parse_toggle(argument.lower(), conversation.pov)
            if value is None:
                print("\nUsage: /pov [on|off]")
            else:
                conversation.set_pov(value)
                print_setting("pov", conversation.pov)
        elif command == "/model":
            handle_model_command(argument)
        elif command == "/length":
            handle_length_command(conversation, argument.lower())
        elif command in LENGTH_ALIASES:
            handle_length_command(conversation, LENGTH_ALIASES[command])
        elif command == "/debug":
            renderer.debug = not renderer.debug
            print(f"\n[debug {'on' if renderer.debug else 'off'}]")
        elif command == "/reload":
            packs = sync_packs(store)
            old = conversation
            conversation = open_conversation(store, conversation.thread_id, renderer, quiet=True)
            changes = reload_report(old, conversation)
            print(f"\n[Reloaded {plural(len(packs), 'story pack')}. New playthroughs start from "
                  f"the cards as they are now.]")
            if changes:
                for line in changes:
                    print(f"  {line}")
            else:
                print("[This playthrough's copies of the cards match the story's cards, and "
                      "story.json is unchanged.]")
            for warning in conversation.arc_warnings:
                print(f"\n[Playthrough change warning: {warning}]")
        elif command in ("/add", "/bake"):
            handler = handle_add if command == "/add" else handle_bake
            if run_engine_action(lambda: handler(packs, conversation, argument)):
                packs = sync_packs(store, review_inbox=False)
                conversation = open_conversation(store, conversation.thread_id, renderer, quiet=True)
                for warning in conversation.arc_warnings:
                    print(f"\n[Playthrough change warning: {warning}]")
        elif command == "/evolve":
            run_engine_action(lambda: handle_evolve(conversation, argument))
        elif command == "/card":
            action, _, rest = argument.partition(" ")
            if action.lower() in ("edit", "update"):
                handler = edit_card_copy if action.lower() == "edit" else update_card_copy
                if run_engine_action(lambda: handler(conversation, rest.strip())):
                    conversation = open_conversation(store, conversation.thread_id, renderer, quiet=True)
                    for warning in conversation.arc_warnings:
                        print(f"\n[Playthrough change warning: {warning}]")
            else:
                show_card(conversation, argument)
        elif command == "/state":
            name = find_character(conversation, argument) if argument else None
            if argument and not name:
                print(f"\nNo AI character called '{argument}'. Try: {', '.join(conversation.character_names)}.")
            else:
                print(f"\n{conversation.character_state.describe(name)}")
        elif command == "/changes":
            name = find_character(conversation, argument) if argument else None
            if not name:
                print(f"\nUsage: /changes <name>  ({', '.join(conversation.character_names)})")
            else:
                print(f"\n{conversation.character_state.describe_ledger(name)}")
        elif command == "/meanwhile":
            value = parse_toggle(argument.lower(), conversation.meanwhile)
            if value is None:
                print("\nUsage: /meanwhile [on|off]")
            else:
                conversation.set_meanwhile(value)
                print(f"\n[Meanwhile cut-aways {'on' if value else 'off'}.]")
        elif command == "/milestones":
            value = parse_toggle(argument.lower(), conversation.milestones)
            if value is None:
                print("\nUsage: /milestones [on|off]")
            else:
                conversation.set_milestones(value)
                print(f"\n[Milestone reviews {'on' if value else 'off'}.]")
        elif command == "/stories":
            print_stories(store, conversation.story["id"])
        elif command == "/story":
            story_id = store.find_story(argument) if argument else None
            if story_id is None:
                print("\nUsage: /story <id|title>  (see /stories)")
                continue
            target = store.latest_thread(story_id) or store.create_thread(story_id)
            store.touch_thread(target)
            conversation = open_conversation(store, target, renderer)
        elif command == "/threads":
            print_threads(store, conversation.thread_id,
                          None if argument.lower() == "all" else conversation.story)
        elif command in ("/new", "/reset"):
            new_id = store.create_thread(
                conversation.story["id"],
                title=argument or None,
                settings={"thinking": conversation.thinking, "length_mode": conversation.length_mode},
            )
            print("\n[Started a new playthrough. Earlier ones are kept; see /threads. Before your "
                  "first message, /bake <name>: <change> sets how a character starts in this one.]")
            conversation = open_conversation(store, new_id, renderer)
        elif command == "/load":
            # A name is looked up in this story first, then in every story.
            target = None
            if argument:
                target = (store.find_thread(argument, conversation.story["id"])
                          or store.find_thread(argument))
            if target is None:
                print("\nUsage: /load <id|name>  (see /threads)")
                continue
            store.touch_thread(target)
            conversation = open_conversation(store, target, renderer)
        elif command == "/rename":
            try:
                conversation.rename(argument)
            except ValueError:
                print("\nUsage: /rename <new name>")
                continue
            print(f"\n[This playthrough is now called {conversation.thread_title}.]")
        elif command == "/delete":
            delete_playthrough(store, conversation, argument)
        elif command == "/save":
            if not argument:
                print("\nUsage: /save <name>   e.g. /save before the race")
                continue
            try:
                point = conversation.save_point(argument)
            except ValueError as error:
                print(f"\n[{error}]")
                continue
            print(f"\n[Saved \"{point['label']}\" at turn {point['turn']}. /restore {point['label']} "
                  f"comes back here in a copy; /undo past this turn removes it.]")
        elif command == "/saves":
            print_save_points(conversation)
        elif command == "/restore":
            if not argument:
                print("\nUsage: /restore <save point>  (see /saves)")
                continue
            try:
                new_id = conversation.restore_point(argument)
            except ValueError as error:
                print(f"\n[{error} See /saves.]")
                continue
            print(f"\n[Copied this playthrough as it was at \"{argument}\" into #{new_id}. "
                  f"Switching to the copy; the original is kept.]")
            conversation = open_conversation(store, new_id, renderer)
        elif command == "/fork":
            up_to = None
            if argument:
                if not argument.isdigit():
                    print("\nUsage: /fork [turn]")
                    continue
                up_to = int(argument)
            try:
                new_id = conversation.fork(up_to_turn=up_to)
            except ValueError as error:
                print(f"\n{error}")
                continue
            through = up_to if up_to is not None else conversation.current_turn
            copied = "turn 1" if through == 1 else f"turns 1-{through}"
            print(f"\n[Copied {copied} into conversation #{new_id}. Switching to the copy.]")
            conversation = open_conversation(store, new_id, renderer)
        else:
            close = ui.suggest(command, KNOWN_COMMANDS)
            hint = f" Did you mean {close}?" if close else ""
            print(f"\nUnknown command: {command}.{hint} Type /help for the list.")


if __name__ == "__main__":
    main()
