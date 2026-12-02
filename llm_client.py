import logging

import ollama

logger = logging.getLogger("story_engine.llm")

MODEL = "qwen3.5:9b"
NUM_CTX = 16384
CHARACTER_THINKING = False   # startup default; toggle at runtime with /think
# Thinking tokens count toward num_predict, so thinking runs get this much
# extra room on top of the visible-length budget for the scene tier.
# qwen3.5:9b used all of a 2500-token allowance on one tense turn in testing.
THINKING_TOKEN_ALLOWANCE = 6000


def _chat(system_prompt, conversation_prompt, *, think, json_mode, temperature, num_predict, label):
    response = ollama.chat(
        model=MODEL,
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
    return response.message.content or ""


def generate_response(
    system_prompt: str,
    conversation_prompt: str,
    *,
    think: bool = CHARACTER_THINKING,
    num_predict: int = 800
) -> str:
    """Generate one character's story response.

    `num_predict` is the budget for visible text. When thinking is on, the
    thinking allowance is added so reasoning does not eat the reply.
    """
    return _chat(
        system_prompt, conversation_prompt,
        think=think,
        json_mode=False,
        temperature=0.85,
        num_predict=num_predict + (THINKING_TOKEN_ALLOWANCE if think else 0),
        label="character"
    )


def generate_router_response(system_prompt: str, conversation_prompt: str) -> str:
    """Generate a short routing decision."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.2, num_predict=250, label="router")


def generate_agency_response(system_prompt: str, conversation_prompt: str, *, num_predict: int = 400) -> str:
    """Detect or evaluate a proposal that other characters must decide on."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.1, num_predict=num_predict, label="agency")


def generate_scene_update(system_prompt: str, conversation_prompt: str) -> str:
    """Extract explicit scene-state changes as JSON."""
    return _chat(system_prompt, conversation_prompt, think=False, json_mode=True,
                 temperature=0.0, num_predict=400, label="scene")