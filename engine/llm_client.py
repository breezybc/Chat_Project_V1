import logging
import os

import ollama

logger = logging.getLogger("story_engine.llm")

# STORY_MODEL swaps the model for a whole run (for comparing models with the
# live scripts); the default is the one everything is measured against.
MODEL = os.environ.get("STORY_MODEL") or "qwen3.5:9b"
# An optional model for explicit intimate turns only (intimacy.py). Unset by
# default: on Dec 7 (dec7m) the stock model wrote them better than Heretic v2.
INTIMATE_MODEL = os.environ.get("STORY_INTIMATE_MODEL") or None
# 32k needs OLLAMA_FLASH_ATTENTION=1 and OLLAMA_KV_CACHE_TYPE=q8_0 set for
# Ollama to stay fast on an 8 GB GPU (measured Dec 6; see ROADMAP "Hardware").
NUM_CTX = 32768
CHARACTER_THINKING = False   # startup default; toggle at runtime with /think
# Thinking tokens count toward num_predict, so thinking runs get this much
# extra room on top of the visible-length budget for the scene tier.
# qwen3.5:9b used all of a 2500-token allowance on one tense turn in testing.
THINKING_TOKEN_ALLOWANCE = 6000


def installed_models():
    """The model names Ollama has installed (":latest" dropped)."""
    names = []
    for entry in ollama.list().models:
        name = entry.model or ""
        names.append(name[:-len(":latest")] if name.endswith(":latest") else name)
    return names


def resolve_model(name):
    """The installed model `name` means (exact, or with ":latest"), or None."""
    installed = installed_models()
    wanted = name[:-len(":latest")] if name.endswith(":latest") else name
    return next((model for model in installed if model.casefold() == wanted.casefold()), None)


def preload(model):
    """Load `model` now, at the context size every call uses (a different
    num_ctx makes Ollama reload it), so the next turn doesn't pay for the
    load. Ollama unloads the previous model when the GPU needs the room."""
    ollama.chat(model=model, messages=[], options={"num_ctx": NUM_CTX})


def set_model(model):
    """/model: every call from now on uses `model` (this run only)."""
    global MODEL
    MODEL = model


def set_intimate_model(model):
    """/model intimate: explicit turns use `model`; None sends them to MODEL."""
    global INTIMATE_MODEL
    INTIMATE_MODEL = model


def _chat(system_prompt, conversation_prompt, *, think, json_mode, temperature, num_predict, label, model=None):
    """One model call. Ollama aborts a reply stuck repeating one token ("token
    repeat limit reached", a 500): that call is tried once more a little
    warmer, then given up as "" (every caller already copes with an empty or
    unreadable reply) instead of ending the session. Seen Dec 14 on Heretic v2
    in a relationship call."""
    for attempt in range(2):
        try:
            return _chat_once(system_prompt, conversation_prompt, think=think, json_mode=json_mode,
                              temperature=temperature + 0.3 * attempt, num_predict=num_predict,
                              label=label, model=model)
        except ollama.ResponseError as error:
            if "repeat limit" not in str(error):
                raise
            logger.warning("%s output stuck repeating itself; %s", label,
                           "retrying" if attempt == 0 else "giving up on this call")
    return ""


def _chat_once(system_prompt, conversation_prompt, *, think, json_mode, temperature, num_predict, label, model=None):
    response = ollama.chat(
        model=model or MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": conversation_prompt}
        ],
        think=think,
        format="json" if json_mode else None,
        options={
            "temperature": temperature,
            "num_predict": num_predict,
            "num_ctx": NUM_CTX
        }
    )
    if getattr(response, "done_reason", None) == "length":
        logger.warning(
            "%s output hit a token limit (prompt=%s, output=%s)",
            label, response.prompt_eval_count, response.eval_count
        )
    prompt_tokens = getattr(response, "prompt_eval_count", None) or 0
    if prompt_tokens >= NUM_CTX * 0.9:
        # Past NUM_CTX, Ollama silently drops text from the front of the prompt.
        logger.warning(
            "%s prompt used %s of %s context tokens; older text may have been cut",
            label, prompt_tokens, NUM_CTX
        )
    return response.message.content or ""


def generate_response(
    system_prompt: str,
    conversation_prompt: str,
    *,
    think: bool = CHARACTER_THINKING,
    num_predict: int = 800,
    model: str | None = None,
) -> str:
    """Generate one character's story response.

    `num_predict` is the budget for visible text. When thinking is on, the
    thinking allowance is added so reasoning does not eat the reply. `model`
    overrides MODEL for this call (INTIMATE_MODEL for explicit turns).
    """
    return _chat(
        system_prompt, conversation_prompt,
        think=think,
        json_mode=False,
        temperature=0.85,
        num_predict=num_predict + (THINKING_TOKEN_ALLOWANCE if think else 0),
        label="character",
        model=model,
    )


def generate_router_response(system_prompt: str, conversation_prompt: str) -> str:
    """Read the latest moment for the turn router (who it speaks to, who it
    concerns, intensity, focus); Python picks the speaker from it. One call
    per batch, or one per pick with /think. Never uses thinking itself: a
    thinking JSON call took about 84 s in the Dec 6 runs."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.2, num_predict=400, label="router")


def generate_agency_response(system_prompt: str, conversation_prompt: str, *, num_predict: int = 400) -> str:
    """Detect or evaluate a proposal that other characters must decide on."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.1, num_predict=num_predict, label="agency")


def generate_card_edit_response(system_prompt: str, conversation_prompt: str) -> str:
    """Sort inbox notes into card fields, or propose /evolve card updates."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.2, num_predict=1200, label="card")


def generate_relationship_response(system_prompt: str, conversation_prompt: str) -> str:
    """Label what happened between people in a batch (relationships.py)."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.1, num_predict=500, label="relationships")


def generate_outcome_response(system_prompt: str, conversation_prompt: str) -> str:
    """Contest results and teamwork in the user's narration (relationships.py)."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.1, num_predict=300, label="outcomes")


def generate_memory_response(system_prompt: str, conversation_prompt: str) -> str:
    """Write down what a scene leaves behind, or merge old memories (memory.py)."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.1, num_predict=900, label="memory")


def generate_state_response(system_prompt: str, conversation_prompt: str) -> str:
    """The scene review at a scene's end: each character's aim, any start
    of a lasting change and (memory on) the feelings the scene leaves, with
    the words that show them (character_state.py). Python checks the quotes."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.1, num_predict=800, label="state")


def generate_time_skip_response(system_prompt: str, conversation_prompt: str) -> str:
    """Where the people Python can't place are after a time skip, and who is
    up to something (time_skip.py). Python checks every answer."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.2, num_predict=600, label="time_skip")


def generate_scene_update(system_prompt: str, conversation_prompt: str) -> str:
    """List the scene events one message narrates, as JSON; Python decides
    who they concern (scene_manager.py). Each event quotes its words, so the
    budget is a little larger than the old updates list needed."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.0, num_predict=500, label="scene")