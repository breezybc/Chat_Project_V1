"""Response-length tiers: how long each turn may be, by intensity and focus.

The router rates each moment (unless the user forces a tier with /length);
build_profile turns that into the instruction, token budget and trim limits
for one turn."""

from story_pack import INTENSITY_LEVELS

# Response-length tiers. The router rates each batch's intensity (unless the
# user forces a tier with /length), and the tier controls the instruction
# given to the character, the visible-token budget, the hard trim applied
# afterwards, and how many characters may respond in one batch.
LENGTH_PROFILES = {
    "low": {
        "label": "BRIEF",
        "guidance": (
            "This is everyday dialogue or scene progression. Keep it to a single "
            "beat. You may still make a decision or take a small action that "
            "moves the story, in a sentence or two."
        ),
        "narration_beats": 1,
        "narration_sentences": 1,
        "dialogue_sentences": 2,
        "num_predict": 150,
        "max_speakers": 2,
    },
    "medium": {
        "label": "STANDARD",
        "guidance": (
            "Something notable is happening: a disagreement, new information, "
            "or a decision. Respond to it directly, but stay focused on one "
            "clear point."
        ),
        "narration_beats": 2,
        "narration_sentences": 1,
        "dialogue_sentences": 3,
        "num_predict": 260,
        "max_speakers": 3,
    },
    "high": {
        "label": "EXTENDED",
        "guidance": (
            "This is a pivotal moment: a confrontation, revelation, emotional "
            "turning point, or danger. You may write up to two short "
            "paragraphs and give the moment weight, but do not resolve the "
            "whole situation in one turn."
        ),
        "narration_beats": 3,
        "narration_sentences": 2,
        "dialogue_sentences": 6,
        "num_predict": 500,
        "max_speakers": 3,
    },
}

# When the router rates a moment as physical ("action"), narration takes over
# from speech. These values replace the matching tier's.
ACTION_PROFILES = {
    "low": {
        "label": "BRIEF ACTION",
        "guidance": (
            "A small physical moment. Show it through one or two quick, concrete "
            "actions. Speech, if any, is a word or a short line."
        ),
        "narration_beats": 2,
        "narration_sentences": 1,
        "dialogue_sentences": 1,
        "num_predict": 180,
    },
    "medium": {
        "label": "STANDARD ACTION",
        "guidance": (
            "Physical action is driving this moment. Show movement and contact "
            "clearly and concretely, with only short bursts of speech."
        ),
        "narration_beats": 3,
        "narration_sentences": 2,
        "dialogue_sentences": 2,
        "num_predict": 330,
    },
    "high": {
        "label": "EXTENDED ACTION",
        "guidance": (
            "A major physical event: danger, a fight, a chase, an accident. "
            "Narrate it vividly and concretely: movement, contact, sound and "
            "consequence. Keep speech to short, urgent lines. Do not resolve the "
            "whole situation in one turn."
        ),
        "narration_beats": 4,
        "narration_sentences": 3,
        "dialogue_sentences": 2,
        "num_predict": 600,
    },
}

# An intimate moment (focus "intimate", intimacy.py) with an explicit or fade
# mode: room to carry it, and none of EXTENDED's "do not resolve the whole
# situation", which live (Dec 7 dec7j) helped turn these moments into fights.
# A closed moment uses the ordinary profiles instead.
INTIMATE_PROFILES = {
    "low": {
        "label": "BRIEF INTIMATE",
        "guidance": "A short intimate moment. Show it through one or two concrete beats of what they do and feel.",
        "narration_beats": 2,
        "narration_sentences": 2,
        "dialogue_sentences": 2,
        "num_predict": 260,
    },
    "medium": {
        "label": "INTIMATE",
        "guidance": "An intimate moment between people who both want it. Carry it by what they do and feel.",
        "narration_beats": 3,
        "narration_sentences": 3,
        "dialogue_sentences": 3,
        "num_predict": 500,
    },
    "high": {
        "label": "EXTENDED INTIMATE",
        "guidance": ("An intimate moment between people who both want it. Give it room: up to three short "
                     "paragraphs, carried by what they do and feel."),
        "narration_beats": 4,
        "narration_sentences": 3,
        "dialogue_sentences": 4,
        "num_predict": 700,
    },
}

# A character's explicit or fade moment with thinking on (Eric, Dec 10),
# written without the model's own thinking (conversation.py):
# about 200 words, carried by what they do and feel. The narration limits are
# loose because the model may write it as a few long beats or many short ones;
# trim_segments holds the whole to "word_limit". "words" replaces the prompt's
# "at most" lines with a target (prompts.build_length_block).
DETAILED_INTIMATE = {
    "label": "DETAILED INTIMATE",
    "guidance": ("An intimate moment between people who both want it, shown closely and unhurried: what "
                 "they do and where they touch, what the body feels, and what they want or feel as it happens."),
    "narration_beats": 8,
    "narration_sentences": 10,
    "dialogue_sentences": 4,
    "num_predict": 700,
    "words": 200,
    "word_limit": 260,
}

NARRATOR_GUIDANCE = {
    "low": "Narrate a quick transition or small change in the scene. Keep it short.",
    "medium": "Narrate a transition, the passing of time, a change in the surroundings, or an event that moves the story.",
    "high": "Narrate a significant event or change. Give it weight and vivid detail, but do not resolve the whole situation.",
}

LENGTH_MODES = ("auto",) + INTENSITY_LEVELS


def build_profile(tier, focus, narrator=False, detailed=False):
    """The length profile for one turn: the intensity tier, adjusted for an
    action-focused or intimate moment and for the narrator (who writes no
    dialogue). `detailed` (thinking is on) gives a character's intimate
    moment the longer DETAILED_INTIMATE."""
    profile = dict(LENGTH_PROFILES[tier])
    if focus == "action":
        profile.update(ACTION_PROFILES[tier])
    if focus == "intimate":
        profile.update(DETAILED_INTIMATE if detailed and not narrator else INTIMATE_PROFILES[tier])
    if narrator:
        profile.update(
            label=f"{profile['label']} NARRATION",
            guidance=profile["guidance"] if focus == "intimate" else NARRATOR_GUIDANCE[tier],
            narration_beats=max(2, profile["narration_beats"]),
            narration_sentences=max(2, profile["narration_sentences"]),
            dialogue_sentences=0,
        )
    return profile
