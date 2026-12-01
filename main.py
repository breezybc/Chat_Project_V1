"""Terminal front end for the story engine.

The engine (`Conversation`) never prints; this module renders its events and
turns typed commands into engine calls. A web UI can replace this file.
"""

import logging
import os

from conversation import Conversation, LENGTH_MODES
from storage import DEFAULT_DB_PATH, Store

from characters.character_a import CHARACTER as A
from characters.character_b import CHARACTER as B
from characters.character_c import CHARACTER as C
from characters.user_character import user_character as USER_CHARACTER


STARTER_STORY_TITLE = "Starter Story"
THINK_PREFIX = "!think"
LENGTH_ALIASES = {"/brief": "low", "/long": "high", "/auto": "auto"}
RECAP_MESSAGES = 6
INVISIBLE_CHARACTERS = dict.fromkeys(map(ord, "﻿​‌‍⁠"))

HELP = f"""
Commands:
/continue   - let the characters carry on (up to three more responses)
/retry      - regenerate the latest AI replies, keeping your message
/undo       - permanently delete your last turn and every reply to it
/scene      - show tracked character locations and participation
/think      - toggle thinking (or /think on, /think off)
/length     - auto | low | medium | high  (aliases: /auto, /brief, /long)
/threads    - list saved conversations
/new [name] - start a new conversation (/reset does the same)
/load <id>  - switch to a saved conversation
/fork [turn]- copy this conversation (optionally only up to a turn) and switch to the copy
/debug      - show why the router picks each speaker
/help       - show this list
/quit       - exit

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
                print(f"\n[router: {event['speaker']} ({event['intensity']}) - {event['reason']}]")
        elif kind == "batch_status":
            status = (
                f"[Turn {event['turn']} | Scene: {event['tier'].upper()} ({event['source']}) | "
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


def print_settings(conversation):
    print(
        f"\n[thinking {'on' if conversation.thinking else 'off'} | "
        f"length {conversation.length_mode}]"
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
    print_settings(conversation)
    return conversation


def run_engine_action(action):
    """Run an engine call, reporting cancellation and errors."""
    try:
        return action()
    except KeyboardInterrupt:
        print("\n[Cancelled. Nothing was changed.]")
    except Exception as error:
        print(f"\nError: {error}")
        print("Check that Ollama is running and the model is installed.")
    return None


def handle_think_command(conversation, argument):
    if argument in ("", "toggle"):
        conversation.set_thinking(not conversation.thinking)
    elif argument == "on":
        conversation.set_thinking(True)
    elif argument == "off":
        conversation.set_thinking(False)
    else:
        print("\nUsage: /think [on|off]")
        return
    print_settings(conversation)


def handle_length_command(conversation, argument):
    if argument not in LENGTH_MODES:
        print(f"\nUsage: /length {'|'.join(LENGTH_MODES)}")
        return
    conversation.set_length_mode(argument)
    print_settings(conversation)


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
            f"[{thread['story_title']}, {thread['turns']} turn{'' if thread['turns'] == 1 else 's'}{fork}, "
            f"last used {thread['updated_at'][:16]}]"
        )


def main():
    logging.basicConfig(level=logging.WARNING, format="\n[warning: %(message)s]")
    # STORY_ENGINE_DB points at a different database file, e.g. for testing.
    store = Store(os.environ.get("STORY_ENGINE_DB") or DEFAULT_DB_PATH)
    story_id = store.sync_story(STARTER_STORY_TITLE, [A, B, C], USER_CHARACTER)
    thread_id = store.latest_thread(story_id) or store.create_thread(story_id)
    renderer = Renderer()

    print("=" * 45)
    print("       THREE-CHARACTER STORY ENGINE")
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
            if run_engine_action(lambda: conversation.continue_conversation(think_once=think_once)) is False:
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
        elif command == "/think":
            handle_think_command(conversation, argument.lower())
        elif command == "/length":
            handle_length_command(conversation, argument.lower())
        elif command in LENGTH_ALIASES:
            handle_length_command(conversation, LENGTH_ALIASES[command])
        elif command == "/debug":
            renderer.debug = not renderer.debug
            print(f"\n[router debug {'on' if renderer.debug else 'off'}]")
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
