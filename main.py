"""Terminal front end for the story engine.

The engine (`Conversation`) never prints; this module renders its events and
turns typed commands into engine calls. A web UI can replace this file.
"""

import logging
import os

from agency import LEVEL_NAMES
from card_edits import (
    CARD_SIZE_GUIDE,
    EVOLVE_MIN_MESSAGES,
    CardEditError,
    card_size,
    effective_card,
    inbox_notes,
    pinned_texts,
    propose_evolution,
    read_card,
    record_changes,
    sort_notes,
)
from conversation import Conversation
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
/retry            - regenerate the latest AI replies, keeping your message
/undo             - permanently delete your last turn and every reply to it
/scene            - show tracked character locations and participation
/decisions        - show open decisions and where each character stands
/relationships [name] - how each AI character feels about everyone, and why
/memories [name]  - what the story remembers and who knows it (or what one person knows)
/think [on|off]   - toggle thinking
/length <mode>    - auto | low | medium | high  (aliases: /auto, /brief, /long)
/narrator [on|off]- toggle narration beats (side characters still answer)
/stories          - list stories
/story <id|title> - switch to a story (resumes its latest conversation)
/threads          - list saved conversations
/new [name]       - start a new conversation in this story (/reset does the same)
/load <id>        - switch to a saved conversation
/fork [turn]      - copy this conversation (optionally only up to a turn) and switch to it
/reload           - re-read the story packs, and sort any notes in the cards' "inbox"
/add <name>: <note> - add something to a character card; you approve where it goes
/evolve [name]    - suggest card updates from the recent story; you approve each one
/debug            - show why the router picks each speaker, each decision check,
                    relationship events and changes, new memories, and each fix to a reply
/help             - show this list
/quit             - exit

Prefix a message, /continue or /retry with {THINK_PREFIX} to think for that turn only.
Ctrl+C while characters are replying cancels the turn without saving it."""


def print_segments(speaker, segments):
    voiced = next((segment for segment in segments if segment.get("voice")), None)
    if voiced:
        role = f", {voiced['role']}" if voiced.get("role") else ""
        print(f"\n{speaker} (as {voiced['voice']}{role}):")
    else:
        print(f"\n{speaker}:")
    for segment in segments:
        if segment["type"] == "narration":
            print(f"*{segment['text']}*")
        else:
            print(segment["text"])


class Renderer:
    """Prints engine events."""

    def __init__(self):
        self.debug = False

    def __call__(self, event):
        kind = event["type"]
        if kind == "message":
            print_segments(event["speaker"], event["segments"])
        elif kind == "route":
            if self.debug:
                who = event["speaker"] + (f" as {event['voice']}" if event.get("voice") else "")
                print(
                    f"\n[router: {who} ({event['intensity']}, {event['focus']}) "
                    f"- {event['reason']}]"
                )
        elif kind == "batch_status":
            scene = event["tier"].upper()
            if event["focus"] == "action":
                scene += " ACTION"
            where = f" | Off-screen: {event['location']}" if event.get("location") else ""
            status = (
                f"[Turn {event['turn']}{where} | Scene: {scene} ({event['source']}) | "
                f"thinking {'on' if event['thinking'] else 'off'}"
            )
            if event["tier"] == "high" and not event["thinking"]:
                status += f" | /think on or prefix {THINK_PREFIX} for deeper replies"
            print(f"\n{status}]")
        elif kind == "end":
            print("\n[The interaction has naturally concluded.]")
            if event.get("reason"):
                print(f"[Router: {event['reason']}]")
        elif kind == "limit":
            print(f"\n[Response limit reached: {event['count']} AI responses for a {event['tier']} scene.]")
        elif kind == "notice":
            print(f"\n[{event['text']}]")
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
        elif kind == "relationships":
            if self.debug:
                for item in event["events"]:
                    seen = "public" if item["public"] else "private"
                    print(f"\n[relationship event: {item['actor']} {item['type']} {item['target']} "
                          f"({seen}, matters {item['matters']}) - {item['reason']}]")
                by_pair = {}
                for change in event["changes"]:
                    key = f"{change['viewer']} -> {change['other']}"
                    by_pair.setdefault(key, []).append(f"{change['dimension']} {change['change']:+d}")
                for key, parts in by_pair.items():
                    print(f"[  {key}: {', '.join(parts)}]")
        elif kind == "memory":
            if self.debug:
                for item in event["added"]:
                    print(f"\n[memory ({item['kind']}, importance {item['importance']}): {item['text']} "
                          f"- known by {', '.join(item['knowers'])}]")
                for item in event["resolved"]:
                    print(f"[promise {item['status']}: {item['text']}]")
                for item in event["shared"]:
                    print(f"[{', '.join(item['with'])} learned: {item['text']}]")
                if event["summary"]:
                    print(f"[chapter summary of {event['summary']['merged']} memories: {event['summary']['text']}]")
        elif kind == "cleanup":
            if self.debug:
                parts = []
                if event["narration"]:
                    parts.append(f"moved {plural(event['narration'], 'unmarked narration sentence')} out of speech")
                if event["removed"]:
                    parts.append("dropped lines written for others: " + "; ".join(event["removed"]))
                print(f"\n[cleanup: {event['speaker']}: {', '.join(parts)}]")


def print_decision_event(event):
    """Debug view of the decision check. In normal play, positions show only
    through what the characters say and do."""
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


def print_settings(conversation):
    print(
        f"\n[thinking {'on' if conversation.thinking else 'off'} | "
        f"length {conversation.length_mode} | "
        f"narrator {'on' if conversation.narrator_enabled else 'off'}]"
    )


def open_conversation(store, thread_id, renderer, quiet=False):
    conversation = Conversation(store, thread_id, on_event=renderer)
    if quiet:
        return conversation
    print(
        f"\n=== {conversation.story['title']} | {conversation.thread_title} "
        f"(#{thread_id}) | turn {conversation.current_turn} ==="
    )
    recap = conversation.recent_messages(RECAP_MESSAGES)
    if recap:
        print("\n--- Recap ---")
        for entry in recap:
            print_segments(entry["speaker"], entry["segments"])
        print("\n--- End of recap ---")
    elif conversation.story.get("premise"):
        print(f"\n{conversation.story['premise']}")
    print_settings(conversation)
    return conversation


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
            print(f"\n[Card warning ({pack['title']}): {warning}]")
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
    """/add <name>: <note>. Returns True if a card changed."""
    name, sep, note = argument.partition(":")
    if not sep or not name.strip() or not note.strip():
        print("\nUsage: /add <name>: <what to add>   e.g. /add Bonnie: terrified of deep water")
        return False
    pack = find_pack(packs, conversation)
    card_name, path = find_card(pack, name) if pack else (None, None)
    if not card_name:
        print(f"\nNo character called '{name.strip()}' in this story.")
        return False
    data = read_card(path)
    print(f"\n[Sorting your note into {card_name}'s card...]")
    result = sort_notes(effective_card(data)[0], [note.strip()], cast_names(pack))[0]
    accepted, _ = review_note(card_name, result, from_inbox=False)
    return save_card_changes(card_name, path, accepted) if accepted else False


def handle_evolve(packs, conversation, argument):
    """/evolve [name]. Returns True if a card changed."""
    if not conversation.history:
        print("\nThere is no story yet to learn from.")
        return False
    pack = find_pack(packs, conversation)
    if pack is None:
        print("\nThis story's pack isn't loaded; try /reload.")
        return False
    if len(conversation.history) < EVOLVE_MIN_MESSAGES:
        print(
            f"\n[Only {plural(len(conversation.history), 'message')} of story so far. "
            "Suggestions may read too much into a single scene; reject anything that isn't earned.]"
        )
    if argument:
        card_name, _ = find_card(pack, argument)
        if not card_name:
            print(f"\nNo character called '{argument}' in this story.")
            return False
        names = [card_name]
    else:
        names = [c["name"] for c in pack["characters"]]
    changed = False
    for name in names:
        try:
            changed = evolve_one(pack, conversation, name) or changed
        except KeyboardInterrupt:
            print(f"\n[Stopped. Nothing more was saved for {name}.]")
            break
    return changed


def evolve_one(pack, conversation, name):
    path = pack["card_files"][name]
    data = read_card(path)
    print(f"\n[Reviewing the recent story for changes to {name}...]")
    proposals = propose_evolution(
        effective_card(data)[0], pinned_texts(data), conversation.history, cast_names(pack)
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
        choice = ask_choice("  (a)ccept, (e)dit text, (r)eject", ["a", "e", "r"], "a")
        if choice == "r":
            continue
        if choice == "e":
            edit_texts([proposal])
        accepted.append({**proposal, "by": "engine", "pinned": False})
    return save_card_changes(name, path, accepted)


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


def handle_length_command(conversation, argument):
    if argument not in LENGTH_MODES:
        print(f"\nUsage: /length {'|'.join(LENGTH_MODES)}")
        return
    conversation.set_length_mode(argument)
    print_settings(conversation)


def plural(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


def print_threads(store, current_id):
    threads = store.list_threads()
    if not threads:
        print("\nNo saved conversations.")
        return
    print("\nSaved conversations:")
    for thread in threads:
        marker = "*" if thread["id"] == current_id else " "
        fork = f", forked from #{thread['forked_from']}" if thread["forked_from"] else ""
        print(
            f"{marker} #{thread['id']}  {thread['title']}  "
            f"[{thread['story_title']}, {plural(thread['turns'], 'turn')}{fork}, "
            f"last used {thread['updated_at'][:16]}]"
        )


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
    print(HELP)
    conversation = open_conversation(store, thread_id, renderer)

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
            run_engine_action(lambda: conversation.user_message(user_input, think_once=think_once))
            continue

        if command == "/quit":
            print("Ending conversation.")
            break
        elif command == "/help":
            print(HELP)
        elif command == "/continue":
            result = run_engine_action(
                lambda: conversation.continue_conversation(
                    think_once=think_once, location=argument or None
                )
            )
            if result is False:
                print("\nThere is no conversation to continue yet.")
        elif command == "/retry":
            if run_engine_action(lambda: conversation.retry(think_once=think_once)) is False:
                print("\nThere is nothing to retry yet.")
        elif command == "/undo":
            if conversation.undo_last_turn():
                print(f"\nLast turn permanently deleted. Now at turn {conversation.current_turn}.")
            else:
                print("\nThere is no previous turn to undo.")
        elif command == "/scene":
            print("\nCurrent scene state:")
            print(conversation.scene_manager.describe())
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
                print_settings(conversation)
        elif command == "/narrator":
            value = parse_toggle(argument.lower(), conversation.narrator_enabled)
            if value is None:
                print("\nUsage: /narrator [on|off]")
            else:
                conversation.set_narrator(value)
                print_settings(conversation)
        elif command == "/length":
            handle_length_command(conversation, argument.lower())
        elif command in LENGTH_ALIASES:
            handle_length_command(conversation, LENGTH_ALIASES[command])
        elif command == "/debug":
            renderer.debug = not renderer.debug
            print(f"\n[debug {'on' if renderer.debug else 'off'}]")
        elif command == "/reload":
            packs = sync_packs(store)
            print(f"\n[Reloaded {plural(len(packs), 'story pack')}.]")
            conversation = open_conversation(store, conversation.thread_id, renderer)
        elif command in ("/add", "/evolve"):
            handler = handle_add if command == "/add" else handle_evolve
            if run_engine_action(lambda: handler(packs, conversation, argument)):
                packs = sync_packs(store, review_inbox=False)
                conversation = open_conversation(store, conversation.thread_id, renderer, quiet=True)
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
            print_threads(store, conversation.thread_id)
        elif command in ("/new", "/reset"):
            new_id = store.create_thread(
                conversation.story["id"],
                title=argument or None,
                settings={"thinking": conversation.thinking, "length_mode": conversation.length_mode},
            )
            if command == "/reset":
                print("\n[Started a new conversation. Earlier ones are kept; see /threads.]")
            conversation = open_conversation(store, new_id, renderer)
        elif command == "/load":
            if not argument.lstrip("#").isdigit() or store.get_thread(int(argument.lstrip("#"))) is None:
                print("\nUsage: /load <id>  (see /threads for ids)")
                continue
            target = int(argument.lstrip("#"))
            store.touch_thread(target)
            conversation = open_conversation(store, target, renderer)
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
            print(f"\nUnknown command: {command}. Type /help for the list.")


if __name__ == "__main__":
    main()
