"""Someone invited to make a choice of their own (Eric, Dec 10).

The user's narration hands a character the decision ("*Bonnie decides*",
"*Maddie looks at the menu and chooses what to eat*", "*I let Maddie
pick*"), or someone asks them for their pick out loud ("Maddie, what do
you want to order?", "What are you getting?"). That character answers
next, and initiative runs: they make a concrete choice of their own, from
the scene and from what they want (prompts.build_turn_prompt, `choice`).

Python decides who was invited; the model only makes the choice. When the
user's words already say what was chosen ("*Maddie decides to order the
tacos*", "*Bonnie picks up her bag*"), nobody was invited: the choice is
made, or it isn't a choice at all.
"""

import re

from text_utils import split_sentences

# After a name, a few words, then a verb of choosing; nothing that says
# what was chosen after it: the end of the clause, a question word, or
# "something", "for herself", "between".
_CHOOSE = (
    r"(?:decides?|decided|deciding|chooses?|chose|choosing|makes?\s+up\s+(?:her|his|their)\s+mind|"
    r"settles?\s+on\s+(?:what|which|something)|weighs?\s+(?:her|his|their)\s+options|"
    r"picks?(?=\s+(?:what|which|where|something|one|between|for\s+(?:herself|himself|themselves))\b)|"
    r"picks?(?=\s*(?:[.,;!?]|$)))"
)
_OPEN_AFTER = re.compile(
    r"^\s*(?:$|[.,;!?)—-]|(?:what|which|where|when|how|whether|if|something|anything|one|between|"
    r"for\s+(?:herself|himself|themselves)|on\s+(?:her|his|their)\s+own|for\s+(?:her|him|them)|"
    r"(?:the|her|his|their)\s+(?:order|pick|plan|next\s+move))\b)",
    re.IGNORECASE,
)
# "I let Maddie choose", "Eric leaves it up to Bonnie", "hands the choice to Maddie".
_LET = (r"\b(?:lets?|letting|let|asks?|asking|asked|tells?|telling|told|wants?|wanted|invites?|invited)\s+{name}\s+"
        r"(?:to\s+)?(?:decide|choose|pick|make\s+the\s+call)\b")
_LEAVE = (r"\b(?:leaves?|leaving|left|hands?|handing|handed|gives?|giving|gave)\s+(?:it|the\s+(?:choice|decision|call|"
          r"menu|pick))\s+(?:up\s+)?to\s+{name}\b")

# "What do you two want?": everyone asked gets to choose (live, dec10k:
# only Bonnie, who answered first, was asked).
EVERYONE = "*"
_PLURAL = re.compile(r"\byou\s+(?:two|three|guys|all|both)\b|\bboth\s+of\s+you\b|\by'?all\b", re.IGNORECASE)

# Said out loud: a question that asks the listener for their own pick.
_ASKS = re.compile(
    r"\bwhat\s+(?:do|would|will|did)\s+you(?:\s+(?:two|guys|all|both))?\s+(?:want|like|feel\s+like|wanna|fancy)\b"
    r"(?!\s+(?:from|with|me|us|him|her|them)\b)"
    r"|\bwhat(?:'re|\s+are)\s+you(?:\s+(?:two|guys|all|both))?\s+(?:getting|having|ordering|drinking|eating|"
    r"picking|choosing|in\s+the\s+mood\s+for|going\s+(?:to|for)|gonna)\b"
    r"|\bwhat(?:'ll|\s+will)\s+it\s+be\b"
    r"|\bwhat(?:'s|\s+is)\s+(?:it\s+(?:going\s+to|gonna)\s+be|your\s+(?:pick|call|choice|order|poison))\b"
    r"|\b(?:which(?:\s+one)?|what\s+one)\s+(?:do|would|will)\s+you\s+(?:want|pick|choose|prefer|rather|go\s+for)\b"
    r"|\bwhat\s+(?:should|do|shall)\s+we\s+(?:do|get|order|eat|have|watch|play)\b"
    r"|\b(?:your|ur)\s+(?:call|choice|pick)\b"
    r"|\byou\s+(?:choose|decide|pick)\b"
    r"|\b(?:it'?s\s+)?up\s+to\s+you\b",
    re.IGNORECASE,
)


def _labels(names):
    """[(label, name)], longest first: names, first names and aliases."""
    found = []
    for name, aliases in names.items():
        for label in {name, name.split()[0], *(aliases or [])}:
            if label:
                found.append((label, name))
    return sorted(found, key=lambda pair: -len(pair[0]))


def in_narration(text, names):
    """[(name, sentence)]: the characters `text` (narration) hands a choice."""
    found = []
    for sentence in split_sentences(text):
        for label, name in _labels(names):
            if any(name == seen for seen, _ in found):
                continue
            quoted = re.escape(label)
            if re.search(_LET.format(name=quoted), sentence, re.IGNORECASE) \
                    or re.search(_LEAVE.format(name=quoted), sentence, re.IGNORECASE):
                found.append((name, sentence))
                continue
            # The name as the subject, then up to eight words, then the verb.
            for match in re.finditer(rf"\b{quoted}\b((?:\s+[\w'’,-]+){{0,8}}?)\s+{_CHOOSE}", sentence,
                                     re.IGNORECASE):
                between = match.group(1)
                if any(re.search(rf"\b{re.escape(other)}\b", between) for other, _ in _labels(names)):
                    continue    # "Bonnie watches Maddie choose": Maddie's choice
                if re.search(r"\b(?:to|for|with|at|from|asks?|tells?|lets?|watch\w*|while|as)\s*$", between,
                             re.IGNORECASE):
                    continue    # "asks Maddie to decide" is handled by speech; "watches Maddie choose" isn't hers
                if _OPEN_AFTER.match(sentence[match.end():]):
                    found.append((name, sentence))
                    break
    return found


def in_speech(text, names):
    """[(name or None, sentence)]: questions in `text` (one dialogue
    segment) asking someone for their own pick. The name is whoever the
    sentence addresses by name ("Maddie, what do you want?"), or None when
    it names nobody (then whoever answers is the one asked)."""
    found = []
    for sentence in split_sentences(text):
        if not _ASKS.search(sentence):
            continue
        named = EVERYONE if _PLURAL.search(sentence) else None
        for label, name in _labels(names):
            quoted = re.escape(label)
            if named is None and re.search(rf"(?:^|[\"“\s]){quoted}\s*[,!?]|,\s*{quoted}\b", sentence):
                named = name
                break
        found.append((named, sentence))
    return found


def invitations(entries, names):
    """[(name or None, quote, index)]: who `entries` (history entries, the
    user's message first) invite to choose, where (the entry's index), in
    order. `names` is {name: aliases} for the characters who can be invited.
    A speaker can't invite themselves."""
    found = []
    for index, entry in enumerate(entries):
        others = {name: aliases for name, aliases in names.items() if name != entry.get("speaker")}
        for segment in entry.get("segments") or []:
            text = str(segment.get("text") or "")
            if segment.get("type") == "narration":
                if entry.get("message_type") != "user":
                    continue    # a character's own narration doesn't hand out choices
                found += [(name, sentence, index) for name, sentence in in_narration(text, others)]
            else:
                found += [(name, sentence, index) for name, sentence in in_speech(text, others)]
    return found


def open_invitation(entries, names, speakers_after):
    """The invitation still waiting for an answer, (name, quote, answered),
    or None: the latest one whose invitee hasn't spoken since
    (`speakers_after(index)` gives who spoke after entry `index`;
    `answered` is them). The name is None when the question named nobody:
    open until any character other than the asker speaks; EVERYONE for "you
    two": open for each character who hasn't answered yet."""
    for name, quote, index in reversed(invitations(entries, names)):
        after = speakers_after(index)
        asker = entries[index].get("speaker")
        others = [speaker for speaker in after if speaker in names and speaker != asker]
        if name is None:
            if not others:
                return None, quote, after
            continue
        if name == EVERYONE:
            if any(person not in after and person != asker for person in names):
                return EVERYONE, quote, after
            continue
        if name not in after:
            return name, quote, after
    return None


# A concrete pick in a reply (error 93): said ("I'm getting the mimosa",
# "I'll take the scallop tartare", "Let's hit the library", "Tart.") or shown
# ("*pointing to a spicy chicken sandwich*", "*orders the fish*").
_PICK_SAID = re.compile(
    r"\bI(?:'ll|\s+will|'m|\s+am|'d|\s+would)?\s+(?:just\s+|probably\s+|definitely\s+)?"
    r"(?:have|having|take|taking|get|getting|go(?:ing)?\s+(?:with|for)|order|ordering|want|pick|picking|"
    r"choose|choosing|vote(?:\s+for)?|grab|grabbing|like|love|rather|be\s+(?:at|in|heading)|"
    r"stick(?:ing)?\s+with|keep(?:ing)?|"
    r"head(?:ing)?\s+(?:to|for|back)|(?:am\s+)?thinking|(?:am\s+)?feeling|craving|in\s+the\s+mood\s+for|"
    r"down\s+for|settle\s+for|split)\b"
    r"|\b(?:let'?s|we\s+should|we(?:'re|\s+are)\s+(?:going|getting|doing|heading)|we\s+could|how\s+about|"
    r"what\s+about|why\s+don'?t\s+we|give\s+me|gimme|make\s+it|put\s+me\s+down\s+for|count\s+me\s+in\s+for)\b"
    r"|\b(?:it\s+is|it'?s|for\s+me|sounds\s+(?:good|great|perfect|right|fine))\s*[.!]",
    re.IGNORECASE,
)
# A short line of its own names the pick ("Tart.", "Back right.", "The beach!"),
# unless it's a whole sentence about something else ("It's actually good.",
# "I'm so full.": live, dec10t_choice, after "I'm sticking with the salmon").
_SHORT_PICK = re.compile(r"^\W*(?:the\s+)?[\w'’-]+(?:\s+[\w'’-]+){0,3}\s*[.!]\s*$", re.IGNORECASE)
_NOT_SHORT_PICK = re.compile(
    r"^\W*(?:i'?m|it'?s|that'?s|you'?re|he'?s|she'?s|we'?re|they'?re|there'?s|"
    r"i|it|that|this|you|he|she|we|they|there|so|too|very|just)\b",
    re.IGNORECASE,
)
_PICK_SHOWN = re.compile(
    r"\b(?:orders?|ordered|ordering|point(?:s|ed|ing)\s+(?:\w+\s+)?(?:at|to)|taps?\s+(?:\w+\s+)?(?:on\s+)?the|"
    r"jab(?:s|bed|bing)\s+(?:\w+\s+)?(?:at|to)|picks?|picked|picking|chooses?|chose|choosing|"
    r"settles?\s+on|settled\s+on|decides?\s+on|decided\s+on|circles?|circled|slides?\s+into|slid\s+into|"
    r"claims?|claimed|drops?\s+into|dropped\s+into|takes?\s+the\s+(?:front|back|middle|passenger|driver|wheel)|"
    # Into a seat (live, dec10t_car_hotel: "*Maddie flops into the middle seat*").
    r"(?:flops?|flopped|plops?|plopped|climbs?|climbed|hops?|hopped|sinks?|sank|squeezes?|squeezed|"
    r"settles?|settled|tumbles?|tumbled|piles?|piled)\s+(?:down\s+|back\s+)?(?:into|onto|in)\s+(?:the\s+)?"
    r"(?:\w+\s+)?(?:seat|front|back|middle|passenger\s+side|shotgun)|calls?\s+shotgun|called\s+shotgun)\b",
    re.IGNORECASE,
)
# Said lines that sound like a pick but give it back: "You pick.", "Whatever you want."
_NOT_A_PICK = re.compile(
    r"^\W*(?:you\s+(?:pick|choose|decide)|whatever|i\s+don'?t\s+care|up\s+to\s+you|no\s+idea|nothing|"
    r"don'?t|do\s+not|who\s+cares|fine|sure|okay|ok|yes|yeah|no|nope|maybe|please|really|seriously|"
    r"what|why|come\s+on)\b",
    re.IGNORECASE,
)

# A question asking for a plan, not an order or a seat ("What do you two
# want to do after this?"): only a plan answers it (live, dec10t_choice:
# "I'm sticking with the salmon" was counted as Bonnie's plan).
_ASKS_PLAN = re.compile(
    r"\b(?:want|wanna|like|feel\s+like)\s+(?:to\s+)?do\b|\b(?:should|shall|could|do)\s+we\s+do\b"
    r"|\bwhat(?:'s|\s+is|\s+are)\s+(?:the|your|our)\s+plans?\b"
    r"|\b(?:after|once)\s+(?:this|that|dinner|lunch|brunch|breakfast|practice|class|the\s+game|we\s+eat)\b"
    r"|\btonight\b|\blater\b|\bthis\s+weekend\b",
    re.IGNORECASE,
)
# A plan said: where to go or what to do ("Let's hit the beach", "I'm
# heading home", "I want to catch the late movie", "We should get drinks").
_PLAN_SAID = re.compile(
    r"\b(?:let'?s|we\s+should|we\s+could|how\s+about|what\s+about|why\s+don'?t\s+we|"
    r"we(?:'re|\s+are)\s+(?:going|heading|doing|hitting)|count\s+me\s+in\s+for)\b"
    r"|\bI(?:'m|\s+am)\s+(?:just\s+|probably\s+|definitely\s+|totally\s+)?(?:going|gonna|heading|hitting|"
    r"down\s+for|in\s+the\s+mood\s+for)\b"
    r"|\bI(?:'ll|\s+will|'d|\s+would)\s+(?:just\s+|probably\s+|definitely\s+)?(?:go|head|hit|crash|be\s+(?:at|in)|"
    r"rather|love\s+to|like\s+to|vote\s+for)\b"
    r"|\bI\s+(?:just\s+|really\s+)?(?:want|wanna|vote|need)\s+(?:to\s+|for\s+)?(?:go|head|hit|grab|get|see|watch|play|"
    r"check|walk|swing|stop|crash|sleep|study|dance|swim|drive|catch|do)\b"
    r"|\bhead(?:ing)?\s+(?:to|for|back|home|out)\b|\bgo(?:ing)?\s+(?:to|for|back|home|out)\b",
    re.IGNORECASE,
)
# Plan narration: setting off somewhere ("*grabs her keys and heads for the door*").
_PLAN_SHOWN = re.compile(
    r"\b(?:heads?|headed|heading)\s+(?:for|to|toward|towards|out)\b|\b(?:grabs?|grabbed)\s+(?:her|his|their)\s+"
    r"(?:keys|bag|jacket|coat)\b",
    re.IGNORECASE,
)


def asks_plan(question):
    """Whether `question` (an invitation's words) asks for a plan rather
    than an order or a seat: "what do you two want to do after this?"."""
    return bool(question and _ASKS_PLAN.search(question))


def has_pick(segments, question=None):
    """Whether a reply makes a concrete pick (error 93): a line that says
    one, or narration that shows one. A short line of its own ("Tart.")
    counts unless it hands the choice back ("You pick.", "Whatever.") or is
    a sentence about something else ("It's actually good."). When
    `question` (the invitation's words) asks for a plan, only a plan
    counts: an order ("I'm sticking with the salmon") doesn't answer "what
    do you want to do after this?", but "Beach." still does.
    Python only, no call: the regeneration is what costs one."""
    plan = asks_plan(question)
    said, shown = (_PLAN_SAID, _PLAN_SHOWN) if plan else (_PICK_SAID, _PICK_SHOWN)
    for segment in segments or []:
        text = str(segment.get("text") or "")
        if segment.get("type") == "narration":
            if shown.search(text):
                return True
            continue
        for sentence in split_sentences(text):
            bare = sentence.strip().strip('"“”').strip()
            if not bare or _NOT_A_PICK.match(bare):
                continue
            if said.search(bare):
                return True
            if _SHORT_PICK.match(bare) and not _NOT_SHORT_PICK.match(bare) \
                    and not (plan and re.search(r"\b(?:stick\w*|keep\w*|still)\b", bare, re.IGNORECASE)):
                return True
    return False


def asked(invite, speaker):
    """Whether open_invitation's `invite` asks `speaker` to choose now."""
    if not invite:
        return False
    name, _, answered = invite
    if name == EVERYONE:
        return speaker not in answered
    return name in (None, speaker)
