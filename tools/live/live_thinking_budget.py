"""Thinking budgets on one model: 12 Pitch Rivals turns at /length high (Dec 14).

    python tools/live/live_thinking_budget.py MODE [--turns N] [--work DIR]

MODE is one of:
  off        thinking off
  think1500  thinking on, 1,500-token thinking allowance
  think2500  thinking on, 2,500-token allowance
  think6000  thinking on, the engine's default 6,000
  plan       thinking off; a short plan call first (about 150 tokens, no
             thinking), then the reply with the plan added to its prompt

Prints the transcript, then per-turn wall time, character-call times, how
many thinking replies ran out of budget (and fell back to a no-thinking
retry), and the guard events (echo, secret, control, cleanup). The model
comes from STORY_MODEL.
"""

import sys
import time
from collections import Counter

from live_setup import fresh_story, option

import conversation as conversation_module  # noqa: E402
import llm_client  # noqa: E402
from conversation import Conversation  # noqa: E402

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from live_long_play import TURNS as LONG_PLAY  # noqa: E402

MODE = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "off"
TURN_COUNT = int(option("turns", 12))
PLAN_TOKENS = 150
PLAN_ASK = (
    "\n\nBefore writing, plan this turn. In two or three short sentences, say what "
    "{who} wants in this moment, what they will do or say in answer to the latest "
    "message, and anything they must not reveal or decide for someone else. "
    "Write only the plan, no story text."
)
PLAN_USE = ("\n\nYOUR PLAN FOR THIS TURN (private, never quote it):\n{plan}\n"
            "Write the turn now, following the plan.")

calls = []          # (label, think, seconds, hit_limit)
_orig_chat = llm_client._chat


def timed_chat(*args, **kwargs):
    start = time.perf_counter()
    result = _orig_chat(*args, **kwargs)
    calls.append((kwargs.get("label"), kwargs.get("think"), time.perf_counter() - start))
    return result


llm_client._chat = timed_chat

_orig_generate = conversation_module.generate_response
plans = []


def plan_first(system_prompt, prompt, *, think=False, num_predict=800, model=None):
    who = "the character"
    marker = prompt.rfind("Write ")
    if marker != -1:
        who = prompt[marker + 6:].split("'s next turn")[0].split(" next turn")[0][:40] or who
    start = time.perf_counter()
    plan = llm_client._chat(system_prompt, prompt + PLAN_ASK.format(who=who), think=False,
                            json_mode=False, temperature=0.5, num_predict=PLAN_TOKENS,
                            label="plan", model=model).strip()
    plans.append((who, plan, time.perf_counter() - start))
    routed = {"model": model} if model else {}
    return _orig_generate(system_prompt, prompt + PLAN_USE.format(plan=plan),
                          think=False, num_predict=num_predict, **routed)


guards = Counter()
fallbacks = 0


def on_event(event):
    global fallbacks
    kind = event["type"]
    if kind == "message":
        print(f"\n{event['speaker']}:")
        for segment in event["segments"]:
            print(f"*{segment['text']}*" if segment["type"] == "narration" else segment["text"])
    elif kind in ("echo", "secret", "control", "cleanup", "absent", "mixup", "overused"):
        guards[kind] += 1
    elif kind == "notice" and "ran out of tokens while thinking" in event.get("text", ""):
        fallbacks += 1


if MODE.startswith("think"):
    llm_client.THINKING_TOKEN_ALLOWANCE = int(MODE[len("think"):])
if MODE == "plan":
    conversation_module.generate_response = plan_first

store, thread_id, pack, work = fresh_story()
conversation = Conversation(store, thread_id, on_event=on_event)
conversation.set_thinking(MODE.startswith("think"))
conversation.set_length_mode("high")
print(f"model {llm_client.MODEL} | mode {MODE} | allowance "
      f"{llm_client.THINKING_TOKEN_ALLOWANCE if MODE.startswith('think') else '-'}")

rows = []
total_start = time.perf_counter()
for number, text in enumerate(LONG_PLAY[:TURN_COUNT], 1):
    print(f"\n>>> [{number}] {text}")
    before, fell = len(calls), fallbacks
    start = time.perf_counter()
    if text == "/continue":
        conversation.continue_conversation()
    else:
        conversation.user_message(text)
    rows.append((number, time.perf_counter() - start, calls[before:], fallbacks - fell))
wall = time.perf_counter() - total_start

print("\n\n======== timing")
for number, seconds, turn_calls, fell in rows:
    chars = [c for c in turn_calls if c[0] == "character"]
    print(f"turn {number:>2}: {seconds:6.1f}s | replies " +
          ", ".join(f"{c[2]:.0f}s{'T' if c[1] else ''}" for c in chars) +
          (f" | {fell} ran out" if fell else ""))
thinking = [c for c in calls if c[0] == "character" and c[1]]
plain = [c for c in calls if c[0] == "character" and not c[1]]
print(f"\nmode {MODE}: {wall:.0f}s for {TURN_COUNT} turns, {wall / TURN_COUNT:.1f}s a turn")
if thinking:
    print(f"thinking replies: {len(thinking)}, mean {sum(c[2] for c in thinking) / len(thinking):.1f}s, "
          f"ran out {fallbacks} ({fallbacks / len(thinking):.0%})")
if plain:
    print(f"no-thinking replies: {len(plain)}, mean {sum(c[2] for c in plain) / len(plain):.1f}s")
if plans:
    print(f"plans: {len(plans)}, mean {sum(p[2] for p in plans) / len(plans):.1f}s")
    for who, plan, _ in plans[:6]:
        print(f"  [{who}] {plan[:240]}")
print(f"guards: {dict(guards)}")
print(f"[work folder: {work}]")
