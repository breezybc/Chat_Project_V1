"""Terminal front end for the story engine.

The engine (`Conversation`) never prints; this module renders its events and
turns typed commands into engine calls. A web UI can replace this file.
"""

import logging
import os

from agency import LEVEL_NAMES
from conversation import Conversation, LENGTH_MODES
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
/think [on|off]   - toggle thinking
/length <mode>    - auto | low | medium | high  (aliases: /auto, /brief, /long)
/narrator [on|off]- toggle the narrator for this conversation
/stories          - list stories
/story <id|title> - switch to a story (resumes its latest conversation)
/threads          - list saved conversations
/new [name]       - start a new conversation in this story (/reset does the same)
/load <id>        - switch to a saved conversation
/fork [turn]      - copy this conversation (optionally only up to a turn) and switch to it
/reload           - re-read the story packs (after editing style or examples)
/debug            - show why the router picks each speaker, and each decision check
/help             - show this list
/quit             - exit

Prefix a message, /continue or /retry with {THINK_PREFIX} to think for that turn only.
Ctrl+C while characters are replying cancels the turn without saving it."""


def print_segments(speaker, segments):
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
                print(
                    f"\n[router: {event['speaker']} ({event['intensity']}, {event['focus']}) "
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


def open_conversation(store, thread_id, renderer):
    conversation = Conversation(store, thread_id, on_event=renderer)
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


def sync_packs(store):
    """Import every story pack. Returns the loaded packs."""
    packs, errors = load_all_packs()
    for error in errors:
        print(f"\n[Story pack problem: {error}]")
    for pack in packs:
        store.sync_pack(pack)
    return packs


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
