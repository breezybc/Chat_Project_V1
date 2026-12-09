"""Keep every prompt inside the model's context window (Phase 4.1).

Before this, the whole conversation went into every prompt; past NUM_CTX
tokens Ollama silently drops text from the front, losing the instructions or
the start of the story. Now each prompt gets only the most recent messages
that fit a token budget, word for word, oldest dropped first.

Token counts are estimated from characters (CHARS_PER_TOKEN), on the safe
side for English prose. llm_client.py also warns when the real count Ollama
reports comes close to the limit.

Older story reaches characters through memories (memory.py, Phase 4.3), so
the character window only has to hold the current scene: memories are
written at least every memory.EVERY_MESSAGES messages, and the window keeps
about 15 messages of ordinary length, so nothing falls out of it before it
has been remembered.
"""

import logging

from llm_client import NUM_CTX, THINKING_TOKEN_ALLOWANCE
from text_utils import render_entry, render_messages

logger = logging.getLogger("story_engine.context")

CHARS_PER_TOKEN = 3.5
# Most transcript a character prompt gets, even when more would fit: about
# 30 ordinary messages, so a long scene stays word for word in view.
CHARACTER_TRANSCRIPT_TOKENS = 8000
# The router only picks the next speaker; recent lines are enough.
ROUTER_TRANSCRIPT_TOKENS = 2500
# Always keep at least this many messages, even past the budget.
MIN_MESSAGES = 4
# Headroom for estimation error and the chat template.
SAFETY_TOKENS = 600
# Warn when a prompt is estimated above this share of the window.
WARN_SHARE = 0.9


def estimate_tokens(text):
    return int(len(text) / CHARS_PER_TOKEN) + 1


def recent_window(history, budget_tokens, min_messages=MIN_MESSAGES):
    """The newest messages that fit `budget_tokens`, oldest first, and how
    many older ones were left out."""
    kept, used = [], 0
    for entry in reversed(history):
        cost = estimate_tokens(render_entry(entry)) + 1
        if len(kept) >= min_messages and used + cost > budget_tokens:
            break
        kept.append(entry)
        used += cost
    kept.reverse()
    return kept, len(history) - len(kept)


def transcript(history, budget_tokens=None):
    """The story so far as prompt text. None means everything."""
    if budget_tokens is None:
        entries, omitted = history, 0
    else:
        entries, omitted = recent_window(history, budget_tokens)
    text = render_messages(entries)
    if omitted:
        text = (
            f"(The story began earlier: {omitted} earlier message"
            f"{'' if omitted == 1 else 's'} are not shown. The story notes and "
            "memories above cover the background.)\n\n" + text
        )
    return text


def output_tokens(num_predict, think):
    return num_predict + (THINKING_TOKEN_ALLOWANCE if think else 0)


def transcript_budget(fixed_text, reply_tokens, cap=CHARACTER_TRANSCRIPT_TOKENS):
    """Tokens left for the transcript once `fixed_text` (system prompt plus
    the rest of the turn prompt) and the reply are paid for."""
    room = NUM_CTX - estimate_tokens(fixed_text) - reply_tokens - SAFETY_TOKENS
    return max(0, min(cap, room))


def check_fits(label, prompt_text, reply_tokens):
    """Log a warning if a finished prompt is close to the context window."""
    needed = estimate_tokens(prompt_text) + reply_tokens
    if needed > NUM_CTX * WARN_SHARE:
        logger.warning(
            "%s prompt is near the context limit (about %s of %s tokens with the reply)",
            label, needed, NUM_CTX,
        )
        return False
    return True
