"""Terminal comforts for main.py (Dec 11, Eric's QOL ask): colours, command
history and tab completion, the grouped /help, and "did you mean" for a
mistyped command. Nothing here touches the engine; every piece falls back
quietly (no colours when output isn't a terminal or NO_COLOR is set, no
completion when no readline module is installed)."""

import difflib
import os
import sys

# ----- colours ---------------------------------------------------------------

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
ITALIC = "\033[3m"
# Bright, readable on dark and light terminals; picked per name, stably.
PALETTE = ["\033[96m", "\033[95m", "\033[93m", "\033[92m", "\033[94m", "\033[91m"]
USER_COLOUR = "\033[97m"
NARRATOR_COLOUR = "\033[90m"

_colour = None  # decided on first use, or by set_colour()
USER_NAME = None  # the user character's name, set by main.py when a playthrough opens


def colour_enabled():
    global _colour
    if _colour is None:
        _colour = (not os.environ.get("NO_COLOR")
                   and hasattr(sys.stdout, "isatty") and sys.stdout.isatty())
        if _colour and os.name == "nt":
            os.system("")  # turns on ANSI escape codes in the Windows console
    return _colour


def set_colour(enabled):
    """/color on|off for this run."""
    global _colour
    _colour = bool(enabled)
    if _colour and os.name == "nt":
        os.system("")


def paint(text, *codes):
    if not codes or not colour_enabled():
        return text
    return "".join(codes) + text + RESET


def name_colour(name, user_name=None):
    user_name = user_name or USER_NAME
    if name == "Narrator":
        return NARRATOR_COLOUR
    if user_name and name == user_name:
        return USER_COLOUR
    return PALETTE[sum(map(ord, name)) % len(PALETTE)]


def speaker(name, user_name=None, extra=""):
    """The speaker line: "Maddie:" in bold, in Maddie's colour."""
    return paint(f"{name}{extra}:", BOLD, name_colour(name, user_name))


def narration(text):
    return paint(f"*{text}*", ITALIC, DIM)


def system(text):
    """A bracketed note from the app: dim, so the story stands out."""
    return paint(text, DIM)


# ----- command history and tab completion -----------------------------------

def load_readline():
    """readline on Linux/macOS; on Windows, the readline module that
    pyreadline3 installs (pip install -r requirements.txt). None if neither
    loads; input() still works, and the Windows console keeps its own
    up-arrow history for the session."""
    try:
        import readline
        return readline
    except Exception:
        return None


class Completer:
    """Tab completes commands after "/", then a command's words (card edit,
    on/off, length modes) and character names; in plain text, names."""

    def __init__(self, commands, words_for, names):
        self.commands = sorted(commands)
        self.words_for = words_for  # command -> list of words for its argument
        self.names = names          # callable -> current character names
        self.matches = []

    def candidates(self, line, text):
        before = line[: len(line) - len(text)]
        if not before.strip() and text.startswith("/"):
            return [c + " " for c in self.commands if c.startswith(text.lower())]
        names = list(self.names())
        words = before.split()
        options = names
        if words and words[0].startswith("/"):
            options = list(self.words_for.get(words[0].lower(), [])) + names
        lowered = text.lower()
        return [o for o in dict.fromkeys(options) if o.lower().startswith(lowered)]

    def __call__(self, text, state):
        if state == 0:
            try:
                import readline
                line = readline.get_line_buffer()
            except Exception:
                line = text
            self.matches = self.candidates(line, text)
        return self.matches[state] if state < len(self.matches) else None


def setup_input(commands, words_for, names, history_path):
    """Turn on history (kept between runs in history_path) and completion.
    Returns True when a readline module is active."""
    readline = load_readline()
    if readline is None:
        return False
    try:
        readline.set_completer(Completer(commands, words_for, names))
        readline.set_completer_delims(" \t\n:,")
        if "libedit" in (getattr(readline, "__doc__", "") or ""):
            readline.parse_and_bind("bind ^I rl_complete")  # macOS
        else:
            readline.parse_and_bind("tab: complete")
        if hasattr(readline, "set_history_length"):
            readline.set_history_length(1000)
        if os.path.exists(history_path):
            readline.read_history_file(history_path)
    except Exception:
        return False

    import atexit

    def save():
        try:
            os.makedirs(os.path.dirname(history_path), exist_ok=True)
            readline.write_history_file(history_path)
        except Exception:
            pass

    atexit.register(save)
    return True


# ----- /help -----------------------------------------------------------------

def help_entries(help_text):
    """Split the full command list into {command: its lines}, in order."""
    entries = {}
    current = None
    for line in help_text.splitlines():
        if line.startswith("/"):
            current = line.split()[0]
            current = current.rstrip(":")
            key = current
            if key in entries:  # "/card edit" and "/bake <name> [playthrough]" etc.
                key = " ".join(line.split(" - ")[0].split()[:2])
            entries[key] = [line]
            current = key
        elif current and line.startswith(" ") and line.strip():
            entries[current].append(line)
        else:
            current = None
    return entries


def grouped_help(help_text, topics, topic=None):
    """/help: the overview; /help <topic>: that group; /help all: everything;
    /help /command: that command's lines."""
    entries = help_entries(help_text)
    if topic in (None, ""):
        lines = ["", "Most used:"]
        for command in topics["start"]:
            lines.extend(entries.get(command, []))
        lines.append("")
        lines.append("More: " + ", ".join(f"/help {name}" for name in topics if name != "start")
                     + ", /help all (everything), /help /<command> (one command)")
        return "\n".join(lines)
    topic = topic.lower()
    if topic == "all":
        return help_text
    if topic.startswith("/"):
        found = [lines for key, lines in entries.items() if key.split()[0] == topic]
        if not found:
            close = suggest(topic, [key.split()[0] for key in entries])
            return f"No command {topic}." + (f" Did you mean {close}?" if close else "")
        return "\n" + "\n".join(line for lines in found for line in lines)
    if topic not in topics:
        return f"No help topic {topic}. Topics: {', '.join(name for name in topics)}, all."
    lines = [""]
    for command in topics[topic]:
        lines.extend(_lines_for(entries, command))
    return "\n".join(lines)


def _lines_for(entries, command):
    found = [lines for key, lines in entries.items() if key == command or key.split()[0] == command]
    return [line for lines in found for line in lines]


# ----- did you mean ----------------------------------------------------------

def suggest(command, known):
    """What a mistyped command most likely meant, as text, or None: the
    commands it starts ("/rel" -> "/relationships or /reload", up to three),
    else the closest spelling ("/scnee" -> "/scene")."""
    command = command.lower()
    known = sorted(set(known))
    starts = [k for k in known if k.startswith(command)]
    if 1 <= len(starts) <= 3:
        return " or ".join(starts)
    close = difflib.get_close_matches(command, known, n=1, cutoff=0.6)
    return close[0] if close else None
