from character import Character
from conversation import Conversation, LENGTH_MODES

from characters.character_a import CHARACTER as A
from characters.character_b import CHARACTER as B
from characters.character_c import CHARACTER as C
from characters.user_character import user_character as USER_CHARACTER


THINK_PREFIX = "!think"
LENGTH_ALIASES = {"/brief": "low", "/long": "high", "/auto": "auto"}


def print_settings(conversation):
    print(
        f"\n[thinking {'on' if conversation.thinking else 'off'} | "
        f"length {conversation.length_mode}]"
    )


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


def main():
    characters = [Character(A), Character(B), Character(C)]
    conversation = Conversation(characters, USER_CHARACTER)

    print("=" * 45)
    print("       THREE-CHARACTER STORY ENGINE")
    print("=" * 45)
    print("\nCharacters:")
    for character in characters:
        print(f"- {character.name}")

    print("\nCommands:")
    print("/continue - allow up to three more AI responses")
    print("/scene    - display tracked character locations and participation")
    print("/think    - toggle thinking (or /think on, /think off)")
    print("/length   - auto | low | medium | high  (aliases: /auto, /brief, /long)")
    print("/undo     - delete your last turn, including continuations")
    print("/reset    - start a new conversation")
    print("/quit     - exit")
    print(f"\nPrefix a message (or /continue) with {THINK_PREFIX} to think for that turn only.")
    print_settings(conversation)

    while True:
        user_input = input(f"\n{USER_CHARACTER['name']}: ").strip()
        if not user_input:
            continue

        think_once = False
        if user_input.lower().startswith(THINK_PREFIX):
            think_once = True
            user_input = user_input[len(THINK_PREFIX):].strip()
            if not user_input:
                print(f"\nAdd a message after {THINK_PREFIX}.")
                continue

        command, _, argument = user_input.lower().partition(" ")
        argument = argument.strip()

        if command == "/quit":
            print("Ending conversation.")
            break

        if command == "/undo":
            if conversation.undo_last_turn():
                print("\nLast turn deleted.")
            else:
                print("\nThere is no previous turn to undo.")
            continue

        if command == "/scene":
            print("\nCurrent scene state:")
            print(conversation.scene_manager.describe())
            continue

        if command == "/think":
            handle_think_command(conversation, argument)
            continue

        if command == "/length":
            handle_length_command(conversation, argument)
            continue

        if command in LENGTH_ALIASES:
            handle_length_command(conversation, LENGTH_ALIASES[command])
            continue

        if command == "/continue":
            try:
                if not conversation.continue_conversation(think_once=think_once):
                    print("\nThere is no conversation to continue yet.")
            except Exception as error:
                print(f"\nError: {error}")
                print("Check that Ollama is running and the model is installed.")
            continue

        if command == "/reset":
            conversation.reset()
            print("Conversation and scene state reset.")
            continue

        try:
            conversation.user_message(user_input, think_once=think_once)
        except Exception as error:
            print(f"\nError: {error}")
            print("Check that Ollama is running and the model is installed.")


if __name__ == "__main__":
    main()
