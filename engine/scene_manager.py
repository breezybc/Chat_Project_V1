"""Tracks where each character is and whether they take part.

Each message with narration goes through two steps (SCENE_TRACKING.md):

1. The model READS the message and lists the scene events it narrates
   (someone arrives somewhere, leaves, is shown here, goes quiet), naming
   people the way the message does: "Bonnie", "I", "we", "the two of them".
2. Python decides WHO each event concerns and whether it stands. Names,
   "I"/"we", pronouns and groups are checked against the cast and the scene
   as it was before the message; a new place must be named in the
   narration; the user character only moves by their own narration; frozen
   characters don't move.

Narration with nothing that could change the scene (no movement, place or
participation words, nobody unplaced named) costs no model call.

A character's own spoken exit moves them too, when the narration didn't
(Eric, Dec 8): "I'm heading out" (out of the scene), "I'm heading home",
"I'm off to the library", "I'm going to bed" (their own room in the
building, else out of the scene). Python reads it from their words
(presence.spoken_exit), not the model; not the user's, not on the phone.

A location of None means "not established". While the user's own location
is unknown, everyone is in that one unestablished scene. Once the user is
somewhere, a character with no location is NOT in the user's scene: they
can still be called by name, and they join when they answer, when the
narration shows them there, or when they arrive. The user's opening (their
first location) places only the people it names; nobody else comes along
(Eric, Dec 9).

Rooms (scene state version 3, perception.py): a location "Building / Room"
is a room, and two rooms of one building are different scenes; a building
alone ("Apartment") means the room is unknown. "rooms" holds door states
({"Apartment / Bedroom 1": {"door": "closed"}}), and a character listening
at a door has "listening" (the room). Python reads doors and eavesdropping
from the narration's own words (no model call), and the pack's places.json
(places.py) gives room names, aliases ("my room") and door defaults. A
snapshot from before version 3 has no "rooms" and keeps the old rule: one
place inside another is the same place.
"""

import copy
import json
import re

import car_seats
import perception
import presence as stage
from llm_client import generate_scene_update
from places import Places


PARTICIPATION_STATES = {"available", "unavailable", "silent"}
EVENT_KINDS = {"arrive", "leave", "present", "silent", "unavailable", "available"}

# Saved with every snapshot. Snapshots without it come from before Dec 7,
# when a missing location meant "with the user" (see restore()). Version 3
# (perception.py) adds "rooms"; a version 2 snapshot is kept as it is, with
# the whole building as one room.
SCENE_STATE_VERSION = 3

# Words in a location label that don't name the place ("The Rat", "Bonnie's
# Room"): matching one of them in the narration proves nothing.
_LABEL_FILLER = stage.FILLER

# A scene header that moves the clock on, not just the camera.
_TIME_SKIP = re.compile(
    r"\b(?:next|following)\s+(?:morning|day|evening|night|week|afternoon)\b"
    r"|\b(?:that|this)\s+(?:evening|night)\b"
    r"|\b(?:later|tomorrow)\b"
    r"|\b(?:hours|days|weeks)\s+later\b",
    re.IGNORECASE,
)

# Scene headers: "*Late afternoon at Cobb Stadium.*", "*Saturday, the home
# opener.*", "*After practice, the training room.*". A header's first
# sentence is only time phrases and place phrases, separated by commas; a
# clause ("*In the tunnel, Dana holds up her phone.*") makes it a beat, not
# a header. A weekday at the start of a header moves the clock on.
_WEEKDAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_DAYPART = r"(?:morning|afternoon|evening|night|midnight|noon|dawn|dusk|lunch(?:time)?|half-?time)"
# How many hours or days pass ("two days later", "10 days later"): the same
# counts text_utils.time_skip_days reads.
COUNT_WORDS = r"(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|a\s+couple\s+of|a\s+few|several|some|\d{1,3})"
_HEADER_TIME = re.compile(
    rf"^(?:(?:the|on|by|at|that|this|next|following|same|early|late|mid|later)\s+)*"
    rf"(?:{_WEEKDAY}(?:\s+{_DAYPART})?|{_DAYPART}|day|week|weekend|later|tomorrow|"
    rf"(?:{COUNT_WORDS}\s+)?(?:minutes?|hours?|days?|weeks?|months?)\s+later|"
    rf"(?:after|before)\s+(?:the\s+)?(?:practice|training|class|school|work|game|match|dinner|lunch|breakfast|shoot)|"
    rf"(?:first|second)\s+half)$",
    re.IGNORECASE,
)
_HEADER_SKIP = re.compile(rf"^(?:on\s+)?{_WEEKDAY}\b", re.IGNORECASE)
_HEADER_PLACE = re.compile(
    # "At the Rat" and "Back at the apartment" open a sentence too: the
    # preposition is any case, the place keeps its own ("The Rat").
    r"^(?i:(?:back\s+)?(?:at|in|inside|outside|by|near|on)\s+)?(?:(?:the|a|an)\s+)?"
    r"(?P<place>[A-Za-z][\w'&.-]*(?:\s+[\w'&.-]+){0,5})$"
)
_HEADER_VERBS = {
    "is", "are", "was", "were", "be", "been", "has", "have", "had", "will", "would",
    "can", "could", "does", "did", "gets", "got", "looks", "feels", "seems", "head",
    "heads", "goes", "go", "walks", "walk", "comes", "come", "sits", "stands",
}
_HEADER_LONE_PLACES = {"outside", "inside", "upstairs", "downstairs", "home", "elsewhere"}
# A place part that opens with where: "at the Rat", "back in Miami".
_HEADER_PREP = re.compile(r"^(?:back\s+)?(?:at|in|inside|outside|by|near|on)\s+", re.IGNORECASE)
# Openers that name no place: "In the meantime, ...", "At last, ...".
_HEADER_IDIOM = re.compile(
    r"^(?:in\s+(?:the\s+)?(?:meantime|end|distance|background|foreground|dark|darkness|silence|unison|"
    r"response|return|reply|turn|truth|fact|short|general|particular|theory|practice|time|seconds|minutes|"
    r"other\s+words|any\s+case|this\s+case|that\s+case|a\s+way|a\s+moment|an\s+instant|a\s+flash|"
    r"the\s+moment)"
    r"|at\s+(?:last|first|least|most|once|all|length|best|worst|times|any\s+rate|"
    r"the\s+(?:same\s+time|moment|time|end|start|beginning|break|whistle|final\s+whistle|kick-?off|buzzer|half))"
    r"|on\s+(?:cue|time|purpose|top|edge|second\s+thought|the\s+other\s+hand|the\s+way|the\s+whistle))\b",
    re.IGNORECASE,
)
# What a header's place part without "at"/"in" ends with: a place, or an
# event the story treats as one ("Saturday, the home opener."). Else it's
# a beat: "*The lights flicker.*" put Eric in a place called "Lights
# Flicker", away from everyone (found Dec 9).
_HEADER_NOUNS = {
    "room", "field", "pitch", "stadium", "bar", "pub", "club", "cafe", "café", "restaurant", "diner",
    "house", "apartment", "flat", "dorm", "suite", "hall", "hallway", "corridor", "lobby", "office", "gym",
    "kitchen", "porch", "yard", "backyard", "garden", "balcony", "roof", "rooftop", "deck", "patio",
    "tunnel", "bus", "car", "van", "hotel", "motel", "library", "classroom", "campus", "quad", "park",
    "street", "beach", "pool", "court", "track", "lot", "garage", "station", "airport", "plane", "train",
    "store", "shop", "mall", "market", "studio", "lounge", "bleachers", "stands", "sideline", "dugout",
    "clubhouse", "arena", "rink", "center", "centre", "complex", "facility", "building", "fence", "gate",
    "entrance", "home", "opener", "game", "match", "practice", "training", "session", "shoot",
    "scrimmage", "party", "dinner", "lunch", "breakfast", "banquet", "meeting", "class", "lecture",
    "presser", "conference", "interview", "ceremony", "night", "quiz", "trivia", "drills", "review",
    "tryouts", "camp", "trip",
}
# Header nouns that name something happening, not somewhere: with no time
# skip, "*The scrimmage.*" goes on where the user already is (live, dec10b:
# it made a place called "Scrimmage" at Cobb Stadium, and Malik, at the
# fence and not named in the header, dropped out of the scene).
_HEADER_EVENTS = {
    "opener", "game", "match", "practice", "training", "session", "shoot", "scrimmage", "drills", "drill",
    "review", "tryouts", "quiz", "trivia", "interview", "meeting", "presser", "warm-up", "warmup",
    "one-on-one", "rondo", "huddle",
}
_HEADER_SPLIT = re.compile(r"\s+(?=(?:at|in|inside|by|near)\s+(?:the\s+)?[A-Za-z])")
# A beat that opens with where it happens, from the user: "*In the tunnel,
# Dana Kim holds up her phone: ...*" (live, Dec 9: Bonnie had just headed
# for the tunnel, and the beat wasn't a header, so Eric stayed on the pitch
# and Bonnie missed the next nine turns). See _lead_place.
_LEAD_PLACE = re.compile(r"^(?:back\s+)?(?:in|at|inside)\s+[^,;:]{2,48}?(?=,\s*\S)", re.IGNORECASE)

# Spots inside a room. A "location" whose last part is one of these is a
# position within the scene, not a new scene, so it's ignored.
IN_ROOM_SPOTS = {
    "door", "doorway", "front door", "back door", "threshold", "window",
    "windowsill", "counter", "table", "desk", "chair", "sofa", "couch", "bed",
    "shelf", "bookshelf", "fireplace", "sink", "stove", "corner",
    # spots on a pitch (live, Dec 9: Maddie "steps out of the huddle" and
    # left the small-sided game she was playing in)
    "huddle", "line", "starting line", "start line", "touchline", "sideline", "byline", "goal line",
    "halfway line", "corner flag", "goal", "goalmouth", "net", "crossbar", "post", "box", "penalty box",
    "penalty spot", "spot", "center circle", "centre circle", "midfield", "wing", "flank", "bench", "cones",
    "mat", "filming mat", "fence",
}

# A "place" the model gives that means the scene of the message itself.
_HERE_WORDS = {
    "here", "there", "in", "inside", "the scene", "this scene", "current scene",
    "with me", "with us", "here with me", "same place", "the same place",
}

# Narration that might change the scene. Without one of these (or a known
# place, or someone unplaced being named), the model isn't asked at all.
_SCENE_CUES = re.compile(
    r"\b(?:"
    r"walk(?:s|ed|ing)?|head(?:s|ed|ing)?|go(?:es|ing)?|went|gone|enter(?:s|ed|ing)?|"
    r"arriv\w*|leav\w*|left|return\w*|com(?:e|es|ing)|came|step(?:s|ped|ping)?|"
    r"run(?:s|ning)?|ran|driv\w*|drove|rush\w*|storm\w*|hurr\w*|follow\w*|join\w*|"
    r"wander\w*|stroll\w*|jog\w*|march\w*|exit\w*|depart\w*|"
    r"(?:show|turn|pull)(?:s|ed)?\s+up|(?:get|gets|got)\s+(?:home|back|in|out|there|here)|"
    r"stay\w*|remain\w*|wait\w*|"
    r"(?:is|are|was|were)\s+(?:at|in|on|still|already|home|back|away|gone|outside|inside)|"
    r"home|away|outside|inside|upstairs|downstairs|across\s+town|elsewhere|meanwhile|"
    r"quiet|silent|silence|says\s+nothing|asleep|sleep\w*|out\s+cold|doz(?:e|es|ed|ing)|nap(?:s|ped|ping)?|busy|unavailable|offline|"
    r"door|slip\w*|sneak\w*|snuck|behind\s+(?:me|him|her|them)|"
    r"later|morning|afternoon|evening|tonight|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"kitchen|room|bar|cafe|café|office|gym|field|pitch|stadium|locker|hall|hallway|"
    r"lobby|street|park|house|apartment|flat|dorm|campus|class|classroom|library|"
    r"car|bus|store|shop|restaurant|hotel|lounge|studio|tunnel|court|track|beach|"
    r"pool|parking|fence|turf|sideline|bench"
    r")\b",
    re.IGNORECASE,
)
_PLACE_AFTER_PREP = re.compile(
    r"\b(?:at|in|into|inside|to|toward|towards|from|outside)\s+(?:the\s+)?[A-Z]"
)

# Words for who an event concerns, other than names.
_SELF = re.compile(r"\b(?:i|me|myself)\b", re.IGNORECASE)
_WE = re.compile(r"\b(?:we|us|ourselves)\b", re.IGNORECASE)
_EVERYONE = re.compile(
    r"\b(?:everyone|everybody|all\s+of\s+(?:us|them)|the\s+(?:whole\s+)?group|"
    r"the\s+others|the\s+rest)\b",
    re.IGNORECASE,
)
_OTHERS = re.compile(r"\b(?:else|others|the\s+rest)\b", re.IGNORECASE)
_PLURAL = re.compile(r"\b(?:they|them|both|pair|two|three)\b", re.IGNORECASE)
_HE = re.compile(r"\b(?:he|him)\b", re.IGNORECASE)
_SHE = re.compile(r"\b(?:she|her)\b", re.IGNORECASE)
_COUNT = {"two": 2, "both": 2, "pair": 2, "three": 3}

# Where a move went, read from the event's own words when the model gave no
# place: "walk into the kitchen", "drag him out to the parking lot". Only a
# noun after "the"/"a"/"my"... or a capitalised name counts, so "steps
# outside to take a call" gives nothing. An owner's room is kept whole
# ("into Bonnie's room", "to her room"), so the places file can say whose.
_DESTINATION = re.compile(
    # "turns to head for the tunnel" (live, Dec 9) and "sets off for the Rat"
    r"\b(?:into|onto|to|toward|towards|(?:head(?:s|ed|ing)?|make(?:s)?|made|making|off|bolt(?:s|ed|ing)?)\s+for)\s+"
    r"(?:(?:the|a|an|(my|his|her|their|our))\s+([a-z][\w'-]*(?:\s+[a-z][\w'-]*){0,2})"
    r"|([A-Z][\w-]*['’]s\s+(?:room|bedroom|place|house|apartment|flat|dorm)\b)"
    r"|([A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,2}))"
)
# The user's own move in first-person narration: "I step out onto the
# balcony", "I slip back into the kitchen". Not "toward" (rule 2).
_MY_MOVE = re.compile(
    r"\bI\s+(?:(?:quietly|slowly|quickly|finally|just|then)\s+)?"
    r"(?:step|walk|go|head|slip|duck|move|wander|retreat|escape|stroll|pad|get|come|hurry|stumble|limp|sneak)s?\s+"
    r"(?:(?:out|back|over|up|down|inside|outside|off|away|through)\s+){0,2}"
    r"(?P<to>(?:into|onto|to)\s+.+)",
    re.IGNORECASE,
)
# A place the model gives that is only a kind of dwelling: whose?
_BARE_DWELLING = re.compile(r"^(?:the\s+)?(?:apartment|flat|house|home|place|dorm|room|bedroom)$", re.IGNORECASE)
# Going home with no "to": "*I head home and crash.*" (live, dec8e: the move
# had no place, so Eric stayed at the party).
_HOME_MOVE = re.compile(
    r"\b(?:head|go|goes|went|walk|drive|ride|run|jog|bike|stumble|limp|get|gets|got|make|makes|made|"
    r"start|starts|set|sets)(?:s|ed|ing)?\s+(?:(?:back|off|straight|my|his|her|their)\s+)?(?:way\s+)?home\b",
    re.IGNORECASE,
)
_DWELLING = re.compile(r"\b(?:apartment|flat|house|home|dorm|condo|place|cabin|villa|suite|hotel)\b",
                       re.IGNORECASE)
_LED = re.compile(
    r"\b(?:lead|leads|draw|draws|pull|pulls|guide|guides|take|takes|tug|tugs|steer|steers|carry|carries|"
    # Following someone somewhere takes both there too (live, dec8e: "*I
    # follow Malik upstairs to his room*" put Eric in his own bedroom).
    r"follow|follows)\s+"
    r"(?P<who>her|him|them|[A-Z][\w-]*)\s+(?:back\s+)?(?:(?:up|down)stairs\s+|inside\s+|outside\s+)?"
    r"(?:toward|towards|to|into)\s+"
    r"(?:the|(?P<owner>my|his|her|their|[A-Z][\w-]*['’]s))\s+"
    r"(?P<room>bedroom|kitchen|bathroom|living\s+room|dining\s+room|study|den|room)\b"
)
_OWNER_PRONOUN = re.compile(r"^(his|her|their)\s+(.+)$", re.IGNORECASE)
_RIGHT_AFTER = re.compile(r"\s*(?:(?:back|over|up|down|out|off|away|upstairs|downstairs)\s+)?"
                          r"(?:into|onto|to|toward|towards)\b", re.IGNORECASE)
_OWNED_ROOM = re.compile(r"^(?:my|his|her|their|our)\s+(?:own\s+)?(?:room|bedroom)$", re.IGNORECASE)
# "his apartment", "her place": whose, for the places file (live, dec8e).
_OWNED_HOME = re.compile(r"^(?:my|his|her|their|our)\s+(?:own\s+)?(?:apartment|flat|house|place|dorm)$",
                         re.IGNORECASE)
_POSSESSIVE_PLACE = re.compile(r"[A-Za-z]['’]s\s+[A-Za-z]")
# sensible_place: the last word of a new place's name that makes it something
# else. An event ("Scrimmage", "Home Opener", "Volta shoot", "Trivia Night"):
# when, not where. A spot or a thing in a room ("Kitchen Exit", "Open Kitchen
# Door"): the person is still in the room.
_EVENT_HEADS = {
    "opener", "game", "match", "practice", "training", "session", "shoot", "scrimmage", "drills", "drill",
    "review", "tryouts", "tryout", "quiz", "trivia", "interview", "meeting", "presser", "warm-up", "warmup",
    "one-on-one", "rondo", "huddle", "party", "gala", "dinner", "lunch", "breakfast", "brunch", "night",
    "ceremony", "class", "lecture", "workout", "film", "screening", "shift", "rehearsal", "photoshoot",
    "small-sided game", "home opener", "film session",
}
_SPOT_HEADS = {
    "door", "doorway", "doorframe", "exit", "entrance", "threshold", "window", "table", "counter", "couch",
    "sofa", "chair", "stool", "bench", "wall", "corner", "fence", "railing", "sink", "fridge", "tv",
    "screen", "mirror", "shelf", "bed", "edge", "spot",
}
# Words a reading tags onto a place's name: "Balcony Overlooking (Biscayne Bay)".
_TAGGED_ON = {
    "overlooking", "facing", "near", "by", "with", "where", "that", "which", "toward", "towards", "behind",
    "beside", "next", "while", "and", "as", "for", "of", "on", "at", "in", "to", "from", "looking",
}
# A person by role, not a place: "over to the freshman", "back to the defender",
# "the guy filming".
_PERSON_NOUN = re.compile(
    r"^(?:(?:nervous|new|young|old|other|tall|first|same)[\w-]*\s+)*"
    r"(?:defender|midfielder|forward|striker|keeper|goalie|player|teammate|freshman|rookie|senior|junior|"
    r"captain|coach|trainer|intern|ref|referee|cameraman|camerawoman|camera\s+operator|operator|"
    r"photographer|reporter|scout|fan|student|guy|girl|woman|man|kid|stranger|bartender|waiter|waitress|"
    r"server|barista|concierge|clerk|receptionist|valet|driver|guard|bouncer|friend|roommate|neighbor|"
    r"neighbour|nurse|doctor|professor|manager|host|hostess)s?(?:\s+\w+ing)?$",
    re.IGNORECASE,
)
_DESTINATION_STOP = {
    "and", "to", "for", "with", "while", "as", "before", "after", "but", "then",
    "where", "so", "at", "of", "in", "on", "from", "until", "when", "because",
    "that", "which", "who", "his", "her", "their", "its", "my", "our",
    "without", "looking", "before", "past", "like", "just", "again",
}
# Rooms of a building: moving to one from "Apartment / Living Room" keeps
# the building ("Apartment / Kitchen").
_ROOMS = {
    "kitchen", "bedroom", "bathroom", "living room", "dining room", "hallway",
    "hall", "study", "balcony", "garage", "basement", "attic", "lobby",
}
# A "leave" that hasn't happened yet: heading for the door is still here.
_NOT_GONE = re.compile(
    # Error 80 (Eric, Dec 10): toward a door is still in the room, whatever
    # the door is like ("walks toward the open door", live, dec10f).
    r"\b(?:for|to|toward|towards)\s+(?:the|a|her|his|their|my)\s+(?:[a-z]+\s+){0,2}(?:door|doorway|exit|window)\b",
    re.IGNORECASE,
)
_GONE = re.compile(r"\b(?:out|through|leav\w*|left|gone|disappear\w*|behind)\b", re.IGNORECASE)
# A "leave" needs words of going ("leaves", "heads out", "slips upstairs").
# Live, dec9e: "*She grabs her gym bag from the counter and checks the
# zipper.*" was read as Maddie leaving Eric's kitchen. "Sneakers" isn't
# "sneaks" (live, dec10g: "slides off the stool and kicks her sneakers on"),
# and "leaving it balanced" leaves a stool, not the room (live, dec10j).
_DEPARTS = re.compile(
    r"\b(?:leav\w*(?!\s+(?:it|them|that|this|those|these)\b)|left(?!\s+(?:it|them|that|this|those|these)\b)|"
    r"exit\w*|depart\w*|gone|go(?:es|ing)?|went|head\w*|walk\w*|step\w*|slip\w*|"
    r"sneak(?!er)\w*|snuck|duck\w*|run(?:s|ning)?|ran|rush\w*|hurr\w*|storm\w*|stalk\w*|stride\w*|strode|"
    r"march\w*|wander\w*|stroll\w*|jog\w*|limp\w*|disappear\w*|vanish\w*|retreat\w*|driv\w*|drove|"
    r"climb\w*|bolt\w*|dash\w*|flee\w*|fled|follow\w*|mov(?:e|es|ed|ing)|pad\w*|trudg\w*|"
    # "take the elevator up to the suite" (live, dec10n: Bonnie and Maddie stayed at the desk)
    r"rid(?:e|es|ing)\s+(?:the\s+)?(?:elevator|lift|escalator)|rode\s+(?:the\s+)?(?:elevator|lift|escalator)|"
    r"(?:take|takes|took|taking)\s+the\s+(?:elevator|lift|stairs|escalator)|"
    r"out|off|away|outside|upstairs|downstairs|home|behind|through|into|onto)\b",
    re.IGNORECASE,
)
# Out of a group or a spot within the scene: still here (live, Dec 9: "*Maddie
# steps out of the huddle*" took her out of the game she was playing in).
# The user's narration showing someone in the scene: "Bonnie sits on Malik's
# bed", "Malik at his desk" (see _shown_with_user).
_SHOWN_HERE = (
    r"(?:\s+(?:is|was|'s|’s|are|were|has\s+been|stays?|still|already|now|just))*\s+"
    r"(?:sits?|sitting|sat|stands?|standing|stood|lies|lying|lay|leans?|leaning|waits?|waiting|perche[sd]|"
    r"perching|sprawl(?:s|ed|ing)?|curl(?:s|ed|ing)\s+up|kneels?|kneeling|on\s+(?:the|her|his|their|a)\b|"
    r"at\s+(?:the|her|his|their)\s+(?:desk|table|counter|island|bar|window|door))"
)
_SHOWN_AWAY = re.compile(
    # "the game film on the TV" is what's on, not them (live, dec10e)
    r"\b(?:texts?|texting|calls?|calling|phone|facetime|video|"
    r"(?<!film\s)(?<!game\s)(?<!show\s)(?<!movie\s)(?<!tape\s)(?<!footage\s)on\s+(?:the\s+)?(?:screen|tv)|photo|picture|"
    r"elsewhere|across\s+town|back\s+home|at\s+home|in\s+(?:her|his|their)\s+(?:dorm|apartment|room))\b",
    re.IGNORECASE,
)
# "comes back", "walks back", "returns", "rejoins": someone coming back to
# where the user is (_comes_back), and where to.
_COMES_BACK = (r"(?:\s+(?:\w+ly|then|also|just))?\s+(?P<verb>(?:comes?|came|gets?|got|walks?|walked|heads?|headed|"
               r"jogs?|jogged|runs?|ran|wanders?|wandered|strolls?|strolled|slips?|slipped|pads?|padded|drifts?|"
               r"drifted|hurries|hurried|flops?|flopped|drops?|dropped)\s+(?:right\s+|straight\s+)?back|"
               r"returns?|returned|rejoins?|rejoined)\b")
_BACK_TO = re.compile(r"\s*(?:(?:over|in|inside|out|down|up)\s+)?(?:(?:to|onto|on|into|in|beside)\s+)?"
                      r"(?P<place>(?:the|our|my|his|her|their)\s+[\w'’-]+(?:\s+[\w'’-]+){0,2}?|"
                      r"me|us|(?-i:[A-Z][\w'’-]+))"
                      r"(?=\s*(?:$|[.,;:!?]|\b(?:and|with|where|while|as|carrying|holding|after)\b))", re.IGNORECASE)
_NOT_BACK_YET = re.compile(r"\b(?:if|until|till|before|unless|wait\w*|hop(?:e|es|ing)|imagin\w*|whether|wish\w*)\b",
                           re.IGNORECASE)
# The words that put people at a kind of place: "are", "check", "pull up".
_BE_OR_GO = re.compile(
    r"(?:\b(?:am|are|is|arrives?|arrived|check(?:s|ed)?|checking|pulls?|get|gets|got|walks?|steps?|"
    r"heads?|stops?|makes?\s+it|ends?)|['’](?:re|m))\s+(?:(?:all|both|now|back|up|in|out|over|finally)\s+)*$",
    re.IGNORECASE)
# "at a hotel", "checks into the hotel": a kind of place the places file
# has a default for (places.Places._default_for), and the kind word.
_A_KIND_PLACE = re.compile(r"\b(?:at|in|into|to|inside)\s+((?:a|an|the|our|their|some)\s+([a-z]+))\b", re.IGNORECASE)
# "at the front desk", "in the lobby": a place phrase in a sentence.
_AT_PHRASE = re.compile(r"\b(?:at|in|into|to|inside|by|near)\s+(the\s+[A-Za-z'-]+(?:\s+[A-Za-z'-]+){0,2}?)"
                        r"(?=\s*(?:[,.;!?]|$|\s+(?:and|with|for|while|where|as)\b))")
# Words before a seat that make it a place for a thing, not where someone
# sits: "tosses her bag into the back", "grabs her phone from the back seat".
_NOT_A_SEAT_FOR_ME = re.compile(
    r"\b(?:bag|backpack|phone|jacket|keys|cup|drink|purse|clutch|duffel|hoodie|box|stuff|things|it|them)\b"
    r"[^,;]{0,25}$|\b(?:from|out\s+of|off|over|toward|towards|at|across|on|onto)\s+(?:the\s+)?$",
    re.IGNORECASE)
# Things someone leaves behind: "the empty chair Maddie left" isn't Maddie
# leaving (live, dec10k).
_LEFT_THINGS = (r"(?:chair|seat|spot|stool|booth|cup|glass|mug|plate|drink|bottle|bag|jacket|food|fries|tray|"
                r"space|gap|mess|note|phone|menu|napkin|keys|tablet)")
# Last words that make a place a spot in the room (see _place_for).
_SPOT_ENDS = {"exit", "entrance", "doorframe", "threshold"}
# Words of a trip somewhere else, not a walk to another room (see _apply).
_TRAVEL = re.compile(r"\b(?:driv\w*|drove|ride|rides|rode|uber\w*|cab|taxi|bus|home|across\s+town|back\s+to\s+(?:her|his|their)\s+(?:apartment|place|dorm|house))\b",
                     re.IGNORECASE)
# "in his room", "to her own bedroom": the person's own room (see _apply).
_OWN_ROOM_WORDS = re.compile(r"\b(?:in|into|to)\s+(?:his|her|their)\s+(?:own\s+)?(?:bed)?room\b", re.IGNORECASE)
# A clause after a place name saying what it looks onto (see _place_for).
_PLACE_VIEW = re.compile(
    r"\s+(?:overlooking|facing|looking\s+(?:out\s+)?(?:over|onto|at)|with\s+(?:a\s+)?views?\s+of|"
    r"that\s+(?:overlooks|faces|looks)|which|where)\b.*$",
    re.IGNORECASE,
)
# Off a seat: still in the room (live, dec10c: "*Bonnie steps off the
# stool*" at the Pike house was read as her leaving).
_OFF_SEAT = re.compile(
    r"\b(?:steps?|stepped|stepping|gets?|got|getting|hops?|hopped|hopping|slides?|slid|sliding|climbs?|"
    r"climbed|climbing|swings?|swung|pushes|pushed|pushing)\s+(?:herself\s+|himself\s+|themselves\s+)?"
    r"(?:up\s+)?(?:off|down\s+from|out\s+of)\s+(?:the|a|her|his|their|my|that)\s+"
    r"(?:stool|chair|couch|sofa|bed|bench|counter|table|desk|island|armchair|recliner|beanbag|bleachers?|"
    r"kitchen\s+island|bar\s+stool|railing)\b",
    re.IGNORECASE,
)
_OUT_OF_SPOT = re.compile(
    r"\bout\s+of\s+(?:the|a|our|their|his|her)\s+(?:huddle|line|line-?up|circle|group|crowd|pack|scrum|wall|queue|"
    r"drill|rondo|warm-?up|stretch(?:es|ing)?|formation|frame|shot|spotlight|way)\b",
    re.IGNORECASE,
)
# A step back or away from something, or a step back on its own: still
# here (live, dec8e persuasion: "*He flicks his gold chain and steps back
# from the fence.*" took Malik out of the scene mid-argument).
_STEP_BACK = re.compile(
    r"\b(?:steps?|stepped|stepping|backs?|backed|backing|leans?|leaned|leaning|pulls?|pulled|pulling|"
    r"edges?|edged|edging|shifts?|shifted|shifting|takes?\s+a\s+(?:step|pace|half-step))\s+"
    r"(?:(?:a\s+(?:step|pace|few\s+steps)|half\s+a\s+step)\s+)?(?:back|away|aside)\b"
    r"(?!\s+(?:to|into|toward|towards|inside|upstairs|downstairs|home)\b)",
    re.IGNORECASE,
)
# Someone the narration says is asleep: "Maddie is fast asleep", "while
# Jordan sleeps", "Maddie, who's out cold". Python marks them unavailable
# when the model's events leave it out (it often does next to a "leave").
_ASLEEP = (
    r"(?:,\s*who(?:'s|\s+is)|\s+is|\s+was|'s)?\s+(?:(?:fast|sound|still|already)\s+)*"
    r"(?:asleep|sleeping|sleeps|out\s+cold|dozing|dozes\s+off|dozed\s+off|"
    r"falls\s+asleep|fell\s+asleep|passed\s+out|passes\s+out)\b"
)

# Doors and eavesdropping (perception.py), read by Python from the narration.
# Several in one message: the last one in the text stands for its room.
_DOOR_OWNER = r"(?:(?:the|a|her|his|their|my|our|its)\s+|[\w-]+['’]s\s+)?(?:[\w-]+\s+){0,2}?"
_DOOR_SHUT = re.compile(
    r"\b(?:clos(?:e|es|ed|ing)|shut(?:s|ting)?|slam(?:s|med|ming)?|lock(?:s|ed|ing)?)\s+"
    + _DOOR_OWNER + r"door\b"
    r"|\bdoor\b(?:\s+[\w'’-]+){0,4}?\s+(?:shut|closed)\b"
    r"|\bdoor\s+(?:slams|closes|shuts)\b"
    r"|\b(?:pull|push|eas|kick|swing|tug|slid|nudg)\w*\s+it\s+(?:shut|closed)\b",
    re.IGNORECASE,
)
_DOOR_OPEN = re.compile(
    r"\b(?:open(?:s|ed|ing)?|unlock(?:s|ed|ing)?|(?:prop|props|propped|propping|fling|flings|flung|"
    r"throw|throws|threw|thrown)\s+open|crack(?:s|ed|ing)?)\s+" + _DOOR_OWNER + r"door\b"
    r"|\bdoor\b(?:\s+[\w'’-]+){0,4}?\s+(?:open|ajar)\b"
    r"|\bopen\s+door"
    r"|\b(?:prop|leav|left|push|swing|fling|flung|throw|threw|pull)\w*\s+it\s+(?:open|ajar)\b",
    re.IGNORECASE,
)
_NOT_DONE = re.compile(r"\b(?:not|never|without|n't|almost|nearly|tries\s+to|try\s+to)\b|n't\b", re.IGNORECASE)
_LISTEN = re.compile(
    r"\b(?:eavesdrop\w*|listen(?:s|ed|ing)?\s+(?:at|through|in|by|against|outside|to\s+what)\b|"
    r"press(?:es|ed|ing)?\s+(?:his|her|their|my|an|one)\s+ear\s+(?:to|against|up\s+to)|"
    r"ear\s+(?:pressed\s+)?(?:to|against)\s+the\s+(?:door|wall)|"
    r"strain(?:s|ed|ing)?\s+to\s+(?:hear|listen)|"
    # "stop at the suite door to listen" (live, dec10n)
    r"door\s+(?:to|and|,\s*and)\s+listen(?:s|ed|ing)?\b)",
    re.IGNORECASE,
)
_STOP_LISTENING = re.compile(
    r"\b(?:stop(?:s|ped|ping)?\s+(?:listening|eavesdropping)|"
    r"(?:step|pull|back|move|creep|tiptoe|draw|straighten)\w*\s+(?:away|back)\s+from\s+the\s+(?:door|wall))",
    re.IGNORECASE,
)
# A hallway, where someone listening at a door stands when the places file
# has one ("Apartment / Hallway").
_HALL = re.compile(r"\b(?:hall|hallway|corridor|landing|passage)\b", re.IGNORECASE)
# How many messages the people involved are reminded that someone was caught
# listening at a door (scene state "caught_listening").
CAUGHT_FOR = 6
# A bare room word: "bedroom 2", "the kitchen", "Bonnie's room".
_ROOM_WORD = re.compile(
    r"^(?:the\s+)?(?:kitchen|bedroom|bathroom|living\s+room|dining\s+room|hallway|hall|study|balcony|"
    r"garage|basement|attic|lobby|den|laundry(?:\s+room)?)(?:\s+\d+)?$"
)
_SENTENCE = re.compile(r"(?<=[.!?…])[\"'”)\]]*\s+|\n+")
# A room people sleep in, for "I'm going to bed" said there (they stay).
_SLEEPING_ROOM = re.compile(r"\b(?:bed\s*room|guest\s+room|spare\s+room|hotel\s+room|dorm|bunk|[a-z]+['’]s\s+room)\b",
                            re.IGNORECASE)
# A room the user isn't taken into just because others are shown there.
_PRIVATE_ROOM = re.compile(r"\b(?:bed\s*room|bath\s*room|restroom|toilet|shower|closet|guest\s+room|spare\s+room|"
                           r"[a-z]+['’]s\s+room)\b", re.IGNORECASE)


class SceneManager:
    """Maintains scene state separately from conversational speaker selection."""

    def __init__(self, character_names, user_character_name, pronouns=None, places=None):
        """`pronouns` maps names to a card's pronouns ("she/her"), used to
        check who "he" or "she" in an event can mean. `places` is the pack's
        places.json entries (story_pack.load_places) or a places.Places."""
        self.user_character_name = user_character_name
        self.character_names = list(character_names)
        self.all_character_names = self.character_names + [user_character_name]
        self.pronouns = dict(pronouns or {})
        self.places = places if isinstance(places, Places) else Places(places or ())
        self._speaker = None
        self.room_changes = []
        self.reset()

    def reset(self):
        self.state = {
            "version": SCENE_STATE_VERSION,
            "characters": {
                name: {"location": None, "participation": "available"}
                for name in self.all_character_names
            },
            "rooms": {},
        }

    def snapshot(self):
        return copy.deepcopy(self.state)

    def restore(self, snapshot):
        """Load a saved snapshot exactly. A version 2 snapshot (before rooms)
        stays version 2, so its thread keeps the whole building as one room.
        A snapshot saved before Dec 7 has no version: then a missing location
        meant "with the user", so those characters are put where the user
        is, keeping who was present (and it becomes version 2)."""
        self.state = copy.deepcopy(snapshot)
        if self.state.get("version") in (2, SCENE_STATE_VERSION):
            return
        self.state["version"] = 2
        people = self.state.setdefault("characters", {})
        for name in self.all_character_names:
            people.setdefault(name, {"location": None, "participation": "available"})
        here = people[self.user_character_name]["location"]
        if here is None:
            return
        for name in self.character_names:
            if people[name]["location"] is None and people[name]["participation"] != "unavailable":
                people[name]["location"] = here

    @staticmethod
    def _render_segments(speaker, segments):
        parts = [f"Speaker: {speaker}"]
        for segment in segments:
            if segment["type"] == "narration":
                parts.append(f"*{segment['text']}*")
            else:
                parts.append(segment["text"])
        return "\n".join(parts)

    # ----- step 1: the model reads the message ------------------------------

    def needs_reading(self, narration):
        """Whether narration could change the scene, so the model is asked."""
        if not narration.strip():
            return False
        if _SCENE_CUES.search(narration) or _PLACE_AFTER_PREP.search(narration):
            return True
        if any(self._named_in(location, narration) for location in self.known_locations()):
            return True
        here = self.active_location()
        if here is not None:
            # Someone not in the scene yet: unplaced, or (with rooms) somewhere
            # in this building with the room unknown ("Apartment"), or
            # somewhere else only a time skip guessed (live, Dec 9: Bonnie
            # "probably" at home, then "*Take seven. Bonnie's pass is
            # perfect*" at the Volta shoot, with no call to read it).
            unplaced = [name for name in self.character_names
                        if self.state["characters"][name]["location"] is None
                        or (self.strict and self._room_unknown(self.state["characters"][name]["location"], here))
                        or (self.state["characters"][name].get("inferred")
                            and not self._scene_same(self.state["characters"][name]["location"], here))]
            return bool(self._names_in(narration, unplaced))
        return False

    def _room_unknown(self, location, here):
        """Whether `location` is the building `here` is in, with no room
        ("Apartment" for "Apartment / Kitchen")."""
        return bool(location) and stage.same_place(location, here) \
            and len(self._location_parts(location)) < len(self._location_parts(here))

    def _system_prompt(self):
        return f"""
You read one message from a fictional group story and list the SCENE EVENTS it
narrates: someone arriving somewhere, leaving, being shown present, or going
quiet. You do not decide anything else, and you do not write story content.

Known characters: {json.dumps(self.all_character_names, ensure_ascii=False)}
The message's speaker is given with it. In narration, "I", "me" and "my" mean
the speaker, and "we" means the speaker and their group.

EVENT KINDS:
- "arrive": someone is now at a place. Either they went there and got there
  ("Alex walks into the kitchen", "I get to the gym"), or the narration plainly
  says where they are ("Jordan is waiting in the lobby", "Taylor stayed at home
  today"). This includes characters who are not in the scene: that is how the
  story records that someone is elsewhere.
- "leave": someone has left the scene ("slips out of the room", "eases the
  door shut behind her"). "place" is where they went, if the narration says
  ("Outside", "Street", "Hallway", "Lobby"), never the room they left.
  Otherwise null.
- "present": someone is shown here, in the scene of this message, doing
  something ("Bonnie is already stretching on the turf", "Malik tosses me a
  bottle").
- "silent": someone explicitly stays quiet or refuses to talk.
- "unavailable": someone is explicitly asleep, or can't be reached at all.
  Being somewhere else ("stuck at work", "at home", "across town") is
  "arrive" with that place, not "unavailable".
- "available": someone is explicitly back, awake or rejoining the talk.

RULES:
1. Only narration (text inside *asterisks*) counts. Spoken words never make an
   event, even when they say or guess where someone is ("She's probably at
   home"), because characters can be wrong or lying.
2. Only things that have happened or are true now. Plans, invitations,
   suggestions and intentions are not events. Moving toward something or to a
   spot in the same room (heading for the door, walking to the window,
   crossing to the counter) is not an event.
3. "who": copy the words the message uses for the person or people ("Bonnie",
   "I", "Alex and I", "we", "she", "the two of them", "everyone"). When the
   narration says "I", write "I", not the speaker's name.
4. "names": the known characters you think "who" means. This is checked
   against the story, so only name people the message is about.
5. "place": a short, stable label. Reuse a label from the current scene when
   it is the same place, and use room-level precision when it is given
   ("Apartment / Kitchen"). Use "here" for the scene of this message itself.
6. "quote": the words of the narration that state the event, copied exactly.
7. Not speaking in this message is not "silent". Personality is not an event.
8. If nothing happened, return {{"events": []}}.

EXAMPLES (illustrative names, not the current story):
Speaker: Sam
*Riley and I head into the bar. Morgan is still at the office.*
Output:
{{"events": [{{"who": "Riley and I", "names": ["Riley", "Sam"], "kind": "arrive", "place": "Bar", "quote": "Riley and I head into the bar"}}, {{"who": "Morgan", "names": ["Morgan"], "kind": "arrive", "place": "Office", "quote": "Morgan is still at the office"}}]}}

Speaker: Sam
Riley, is Morgan still at the office? He's probably at the gym by now.
Output:
{{"events": []}}

Speaker: Riley
"Come on, let's go!" *Riley grabs a coat and hurries toward the door.*
Output:
{{"events": []}}

Speaker: Sam
*Morgan steps outside to take a call. Riley grabs her bag and leaves.*
Output:
{{"events": [{{"who": "Morgan", "names": ["Morgan"], "kind": "leave", "place": "Outside", "quote": "Morgan steps outside to take a call"}}, {{"who": "Riley", "names": ["Riley"], "kind": "leave", "place": null, "quote": "Riley grabs her bag and leaves"}}]}}

Speaker: Riley
*I tuck the blanket around Sam, who's fast asleep, and slip out of the room.*
Output:
{{"events": [{{"who": "Sam", "names": ["Sam"], "kind": "unavailable", "place": null, "quote": "Sam, who's fast asleep"}}, {{"who": "I", "names": ["Riley"], "kind": "leave", "place": null, "quote": "slip out of the room"}}]}}

Speaker: Morgan
*I ease the door shut behind me and head down the stairs to the street. Meanwhile, Sam is still stuck at work.*
Output:
{{"events": [{{"who": "I", "names": ["Morgan"], "kind": "leave", "place": "Street", "quote": "head down the stairs to the street"}}, {{"who": "Sam", "names": ["Sam"], "kind": "arrive", "place": "Work", "quote": "Sam is still stuck at work"}}]}}

Speaker: Sam
*Next morning, the film room. The two of them are already arguing over the clip when I get there.*
Output:
{{"events": [{{"who": "I", "names": ["Sam"], "kind": "arrive", "place": "Film Room", "quote": "when I get there"}}, {{"who": "The two of them", "names": ["Riley", "Morgan"], "kind": "present", "place": "here", "quote": "The two of them are already arguing over the clip"}}]}}

OUTPUT: Return valid JSON only, with this exact structure:
{{"events": [{{"who": "...", "names": ["..."], "kind": "arrive|leave|present|silent|unavailable|available", "place": "place or null", "quote": "..."}}]}}
"""

    def _read_events(self, speaker, segments):
        """The model's events for one message, normalised. Invalid output
        gives no events."""
        user_prompt = f"""
CURRENT SCENE:
{self.describe()}

LATEST MESSAGE:
{self._render_segments(speaker, segments)}

List only the scene events this message narrates.
"""
        raw = generate_scene_update(self._system_prompt(), user_prompt)
        try:
            payload = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
        return self._normalise_events(payload)

    @staticmethod
    def _normalise_events(payload):
        """Events as dicts with who, names, kind, place, quote. Also reads the
        older {"updates": [{"character", "location", "participation"}]}
        shape, which the model sometimes falls back to."""
        if not isinstance(payload, dict):
            return []
        events = []
        raw_events = payload.get("events")
        if isinstance(raw_events, list):
            for item in raw_events:
                if not isinstance(item, dict):
                    continue
                kind = str(item.get("kind") or "").strip().lower()
                if kind not in EVENT_KINDS:
                    continue
                names = item.get("names")
                names = [n for n in names if isinstance(n, str)] if isinstance(names, list) else []
                place = item.get("place")
                events.append({
                    "who": str(item.get("who") or ""),
                    "names": names,
                    "kind": kind,
                    "place": " ".join(place.split()) if isinstance(place, str) else "",
                    "quote": str(item.get("quote") or ""),
                })
        updates = payload.get("updates")
        if isinstance(updates, list):
            for item in updates:
                if not isinstance(item, dict) or not isinstance(item.get("character"), str):
                    continue
                base = {"who": "", "names": [item["character"]], "quote": ""}
                location = item.get("location")
                if isinstance(location, str) and location.strip():
                    events.append({**base, "kind": "arrive", "place": " ".join(location.split())})
                if item.get("participation") in PARTICIPATION_STATES:
                    events.append({**base, "kind": item["participation"], "place": ""})
        return events

    # ----- step 2: Python decides who it concerns -------------------------

    @staticmethod
    def _labels(name):
        """Ways a name can be written: the full name and the first name."""
        labels = [name]
        first = name.split()[0] if " " in name else None
        if first and first.casefold() not in {"the", "coach", "dr", "mr", "ms", "mrs"}:
            labels.append(first)
        return labels

    def _names_in(self, text, names=None):
        """Known characters named in `text`, in the order they first appear."""
        found = []
        for name in names if names is not None else self.all_character_names:
            positions = [
                match.start()
                for label in self._labels(name)
                for match in re.finditer(rf"\b{re.escape(label)}\b", text or "", re.IGNORECASE)
            ]
            if positions:
                found.append((min(positions), name))
        return [name for _, name in sorted(found)]

    def _with(self, speaker, state):
        """Who was in the speaker's scene in `state` (the speaker excluded)."""
        people = state["characters"]
        user_here = people[self.user_character_name]["location"]
        own = people[speaker]["location"] if speaker in people else user_here
        if own is None and user_here is not None:
            return []  # an unplaced speaker has no known company
        result = []
        for name in self.all_character_names:
            info = people[name]
            if name == speaker or info["participation"] == "unavailable":
                continue
            if own is None:
                if info["location"] is None:
                    result.append(name)     # one unestablished scene
            elif info["location"] and self._scene_same(info["location"], own):
                result.append(name)
        return result

    def _pronoun_fits(self, name, who):
        pronoun = self.pronouns.get(name, "").casefold()
        if not pronoun:
            return True
        if _SHE.search(who) and not _HE.search(who):
            return pronoun.startswith("she")
        if _HE.search(who) and not _SHE.search(who):
            return pronoun.startswith("he")
        return True

    def resolve_who(self, event, speaker, narration, before):
        """The characters an event concerns, checked by Python. The model's
        "names" are only accepted when the message supports them: named in the
        narration, the speaker for "I"/"we", or someone who was in the scene
        when the event says "we", "everyone", "they" or "she"."""
        who = event["who"]
        hints = [name for name in event["names"] if name in self.state["characters"]]
        scope = who or event["quote"] or narration
        named_here = set(self._names_in(narration))
        company = self._with(speaker, before)
        group_words = bool(_WE.search(scope) or _EVERYONE.search(scope) or _PLURAL.search(scope)
                           or _HE.search(scope) or _SHE.search(scope))
        is_person = speaker in self.state["characters"]

        people = []
        if is_person and _SELF.search(who):
            people.append(speaker)
        for name in self._names_in(who):
            # The speaker's own name for an "I" in the narration counts too:
            # the model often writes "Bonnie" for Bonnie's "I slip out".
            if name in named_here or (name == speaker and (_SELF.search(event["quote"]) or _SELF.search(narration))):
                people.append(name)

        if not people or (hints and group_words):
            # "we", "everyone", "they", "she", or no "who" at all: check the
            # model's names against the message and the scene.
            for name in hints:
                if name in people:
                    continue
                if name == speaker and (_SELF.search(scope) or _WE.search(scope) or name in named_here
                                        or (_EVERYONE.search(scope) and not _OTHERS.search(scope))):
                    people.append(name)
                elif name == speaker == self.user_character_name and not self._names_in(scope):
                    # The user's own narration with nobody else in it ("*Next
                    # morning, the film room.*") is about where the user is.
                    people.append(name)
                elif name in named_here and (self._names_in(scope) or self._pronoun_fits(name, scope)):
                    people.append(name)
                elif group_words and name in company and self._pronoun_fits(name, scope):
                    people.append(name)

        if not people and (_WE.search(who) or _EVERYONE.search(who)):
            # No usable names from the model: "we" and "everyone" are the
            # speaker's company, unless the event's own words name them.
            named = [name for name in self._names_in(event["quote"]) if name != speaker]
            people = named or list(company)
        if is_person and people == [speaker] and _WE.search(scope) and not _OTHERS.search(who):
            # "We" is never the speaker alone: add the speaker's company,
            # or the people the event's own words name.
            named = [name for name in self._names_in(event["quote"]) if name != speaker]
            people = [speaker] + (named or list(company))
        if _OTHERS.search(who):
            people = [name for name in people if name != speaker]
        elif is_person and _WE.search(who) and speaker not in people:
            people.insert(0, speaker)

        people = list(dict.fromkeys(people))
        count = next((n for word, n in _COUNT.items() if re.search(rf"\b{word}\b", who, re.I)), None)
        if count and len(people) != count:
            return []
        return people

    def _place_for(self, event, here, narration, who=None):
        """The location an event sets, or None when it doesn't hold up: a
        spot inside the room, or a new place the narration never names."""
        place = event["place"]
        if not place or place.casefold() in _HERE_WORDS:
            return here
        # What the place looks onto isn't its name (live, dec10d: "the balcony
        # overlooking Biscayne Bay" became a place called "Balcony
        # Overlooking", not the apartment's balcony).
        place = _PLACE_VIEW.sub("", place).strip() or place
        parts = self._location_parts(place)
        if parts and parts[-1].removeprefix("the ") in IN_ROOM_SPOTS:
            return None
        if parts and (parts[-1].split()[-1] in IN_ROOM_SPOTS | _SPOT_ENDS) and len(parts[-1].split()) > 1 \
                and not (self.places and self.places.canonical(place, speaker=self._speaker, near=here, subject=who)):
            # "the open kitchen door" is a spot too (live, dec10e: Bonnie was
            # put in a place called "Open Kitchen Door"), and "the kitchen
            # exit" (live, dec10h: "Kitchen Exit").
            return None
        listed = self.places.canonical(place, speaker=self._speaker, near=here, subject=who) if self.places else None
        if listed:
            return self.places.checked(listed)  # a place of the story's places file
        if not self.match_location(place, near=here) and not self._named_in(place, narration):
            return None  # a place only talked about, not one anyone went to
        label = self.resolve_location(place, near=here)
        return self.places.checked(label) if self.places and label else label

    def _known_place(self, label):
        """Whether `label` is a place already on record: in the places file,
        or where someone is now."""
        if self.places and (self.places.entry(label) or self.places.checked(label) != label
                            or self.places.canonical(label)):
            return True
        return any(info.get("location") and self._same_place(label, info["location"])
                   for info in self.state["characters"].values())

    def sensible_place(self, label):
        """(label to use, None) for a new place that makes sense, with words
        tagged onto its name cut ("Balcony Overlooking" is "Balcony"), or
        (None, why) for one that isn't a place: an event ("Scrimmage"), a
        spot in a room ("Kitchen Exit", "Open Kitchen Door"), or a person
        ("Defender", "Concierge"). Eric, Dec 10: the scene manager made
        places that don't make sense (errors 59, 67, 71, 75, 80–82, 85,
        91, 95–97, 99); this is the one check every new place goes through.
        Places on record pass as they are."""
        if not label or self._known_place(label):
            return label, None
        parts = [part.strip() for part in str(label).split("/") if part.strip()]
        words = parts[-1].split()
        while len(words) > 1 and words[-1].casefold() in _TAGGED_ON:
            words.pop()
        head = words[-1].casefold() if words else ""
        if head in _EVENT_HEADS or " ".join(words[-2:]).casefold() in _EVENT_HEADS:
            return None, "an event, not a place"
        if head.rstrip("s") in _SPOT_HEADS or head in _SPOT_HEADS:
            return None, "a spot in the room, not a place"
        if _PERSON_NOUN.search(" ".join(words)):
            return None, "a person, not a place"
        fixed = " ".join(words)
        if fixed != parts[-1]:
            return " / ".join(parts[:-1] + [fixed]), None
        return label, None

    def _set(self, name, field, value, applied):
        info = self.state["characters"][name]
        if field == "location" and value:
            checked, why = self.sensible_place(value)
            if why:
                self.room_changes.append(f"{name} stays put: \"{value}\" is {why}")
                return
            value = checked
        if info[field] == value:
            return
        info[field] = value
        if field == "location":
            info.pop("inferred", None)      # a message placed them (time_skip.py guessed before)
        for change in applied:
            if change["character"] == name:
                change[field] = value
                return
        applied.append({"character": name, field: value})

    def process_message(self, speaker, segments, frozen=(), here=None, join=True):
        """Apply the scene changes one new message establishes.

        `here` is where the message takes place (an off-screen scene's
        location); by default the speaker's own location, or the user's.
        Characters in `frozen` keep their state whatever the message says:
        they haven't agreed to what it proposes (see agency.py). `join`
        False: an unplaced speaker doesn't join the scene by speaking (they
        answered a text or a phone call from wherever they are).

        Only narration places anyone, besides a character's own spoken exit
        (_spoken_exit): a message without narration costs no model call."""
        narration = " ".join(s["text"] for s in segments if s.get("type") == "narration")
        before = copy.deepcopy(self.state)
        fixed_here = here
        user = self.user_character_name
        applied = []
        self._speaker = speaker
        self.room_changes = []

        resolved = []
        if self.needs_reading(narration):
            for event in self._read_events(speaker, segments):
                for name in self.resolve_who(event, speaker, narration, before):
                    if name in frozen:
                        continue
                    # Only the user's own messages move or reclassify the
                    # user character, whatever the model says.
                    if name == user and speaker != user:
                        continue
                    resolved.append((name, event))
        if speaker == user:
            led = self._led_along(narration, user, before, frozen, set())
            # It replaces a reading of the same people that goes nowhere
            # (dec8e: "leave", no place, for both of them).
            if led:
                going = {name for name, _ in led}
                resolved = [(name, event) for name, event in resolved if name not in going
                            or (event.get("place") and event["place"].casefold() not in _HERE_WORDS)]
            resolved += [(name, event) for name, event in led if name not in {n for n, _ in resolved}]
        if speaker == user and before["characters"][user]["location"] is None:
            # The user's opening places only the people it names (Eric, Dec 9,
            # error 49): nobody is with the user yet, so "we", "everyone" or
            # "she" brings nobody the message doesn't name.
            named = set(self._names_in(narration))
            resolved = [(name, event) for name, event in resolved
                        if name == user or name in named or event["kind"] not in ("arrive", "leave", "present")]
        # A leave the model read from the speaker's own words, not their
        # narration, is presence.spoken_exit's to decide (live, dec10c:
        # Bonnie's "I'll be out before the bass gets loud enough..." at the
        # Pike house took her out of the scene).
        spoken_text = " ".join(s.get("text", "") for s in segments if s.get("type") == "dialogue")

        def from_speech(event):
            quote = (event.get("quote") or "").strip(' "“”*.')
            return bool(quote) and quote in spoken_text and quote not in narration
        resolved = [(name, event) for name, event in resolved
                    if not (name == speaker and event["kind"] == "leave" and from_speech(event))]
        touched = {name for name, _ in resolved}

        def scene_here():
            if fixed_here is not None:
                return fixed_here
            own = self.state["characters"].get(speaker, {}).get("location")
            return own or self.active_location()

        # A header naming a building of the places file decides which
        # kitchen the user's own "in the kitchen" means: "*Saturday at my
        # apartment. Maddie and I are in the kitchen.*" (every house has one).
        header_here = self._header_building(segments) if speaker == user and fixed_here is None else None

        def own_here():
            now = scene_here()
            if header_here and not (now and perception.same_building(now, header_here)):
                return header_here
            return now

        # The speaker's own events first, then (for the user) the scene
        # header, so "here" in everyone else's events is where the speaker
        # is now: "*Next morning, the film room. The two of them are already
        # stretching when I get there.*"
        for name, event in resolved:
            if name == speaker:
                self._apply(name, event, own_here(), narration, applied)
        if speaker == user:
            places = [event["place"] for name, event in resolved
                      if name != speaker and event["kind"] in ("arrive", "leave") and event["place"]]
            applied += self._follow_scene_header(segments, applied, frozen, places, before)
        # The user's own narration takes them somewhere and shows who is
        # there: "*That evening, Eric walks into the Rat for trivia night.
        # Bonnie, Maddie and Malik have a table near the bar.*" (live, dec8e:
        # the model read the three as present "here", which only fills in
        # someone unplaced, so they stayed at the stadium and nobody at the
        # Rat heard Eric). Shown at the user's new place, they are there.
        self._user_moved = speaker == user and any(change["character"] == user and change.get("location")
                                                   for change in applied)
        for name, event in resolved:
            if name != speaker:
                self._apply(name, event, scene_here(), narration, applied)
        self._user_moved = False
        if speaker == user:
            self._shown_with_user(narration, before, frozen, applied)
            self._comes_back(narration, frozen, applied)
            self._at_default_place(narration, before, frozen, applied)
        if speaker == user and self.strict and fixed_here is None:
            self._user_into_shared_room(applied)
        # A character's own spoken exit ("I'm heading out", "I'm going to
        # bed") moves them when the narration didn't (Eric, Dec 8: it
        # counts). Not the user's, not someone frozen by a refusal, and not
        # on the phone, where "I gotta go" ends the call.
        if join and speaker in self.character_names and speaker != user and speaker not in frozen:
            spoken = self._spoken_exit(speaker, segments, before, scene_here(), narration, applied)
            if spoken:
                resolved.append((speaker, spoken))

        self._mark_asleep(resolved, narration, frozen, applied)
        moved_self = any(name == speaker and event["kind"] in ("arrive", "leave", "present")
                         for name, event in resolved)
        if not moved_self and join:
            self._join(speaker, scene_here(), applied)
        if self.strict:
            self._follow_doors(speaker, narration, before, resolved, frozen, applied)
        self._follow_seats(speaker, segments, narration, frozen)
        return applied

    # ----- seats in a car (car_seats.py; Eric, Dec 10) ---------------------

    def _follow_seats(self, speaker, segments, narration, frozen=()):
        """Who sits where in a car, from the words (car_seats.wanted_in): the
        narration ("*Eric takes the wheel*", "*Bonnie slides into the back*")
        and the speaker's own claim out loud ("Shotgun!"). A seat is kept
        while they stay in that car and goes when they leave it. Notes go in
        self.room_changes, for /debug."""
        people = self.state["characters"]
        for name, info in people.items():
            seat, car = info.get("seat"), info.get("seat_in")
            if seat and not (info.get("location") and car and perception.same_room(info["location"], car)):
                info.pop("seat", None)
                info.pop("seat_in", None)
                self.room_changes.append(f"{name} out of the {seat} seat")
        claims = []
        for sentence in (part.strip() for part in _SENTENCE.split(narration or "")):
            for start, wanted in car_seats.wanted_in(sentence):
                if wanted != "driver" and _NOT_A_SEAT_FOR_ME.search(sentence[:start]):
                    continue    # "tosses her bag into the back"
                claims.append((self._nearest_actor(sentence, start, speaker), wanted))
        if speaker in people:
            said = car_seats.said_seat(" ".join(s["text"] for s in segments if s.get("type") != "narration"))
            if said:
                claims.append((speaker, said))
        for actor, wanted in claims:
            if actor and actor not in frozen:
                self._take_seat(actor, wanted)

    def _default_place_in(self, quote, narration):
        """The place "at a hotel" (a kind with a default in the places file,
        places.Places.canonical) means in `quote`, with the room of it the
        same narration sentence names ("checking in at the front desk"), or
        None."""
        if not self.places:
            return None
        match = _A_KIND_PLACE.search(quote or "")
        if not match:
            return None
        building = self.places.canonical(match.group(1))
        entry = self.places.entry(building) if building else None
        if not entry or entry.get("inside") or match.group(2).casefold() not in (entry.get("default_for") or ()):
            return None
        # "in a hotel lobby": the room named right after the kind word
        words = re.findall(r"[\w'’-]+", (quote or "")[match.end():])[:3]
        for size in range(len(words), 0, -1):
            room = self.places.canonical(" ".join(words[:size]), near=building)
            if room and room != building and perception.same_building(room, building):
                return room
        for sentence in _SENTENCE.split(narration or ""):
            if match.group(1).casefold() not in sentence.casefold():
                continue
            for phrase in _AT_PHRASE.finditer(sentence):
                room = self.places.canonical(phrase.group(1), near=building)
                if room and perception.same_building(room, building) and room != building:
                    return room
        return building

    def _nearest_actor(self, sentence, start, speaker):
        """Who the words at `start` are about: the person named last before
        them in the clause ("Jordan takes the wheel and Taylor slides into
        the back": Taylor for "the back"), "I" (the speaker), or the speaker."""
        lead = sentence[:start]
        found = []
        for name in self.all_character_names:
            for label in self._labels(name):
                for match in re.finditer(rf"\b{re.escape(label)}\b", lead, re.IGNORECASE):
                    found.append((match.start(), name))
        if speaker in self.state["characters"]:
            found += [(match.start(), speaker) for match in re.finditer(r"\b(?:I|we|We)\b", lead)]
        if found:
            return max(found)[1]
        return speaker if speaker in self.state["characters"] else None

    def _take_seat(self, name, wanted):
        """Seat `name` where `wanted` (car_seats.wanted_in) says, if they're
        in a car and the seat is free. Someone already in the row asked for
        stays where they are."""
        people = self.state["characters"]
        info = people[name]
        here = info.get("location")
        rows = car_seats.layout(here, self.places) if here else None
        if not rows:
            return
        taken = {other.get("seat") for other_name, other in people.items()
                 if other_name != name and other.get("seat") and other.get("location")
                 and perception.same_room(other["location"], here)}
        if isinstance(wanted, tuple):
            # "next to Maddie": a free seat in Maddie's row.
            other = self._names_in(wanted[1])
            other_seat = people[other[0]].get("seat") if other else None
            wanted = car_seats.row_of(other_seat, rows) if other_seat else None
            if wanted == "front" and other_seat == "passenger" and "driver" not in taken:
                wanted = "driver"
            if not wanted:
                return
        current = info.get("seat")
        if current and (current == wanted or car_seats.row_of(current, rows) == wanted):
            return
        seat = car_seats.free_seat(wanted, rows, taken)
        if seat and seat != current:
            info["seat"], info["seat_in"] = seat, here
            self.room_changes.append(f"{name} sits in the {seat} seat ({car_seats.row_of(seat, rows)} row)")

    def seating(self, place):
        """{name: seat or None} for everyone in the car at `place`, or {}
        when it isn't a car."""
        if not place or not car_seats.layout(place, self.places):
            return {}
        return {name: info.get("seat") for name, info in self.state["characters"].items()
                if info.get("location") and perception.same_room(info["location"], place)}

    def rows_in_car(self, place):
        """{name: row} for the seated people in the car at `place`."""
        rows = car_seats.layout(place, self.places) if place else None
        return {name: car_seats.row_of(seat, rows) for name, seat in self.seating(place).items() if seat} \
            if rows else {}

    @staticmethod
    def _destination(quote):
        """The place a move's own words name ("into the kitchen" gives
        "Kitchen"), or "". An owner's room stays as written ("her room",
        "Bonnie's room") for the places file to resolve."""
        for match in _DESTINATION.finditer(quote or ""):
            owner, common, possessive, proper = match.groups()
            if possessive:
                owner_word, noun = possessive.split()
                return f"{owner_word} {noun.title()}"     # "Bonnie's Room", as the packs write it
            words = []
            for word in (common or proper).split():
                if word.casefold() in _DESTINATION_STOP:
                    break
                words.append(word)
            if words:
                place = " ".join(words)
                if proper:
                    return place
                if owner and (_OWNED_ROOM.match(f"{owner} {place}") or _OWNED_HOME.match(f"{owner} {place}")):
                    return f"{owner.casefold()} {place.casefold()}"
                return place.title()
        return ""

    def _led_along(self, narration, user, before, frozen, taken):
        """The user leading someone into a room of the building they're in
        ("*I draw her toward the bedroom*", "*I pull Maddie into the
        kitchen*"): both go there. The model reads "toward" as not a move
        (its rule 2), and live (Dec 7, dec7o) Maddie then walked into the
        bedroom alone in her reply, apart from Eric. Returns (name, event)
        pairs for people the model's events didn't already cover."""
        match = _LED.search(narration)
        if not match:
            return []
        word, room = match.group("who"), match.group("room")
        named = [name for name in self._names_in(word) if name in self.character_names]
        if not named and not self._names_in(word):
            named = [name for name in self._with(user, before)
                     if name in self.character_names and self._pronoun_fits(name, word)]
        if len(named) != 1:
            return []   # nobody, or more than one "her" here: leave it to the model
        owner = match.group("owner")
        if owner and owner.casefold() in ("his", "her", "their") \
                and self._pronoun_fits(named[0], {"his": "him"}.get(owner.casefold(), owner)):
            owner = f"{named[0]}'s"     # "follow Malik to his room": Malik's
        event = {"who": f"I and {word}", "names": [user, named[0]], "kind": "arrive",
                 "place": room.title() if not owner else f"{owner} {room}",
                 "quote": match.group(0)}
        return [(name, event) for name in (user, named[0]) if name not in taken and name not in frozen]

    def _my_room_move(self, name, narration, location):
        """The room of the user's building their own first-person narration
        moves them to, when the model's quote missed it (live, dec8e: "*I
        step out onto the balcony and slide the door shut behind me.*" came
        back quoting only "slide the door shut behind me", a door). Only the
        user's own message, only a room of the places file in the building
        they're in, and only one; otherwise ""."""
        if name != self.user_character_name or self._speaker != name or not self.places or not location:
            return ""
        building = self._location_parts(location)[0]
        found = []
        for sentence in re.split(r"(?<=[.!?])\s+", narration or ""):
            for match in _MY_MOVE.finditer(sentence):
                destination = self._destination(match.group("to"))
                label = self.places.canonical(destination, speaker=name, near=location, subject=name) \
                    if destination else None
                if label and self._location_parts(label)[0].casefold() == building.casefold() \
                        and len(self._location_parts(label)) > 1:
                    found.append(label)
        found = list(dict.fromkeys(found))
        return found[0] if len(found) == 1 else ""

    def _owner_named(self, destination, quote, subject, narration=""):
        """"his room" in a move's words is the room of the person named
        nearest before it whom the pronoun fits: "*I follow Malik upstairs
        to his room*" is Malik's room, not Eric's, and "Eric has gone home
        to his apartment" is Eric's own. In the user's own first-person
        narration, with nobody named in the quote, the narration before it
        is searched too ("I" is never "his"), and with nobody there the room
        is left unknown (""). Otherwise unchanged, for the places file to
        resolve."""
        match = _OWNER_PRONOUN.match(destination or "")
        if not match:
            return destination
        word = {"his": "him", "their": "them"}.get(match.group(1).casefold(), match.group(1))

        def owner_in(text):
            found = [(found.start(), name) for name in self.all_character_names
                     for label in dict.fromkeys([name, name.split()[0]])
                     for found in re.finditer(rf"\b{re.escape(label)}\b", text)
                     if self._pronoun_fits(name, word)]
            return max(found)[1] if found else None

        at = (quote or "").casefold().find(destination.casefold())
        owner = owner_in(quote[:at] if at >= 0 else quote or "")
        mine = subject == self.user_character_name and self._speaker == subject
        if owner is None and mine:
            start = (narration or "").find(quote or "")
            owner = owner_in(narration[:start] if start >= 0 else narration or "")
            if owner is None or owner == subject:
                return ""   # not the user's own room, and nobody else named
        if owner is None or owner == subject:
            return destination
        return f"{owner}'s {match.group(2)}"

    def _listed_within(self, phrase, speaker, near):
        """A place of the places file named inside a longer phrase: "the
        Pike house party" is the Pike House (live, dec8e: it became a new
        place, "Pike house party", and "in the living room" then had no
        building to look in). The longest run of words that names one,
        two words or more, or one capitalised word; else None. A run
        doesn't start with "the" or cross a comma, and a lone "home" or
        "place" in it is nobody's home (live, dec8f: "Home" in "Saturday,
        the home opener", title-cased by the header parser, was Eric's
        home, and everyone went there for the game)."""
        if not self.places:
            return None
        words = re.sub(r"^(?:the|a|an)\s+", "", phrase or "", flags=re.IGNORECASE).split()
        for size in range(len(words) - 1, 0, -1):
            for start in range(len(words) - size + 1):
                run = words[start:start + size]
                if run[0].casefold() in ("the", "a", "an") or any(re.search(r"[,;:.!?]$", word) for word in run[:-1]):
                    continue
                if size == 1 and (not run[0][:1].isupper() or _BARE_DWELLING.match(run[0].casefold())):
                    continue
                label = self.places.canonical(" ".join(run), speaker=speaker, near=near)
                if label:
                    return label
        return None

    def _own_room(self, building, name):
        """`name`'s own room in `building` (the places file's owner), or None."""
        parts = self._location_parts(building)
        if not parts or not self.places:
            return None
        first = name.split()[0].casefold()
        owned = [room for room in self.places.rooms_of(parts[0])
                 if str((self.places.entry(room) or {}).get("owner") or "").split()[:1]
                 and str(self.places.entry(room)["owner"]).split()[0].casefold() == first]
        return owned[0] if len(owned) == 1 else None

    def _building_named(self, text):
        """The building of the places file that `text` puts a room in ("to
        Malik's room at the Pike house"), or None."""
        if not self.places:
            return None
        for match in re.finditer(r"\b(?:at|in)\s+(?:the\s+)?([A-Z][\w'’-]*(?:\s+[\w'’-]+){0,3})", text or ""):
            words = match.group(1).split()
            for size in range(len(words), 0, -1):
                label = self.places.canonical(" ".join(words[:size]))
                if label and len(self._location_parts(label)) == 1:
                    return label
        return None

    @staticmethod
    def _right_after(quote, narration):
        """The words straight after a move's quote in the narration, when they
        go on to say where to ("to Malik's room at the Pike house"), up to
        the end of the clause; otherwise "". Live (Dec 7, dec7n): the model
        quoted "slip away from the party upstairs" and stopped there, 3 of 3."""
        if not quote:
            return ""
        at = narration.find(quote)
        if at < 0:
            return ""
        rest = re.split(r"[.!?;,]", narration[at + len(quote):], maxsplit=1)[0]
        return rest if _RIGHT_AFTER.match(rest) else ""

    def _apply(self, name, event, here, narration, applied):
        kind = event["kind"]
        info = self.state["characters"][name]
        if kind in ("present", "arrive") and _OWN_ROOM_WORDS.search(event["quote"] or "") and self.places:
            # "Malik is upstairs in his room" is Malik's own room there, not
            # the landing "upstairs" names (live, dec10g: Malik, and then Eric
            # with him, went to the Upstairs Hallway).
            building = self._building_named(event["quote"]) or here or info["location"]
            own = self._own_room(building, name) if building else None
            if own:
                kind = "arrive"
                event = {**event, "kind": kind, "place": own}
        if kind in ("present", "arrive") and (not event["place"] or event["place"].casefold() in _HERE_WORDS):
            # The model often reads "Malik is on the couch in the living
            # room" as present "here": the words themselves name the room.
            room = self._room_stated(event["quote"], here or info["location"])
            if room:
                kind = "arrive"
                event = {**event, "kind": kind, "place": room}
            else:
                default = self._default_place_in(event["quote"], narration)
                if default and not (info["location"] and perception.same_building(info["location"], default)):
                    # "Eric, Bonnie and Maddie are at a hotel … checking in at
                    # the front desk" (live, dec10m: read as present "here",
                    # in the car): the default hotel, and the room named with it.
                    kind = "arrive"
                    event = {**event, "kind": kind, "place": default}
        if kind == "arrive" and event["place"] and self.places \
                and event["place"].casefold() not in _HERE_WORDS:
            # "We pull up at the hotel and check in at the front desk", read
            # as arrive "the hotel": the room the sentence names (error 94).
            bare = event["place"].strip()
            if not re.match(r"(?:a|an|the|our|their|some)\s", bare, re.IGNORECASE):
                bare = f"the {bare}"
            room = self._default_place_in(f"at {bare}", narration)
            building = self.places.canonical(event["place"])
            if room and building and room != building and perception.same_building(room, building):
                event = {**event, "place": room}
        if kind in ("arrive", "leave") and event["place"] and self.places \
                and _BARE_DWELLING.match(event["place"].strip()) \
                and not self.places.canonical(event["place"], speaker=self._speaker, near=info["location"],
                                              subject=name) \
                and (self._destination(event["quote"]) or _HOME_MOVE.search(event["quote"])):
            # "Apartment" for "Eric has gone home to his apartment" (live,
            # dec8e): whose apartment, the quote's own words say.
            event = {**event, "place": None}
        if kind in ("arrive", "leave") and not event["place"]:
            # The model often leaves "place" empty when the words name it:
            # "I walk into the kitchen", "drag him out to the parking lot".
            after = self._right_after(event["quote"], narration)
            destination = self._destination(event["quote"]) or self._destination(after)
            building = self._building_named(f"{event['quote']} {after}")
            destination = self._owner_named(destination, event["quote"], name, narration)
            if not destination and self.places and self.places.home_of(name) \
                    and _HOME_MOVE.search(event["quote"]):
                destination = "home"    # their home in the places file
            if not destination:
                destination = self._my_room_move(name, narration, info["location"])
            listed = self.places.canonical(destination, speaker=self._speaker, near=building or info["location"],
                                           subject=name) if self.places and destination else None
            if listed and not building and info["location"] and _OWNED_ROOM.match(destination or "") \
                    and len(self._location_parts(listed)) > 1 \
                    and not perception.same_building(listed, info["location"]) \
                    and not _HOME_MOVE.search(event["quote"]) and not _TRAVEL.search(event["quote"]):
                # "walks back into her bedroom" at the Pike house isn't her
                # room across town (live, dec10g: Bonnie went home mid-party).
                return
            if not listed and destination and not building and info["location"] and self.places \
                    and self.places.rooms_of(info["location"].split("/")[0].strip()) \
                    and re.search(rf"\btowards?\s+(?:the\s+|a\s+|an\s+)?{re.escape(destination)}\b",
                                  f"{event['quote']} {after}", re.IGNORECASE):
                # "strides toward the concierge" in the hotel lobby: toward
                # someone or something in the room, not a new place (live, dec10n).
                return
            if listed:
                destination = listed    # "her room", "Bonnie's room" in the places file
            elif _OWNED_ROOM.match(destination) or _OWNED_HOME.match(destination):
                destination = destination.split()[-1].title()   # no owner on file: as before
            elif self._names_in(destination) and not _POSSESSIVE_PLACE.search(destination):
                destination = ""    # "hands it to Maddie" names a person
            elif destination and _PERSON_NOUN.search(destination):
                # "jogs back to the defender from earlier" (live, dec10r: Eric
                # was put in "Defender" and nobody heard him): over to someone,
                # in the scene they're in.
                return
            event = {**event, "place": destination}
        if kind == "leave" and not event["place"] \
                and (_DOOR_SHUT.search(event["quote"]) or _DOOR_OPEN.search(event["quote"])) \
                and not _GONE.search(event["quote"]):
            return  # "Maddie shuts the door": a door, not a move
        given = event["place"] and event["place"].casefold() not in _HERE_WORDS
        if kind in ("arrive", "leave") and given:
            parts = self._location_parts(event["place"])
            current = self._location_parts(info["location"] or "")
            # A room of the building they're in: "Apartment / Kitchen" to
            # "the bedroom", and also from a building with no room on record
            # (live, Dec 7, dec7o: Maddie at "Eric's Apartment" walked "into
            # the bedroom" and became "Bedroom", a new place apart from Eric).
            in_building = len(current) > 1 or (len(current) == 1 and (
                _DWELLING.search(current[0])
                or bool(self.places and self.places.rooms_of(info["location"]))))
            if len(parts) == 1 and _ROOM_WORD.match(parts[0]) and in_building \
                    and not self.match_location(event["place"], near=info["location"]) \
                    and not (self.places and self.places.canonical(event["place"], speaker=self._speaker,
                                                                    near=info["location"], subject=name)):
                building = info["location"].split("/")[0].strip()
                event = {**event, "place": f"{building} / {event['place'].strip().title()}"}
        if kind == "leave":
            parts = self._location_parts(event["place"] or "")
            if parts and (parts[-1].removeprefix("the ") in IN_ROOM_SPOTS
                          or parts[-1].split()[-1] in {"door", "doorway", "window"} | _SPOT_ENDS):
                return  # to the window or the (open) door: still in the room
            if event["quote"] and not _DEPARTS.search(event["quote"]):
                return  # "grabs her gym bag": nothing says she went
            if not given and _NOT_GONE.search(event["quote"]) and not _GONE.search(event["quote"]):
                return  # "heading for the door" hasn't left yet
            left_thing = re.compile(rf"\b(?:the|a|an|that|this|her|his)\s+(?:[a-z]+\s+){{0,2}}{_LEFT_THINGS}\s+"
                                    rf"{re.escape(name.split()[0])}\s+(?:had\s+|just\s+)?left\b", re.IGNORECASE)
            if not given and (left_thing.search(event["quote"]) or any(
                    event["quote"].strip(" .") in match.group(0) for match in left_thing.finditer(narration or ""))):
                return  # "the empty chair Maddie left": a thing she left (live, dec10k)
            if not given and _STEP_BACK.search(event["quote"]) and not _GONE.search(event["quote"]):
                return  # "steps back from the fence": still here
            if not given and _OUT_OF_SPOT.search(event["quote"]) \
                    and not _GONE.search(_OUT_OF_SPOT.sub("", event["quote"])):
                return  # "steps out of the huddle": still in the game
            if not given and _OFF_SEAT.search(event["quote"]) \
                    and not _DEPARTS.search(_OFF_SEAT.sub("", event["quote"])):
                return  # "steps off the stool": still in the room
        if kind in ("silent", "unavailable", "available"):
            self._set(name, "participation", kind, applied)
            if given:
                # "Alex is still stuck at work" labelled unavailable, with a place.
                place = self._place_for(event, here, narration, name)
                if place:
                    self._set(name, "location", place, applied)
            return
        if kind == "present" and given:
            place = self._place_for(event, here, narration, name)
            if place and not (here and self._scene_same(place, here)):
                kind = "arrive"     # "present" somewhere else is an arrival there
        if kind == "present":
            # Shown in this scene: fills in someone unplaced. Moving someone
            # recorded elsewhere takes an "arrive". With rooms, someone whose
            # room was unknown ("Apartment") is now known to be in this one.
            if info["location"] is None and here:
                self._set(name, "location", here, applied)
            elif self.strict and here and self._room_unknown(info["location"], here):
                self._set(name, "location", here, applied)
            elif getattr(self, "_user_moved", False) and here and not self._scene_same(info["location"], here):
                self._set(name, "location", here, applied)    # shown where the user just went
            elif info.get("inferred") and here and not self._scene_same(info["location"], here):
                self._set(name, "location", here, applied)    # a time skip only guessed where they were
            return
        if kind == "leave" and given and info["location"] \
                and self._room_unknown(info["location"], event["place"]):
            kind = "arrive"     # from "Eric's Apartment" into its bedroom: a room of it
        if kind in ("arrive", "leave") and given and info["location"] and self._destination(event["quote"]):
            target = self.resolve_location(event["place"], near=info["location"])
            if target and self._location_parts(target) == self._location_parts(info["location"]):
                return  # "walks into the bedroom" while already in it: nothing moves
        if kind == "leave" and given and info["location"] \
                and self._same_place(event["place"], info["location"]):
            event = {**event, "place": ""}  # the place they left, not where they went
        place = self._place_for(event, here, narration, name)
        if kind == "arrive":
            if place:
                self._set(name, "location", place, applied)
            return
        # leave: to a named place, or out of the scene to somewhere unknown.
        if not event["place"] or event["place"].casefold() in _HERE_WORDS:
            place = None
        # With rooms, the building alone ("Apartment", for a room the places
        # file doesn't list) is somewhere else than the room they left.
        if place and not (here and self._scene_same(place, here)):
            self._set(name, "location", place, applied)
        elif name != self.user_character_name and here and info["location"] is not None \
                and self._same_place(info["location"], here):
            self._set(name, "location", None, applied)

    def _shown_with_user(self, narration, before, frozen, applied):
        """The user's own narration showing a character in the scene ("Bonnie
        sits on Malik's bed, Malik at his desk") places them where the user
        is, when a time skip only guessed them elsewhere
        and nothing else in the message placed them. Live, dec10c: after the
        skip to Saturday night, "*Upstairs in Malik's room at the Pike house,
        ... Bonnie sits on Malik's bed*" left Bonnie "probably" in the Design
        District, and for six turns Eric's lines to her went to Malik. The
        model reads presence, but missed it; the words are plain enough for
        Python. Not a call, a text or a photo of them."""
        user = self.user_character_name
        here = self.state["characters"][user]["location"]
        if not here:
            return
        moved = {change["character"] for change in applied if change.get("location")}
        for name in self.character_names:
            info = self.state["characters"][name]
            was = before["characters"][name]
            if name in moved and was.get("inferred") and info["participation"] == "unavailable" \
                    and info["location"] and self._scene_same(info["location"], here):
                # Moved here by the message's own events, but still asleep
                # from the skip's guess (live, dec10e: Bonnie on Malik's bed
                # stayed "unavailable" and never spoke at the Pike house).
                self._set(name, "participation", "available", applied)
            if name in moved or name in frozen:
                continue
            if info["location"] is None or not info.get("inferred"):
                continue
            if info["location"] is not None and self._scene_same(info["location"], here):
                continue
            for sentence in _SENTENCE.split(narration):
                # "Bonnie and Maddie sit on opposite ends of the couch" shows
                # both (live, dec10e: Bonnie stayed at her own apartment).
                shown = any(re.search(rf"(?<!\w){re.escape(label)}(?!['’]s)(?:(?:\s*,\s*|\s*,?\s+and\s+)[A-Z][\w'’]*)*"
                                      rf"{_SHOWN_HERE}", sentence, re.IGNORECASE)
                            for label in self._labels(name))
                if shown and not _SHOWN_AWAY.search(sentence):
                    # Asleep at home was the skip's guess too (live, dec10d).
                    self._set(name, "participation", "available", applied)
                    self._set(name, "location", here, applied)
                    info.pop("inferred", None)
                    break

    def _comes_back(self, narration, frozen, applied):
        """The user's narration bringing someone back ("*Maddie comes back
        to the couch.*", "Maddie returns with the sodas") puts them in the
        user's room (error 90). The model's reading names a spot in the room
        ("couch"), which isn't a place, so nobody moved (live, dec10j: the
        words reached Maddie as a call into the kitchen). Coming back to a
        room or a place other than the user's is left to the reading."""
        here = self.state["characters"][self.user_character_name]["location"]
        if not here:
            return
        moved = {change["character"] for change in applied if change.get("location")}
        for name in self.character_names:
            info = self.state["characters"][name]
            if name in moved or name in frozen or info["participation"] == "unavailable" \
                    or (info["location"] and self._scene_same(info["location"], here)):
                continue
            for sentence in _SENTENCE.split(narration):
                if any(self._back_here(match, sentence, here) for label in self._labels(name)
                       for match in re.finditer(rf"(?<!\w){re.escape(label)}{_COMES_BACK}", sentence, re.IGNORECASE)):
                    self._set(name, "location", here, applied)
                    break

    def _back_here(self, match, sentence, here):
        """Whether a _COMES_BACK match brings someone to the user's room."""
        if _NOT_BACK_YET.search(sentence[:match.start()]) or _SHOWN_AWAY.search(sentence):
            return False
        toward = bool(re.match(r"(?:com|came|return|rejoin|get|got)", match.group("verb"), re.IGNORECASE))
        rest = sentence[match.end():]
        found = _BACK_TO.match(rest)
        if not found:
            return toward and not re.match(r"\s+(?:at|for|to|from\s+\w+ing)\b", rest, re.IGNORECASE)
        wanted = found.group("place").strip()
        bare = re.sub(r"^(?:the|our|a|an)\s+", "", wanted, flags=re.IGNORECASE).casefold()
        if re.match(r"(?:me|us|the\s+(?:others|group|rest))\b", wanted, re.IGNORECASE):
            return True
        if re.match(r"(?:my|his|her|their)\b", wanted, re.IGNORECASE):
            return False            # "her desk": a spot or a room of her own
        people = self._names_in(wanted, self.all_character_names)
        if people:
            return all(self.state["characters"][name]["location"]
                       and self._scene_same(self.state["characters"][name]["location"], here) for name in people)
        if self.places:
            listed = self.places.canonical(wanted, near=here) or self.places.canonical(bare, near=here)
            if listed:
                return self._scene_same(listed, here)
        if _ROOM_WORD.match(bare):
            return self._location_parts(here)[-1] == bare
        if bare in IN_ROOM_SPOTS or bare.split()[-1] in IN_ROOM_SPOTS:
            entry = (self.places.entry(here) if self.places else None) or {}
            about = f"{entry.get('summary') or ''} {entry.get('details') or ''}".casefold()
            return toward or bare.split()[-1] in about
        return False

    def _at_default_place(self, narration, before, frozen, applied):
        """The user's narration saying where people are or go, by a kind of
        place with a default ("Eric, Bonnie and Maddie are at a hotel"),
        moves everyone it names, even those the reading left out (error 94:
        _default_place_in only runs for the people the model read there)."""
        user = self.user_character_name
        start = before["characters"][user]["location"]
        moved = {change["character"] for change in applied if change.get("location")}
        for sentence in _SENTENCE.split(narration):
            for match in _A_KIND_PLACE.finditer(sentence):
                lead = sentence[:match.start()]
                place = self._default_place_in(match.group(0), sentence)
                if not place or not _BE_OR_GO.search(lead) or _NOT_DONE.search(lead) or _NOT_BACK_YET.search(lead) \
                        or re.search(r"\b(?:would|could|should|will|tomorrow|someday)\b", lead, re.IGNORECASE):
                    continue
                names = list(self._names_in(lead, self.all_character_names))
                if re.search(r"\bI\b", lead):
                    names.append(user)
                if _WE.search(lead):
                    names += [user] + [name for name in self.character_names if start
                                       and before["characters"][name]["location"]
                                       and self._scene_same(before["characters"][name]["location"], start)
                                       and before["characters"][name]["participation"] != "unavailable"]
                for name in dict.fromkeys(names):
                    now = self.state["characters"][name]["location"]
                    near = self.places.canonical(match.group(1), near=now) if now else None
                    if name in frozen or name in moved or (now and perception.same_building(now, near or place)):
                        continue
                    self._set(name, "location", place, applied)

    def _user_into_shared_room(self, applied):
        """The user's own scene-setting puts them in a building, room unknown,
        and shows the others in one shared room of it: the user is there with
        them. Live, Dec 9 (dec9a_spoken_exit.txt): "*Thursday night at my
        apartment. Bonnie, Maddie and Malik are in the living room...*" left
        Eric in "Eric's Apartment", hearing their talk only as noise, and
        /continue found nobody with him. Not into a bedroom, a bathroom or a
        room someone owns ("*I get home. Maddie is in her room.*")."""
        user = self.user_character_name
        mine = self.state["characters"][user]["location"]
        if not mine or len(self._location_parts(mine)) != 1:
            return
        rooms = set()
        for change in applied:
            name, where = change["character"], change.get("location")
            if name == user or not where:
                continue
            if len(self._location_parts(where)) < 2:
                if self._same_place(where, mine):
                    # Someone shown in the building, room unknown ("Maddie
                    # takes the empty chair by the window"; live, dec10v,
                    # where Eric followed Bonnie alone onto the balcony):
                    # not everyone is in that one room.
                    return
                continue
            if perception.same_building(where, mine):
                rooms.add(where)
        if len(rooms) != 1:
            return
        room = next(iter(rooms))
        entry = self.places.entry(room) if self.places else None
        if (entry and entry.get("owner")) or _PRIVATE_ROOM.search(self._location_parts(room)[-1]):
            return
        self._set(user, "location", room, applied)

    # ----- spoken exits ------------------------------------------------------

    def _spoken_exit(self, speaker, segments, before, here, narration, applied):
        """A character's own spoken exit, when nothing else in the message
        moved them: "I'm heading out" takes them out of the scene, "I'm
        heading home" home (the places file) and "I'm off to the library"
        there, as the same words in narration would; "I'm going to bed" to
        their own room in the building they're in, or a guest staying over
        to its spare room, else out of the scene. presence.spoken_exit
        decides what counts as an exit. Returns the leave event applied (the
        sentence is its quote), or None."""
        found = stage.spoken_exit(segments, speaker)
        if not found:
            return None
        info = self.state["characters"][speaker]
        was = before["characters"].get(speaker) or {}
        if info["location"] != was.get("location") \
                or (info["participation"] == "unavailable" and was.get("participation") != "unavailable"):
            return None     # the narration moved them, or put them to sleep: that stands
        location = info["location"]
        quote = found["quote"]
        event = {"who": "I", "names": [speaker], "kind": "leave", "place": "", "quote": quote}
        if found["to"] == "bed":
            room = self._bed_for(speaker, location)
            if location and ((room and self._location_parts(room) == self._location_parts(location))
                             or (not room and self._sleeping_room(location))):
                return None     # already where they sleep
            room = room or self._spare_room(location)
            self._set(speaker, "location", room, applied)
            return {**event, "place": room or ""}
        if found["to"] == "home" and self.places and self.places.home_of(speaker):
            home = self.places.home_of(speaker)
            if location and perception.same_building(location, home):
                return None     # already home
            event["place"] = home
        elif not self._destination(quote):
            event["place"] = self._spoken_place(quote, location or here) or ""
        self._apply(speaker, event, here, f"{narration} {quote}".strip(), applied)
        if location is not None and self.state["characters"][speaker]["location"] == location:
            return None     # it didn't move them ("to the kitchen" while in it)
        return event

    def _bed_for(self, name, location):
        """Their own room in the building `location` is in (places file): a
        room they own, or one whose name or alias says it's theirs ("Bonnie
        and Maddie's room" at the team hotel). None if none, or several."""
        first = name.split()[0]

        def theirs(entry, names):
            owner = (entry.get("owner") or "").split()
            return (bool(owner) and owner[0].casefold() == first.casefold()) \
                or any(re.search(rf"\b{re.escape(first)}\b.*['’]s\s+(?:bed)?room\b", text, re.IGNORECASE)
                       for text in names)

        return self._one_room(location, theirs)

    def _spare_room(self, location):
        """The one guest or spare room of the building `location` is in, for
        a guest staying over (Eric's spare room); else None."""
        return self._one_room(location, lambda entry, names: not entry.get("owner") and any(
            re.search(r"\b(?:guest|spare)\b", text, re.IGNORECASE) for text in names))

    def _one_room(self, location, fits):
        if not self.places or not location:
            return None
        found = []
        for label in self.places.rooms_of(location):
            entry = self.places.entry(label) or {}
            if fits(entry, [entry.get("name") or "", *(entry.get("aliases") or [])]):
                found.append(label)
        found = list(dict.fromkeys(found))
        return self.places.checked(found[0]) if len(found) == 1 else None

    def _sleeping_room(self, location):
        """Whether `location` is a room people sleep in: one someone owns, a
        bedroom, a guest, spare or hotel room, a dorm room."""
        parts = self._location_parts(location)
        if len(parts) < 2:
            return False
        entry = (self.places.entry(location) if self.places else None) or {}
        names = [parts[-1], entry.get("name") or "", *(entry.get("aliases") or [])]
        return bool(entry.get("owner")) or any(_SLEEPING_ROOM.search(text) for text in names)

    def _spoken_place(self, quote, near):
        """A known place a spoken exit names by its proper name ("I'm heading
        to the Rat"), which _destination doesn't read; else None."""
        for match in re.finditer(r"\b(?:to|into|toward|towards)\s+((?:the\s+)?[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,3})",
                                 quote or ""):
            phrase = match.group(1)
            if (self.places and self.places.canonical(phrase, speaker=self._speaker, near=near)) \
                    or self.match_location(phrase, near=near):
                return phrase
        return None

    def _mark_asleep(self, resolved, narration, frozen, applied):
        """Characters the narration says are asleep are unavailable, when
        the model's events say nothing about whether they can talk."""
        if not narration:
            return
        decided = {name for name, event in resolved
                   if event["kind"] in ("silent", "unavailable", "available")}
        for name in self.character_names:
            if name in frozen or name in decided:
                continue
            if self.state["characters"][name]["participation"] == "unavailable":
                continue
            if any(re.search(rf"\b{re.escape(label)}{_ASLEEP}", narration, re.IGNORECASE)
                   for label in self._labels(name)):
                self._set(name, "participation", "unavailable", applied)

    def _join(self, speaker, here, applied):
        """An unplaced character who speaks in a scene is in it now (they
        answered someone calling them by name). Not called for a speaker
        whose own message moved them: "*Bonnie slips out of the room.*"
        leaves her unplaced, not back in the room."""
        if speaker not in self.character_names or not here:
            return
        if self.state["characters"][speaker]["location"] is None:
            self._set(speaker, "location", here, applied)

    # ----- doors and eavesdropping (perception.py) ---------------------------

    def _follow_doors(self, speaker, narration, before, resolved, frozen, applied):
        """Doors opened or closed, and eavesdropping, from the narration's own
        words. A door's state goes in "rooms"; someone listening at a door
        gets "listening" (that room), which ends when they move, stop, or
        are in that room. A listener stands outside the room (Eric, Dec 8),
        and someone inside opening the door catches them ("caught_listening").
        Door notes are in self.room_changes, for /debug; the only moves here
        (a listener kept outside, a caught one in the doorway) go in `applied`."""
        people = self.state["characters"]
        for name, info in people.items():
            moved = (before["characters"].get(name) or {}).get("location") != info.get("location")
            caught = info.get("caught_listening")
            if caught:
                caught["left"] = int(caught.get("left") or 1) - 1
                if caught["left"] <= 0 or moved:
                    info.pop("caught_listening", None)
            spot = info.get("listening")
            if not spot:
                continue
            if moved or (info.get("location") and perception.same_room(info["location"], spot)):
                info.pop("listening", None)
                self.room_changes.append(f"{name} stops listening at {perception.room_name(spot)}")
        if not narration.strip():
            return
        leavers = {name for name, event in resolved if event["kind"] == "leave"}
        for sentence in (part.strip() for part in _SENTENCE.split(narration)):
            if sentence:
                self._doors_in(sentence, speaker, before, leavers, applied)
                self._listening_in(sentence, speaker, frozen, before, applied)

    @staticmethod
    def _negated(sentence, start):
        """Whether the words just before `start`, in the same clause, say it
        didn't happen ("doesn't close the door", "without closing it")."""
        clause = re.split(r"[,;:—–]", sentence[:start])[-1][-25:]
        return bool(_NOT_DONE.search(clause))

    def _actor(self, sentence, start, speaker):
        """Who does what the words at `start` say: the first person named
        before them, or "I"/"we" (the speaker), or else the speaker."""
        lead = sentence[:start]
        found = []
        for name in self.all_character_names:
            for label in self._labels(name):
                match = re.search(rf"\b{re.escape(label)}\b", lead, re.IGNORECASE)
                if match:
                    found.append((match.start(), name))
        if speaker in self.state["characters"]:
            match = re.search(r"\b(?:I|we|We)\b", lead)
            if match:
                found.append((match.start(), speaker))
        if found:
            return min(found)[1]
        return speaker if speaker in self.state["characters"] else None

    def _rooms_near(self, place):
        """The rooms of `place`'s building: the places file's, those on
        record and those with a door state, one label each."""
        parts = self._location_parts(place)
        if not parts:
            return []
        labels = list(self.places.rooms_of(place)) if self.places else []
        labels += [label for label in [*self.recorded_locations(), *self.state.get("rooms", {})]
                   if len(self._location_parts(label)) > 1 and self._location_parts(label)[0] == parts[0]]
        seen, rooms = set(), []
        for label in labels:
            key = tuple(self._location_parts(label))
            if key not in seen:
                seen.add(key)
                rooms.append(label)
        return rooms

    def _room_in(self, text, place):
        """The one room of `place`'s building that `text` names: its name
        ("Bedroom 1", "the kitchen door"), an alias, or its owner's door or
        room ("Bonnie's door"; without a places file, the room Bonnie is
        in). None when it names none, or more than one."""
        rooms = self._rooms_near(place)
        found = []
        for label in rooms:
            entry = self.places.entry(label) if self.places else None
            names = [perception.room_name(label), *((entry or {}).get("aliases") or [])]
            if any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE) for name in names if name):
                found.append(label)
        for name in self.all_character_names:
            if not any(re.search(rf"\b{re.escape(label)}['’]s\s+(?:[\w-]+\s+)?(?:door|room|bedroom)\b", text,
                                 re.IGNORECASE) for label in self._labels(name)):
                continue
            owned = [label for label in rooms
                     if (((self.places.entry(label) if self.places else None) or {}).get("owner") or "").casefold()
                     in {name.casefold(), name.split()[0].casefold()}]
            location = self.state["characters"][name]["location"]
            if not owned and location and any(perception.same_room(location, label) for label in rooms):
                owned = [next(label for label in rooms if perception.same_room(location, label))]
            found += owned
        found = list(dict.fromkeys(found))
        return found[0] if len(found) == 1 else None

    def _room_stated(self, quote, near):
        """The one room an event's own words put someone in ("are in the
        kitchen", "on the couch in the living room", "in Bonnie's room"), or
        None. Only with rooms told apart; the rooms are those of `near`'s
        building, or with no scene yet, every room in the places file."""
        if not quote or not self.strict:
            return None
        if near:
            rooms = self._rooms_near(near)
        else:
            rooms = [label for label in (self.places.labels() if self.places else [])
                     if len(self._location_parts(label)) > 1]
        # "on the back patio", "at the kitchen table" (live, dec8e: the
        # Backyard's alias "the back patio" was missed); not "at the
        # bathroom door", which is outside it.
        # "have escaped to the kitchen" too (live, dec10g: Eric, Bonnie and
        # Maddie stayed in "Pike House" with no room).
        prep = (r"\b(?:in|inside|on|out\s+on|at|into|(?:escaped|went|gone|moved|retreated|slipped|headed|heads|"
                r"walks|walked|steps|stepped|wanders|wandered)\s+(?:out\s+|over\s+|back\s+)?to)\s+(?:the\s+)?")
        found = []
        for label in rooms:
            entry = (self.places.entry(label) if self.places else None) or {}
            for room in [perception.room_name(label), *(entry.get("aliases") or [])]:
                room = re.sub(r"^the\s+", "", room or "", flags=re.IGNORECASE)
                if room and re.search(prep + rf"{re.escape(room)}(?!\w)(?!\s+door)", quote, re.IGNORECASE):
                    found.append(label)
            owner = entry.get("owner")
            if owner and re.search(prep + rf"{re.escape(owner.split()[0])}['’]s\s+(?:bed)?room\b", quote, re.IGNORECASE):
                found.append(label)
        found = list(dict.fromkeys(found))
        return found[0] if len(found) == 1 else None

    def _door_named(self, text, place):
        """The one room of `place`'s building whose door `text` names: "the
        kitchen door", "Bedroom 1's door", "the door to Bedroom 1", "Bonnie's
        door" (her room in the places file, or the room she's in). None when
        it names none, or more than one. A room named on its own ("slips out
        to the kitchen") isn't its door."""
        rooms = self._rooms_near(place)
        found = []
        for label in rooms:
            entry = self.places.entry(label) if self.places else None
            for name in [perception.room_name(label), *((entry or {}).get("aliases") or [])]:
                pattern = re.escape(name)
                if name and re.search(rf"(?<!\w){pattern}(?:['’]s)?\s+door\b"
                                      rf"|\bdoor\s+(?:to|of|into)\s+(?:the\s+)?{pattern}(?!\w)", text, re.IGNORECASE):
                    found.append(label)
        for name in self.all_character_names:
            if not any(re.search(rf"\b{re.escape(label)}['’]s\s+(?:bed)?(?:room\s+)?door\b", text, re.IGNORECASE)
                       for label in self._labels(name)):
                continue
            owned = [label for label in rooms
                     if (((self.places.entry(label) if self.places else None) or {}).get("owner") or "").casefold()
                     in {name.casefold(), name.split()[0].casefold()}]
            location = self.state["characters"][name]["location"]
            if not owned and location:
                owned = [label for label in rooms if perception.same_room(location, label)][:1]
            found += owned
        found = list(dict.fromkeys(found))
        return found[0] if len(found) == 1 else None

    def _has_door(self, room):
        """Whether a room can have its door opened or closed: a room of a
        building ("Apartment / Kitchen"), with a door in the places file when
        the file lists that building's rooms."""
        if not room or len(self._location_parts(room)) < 2:
            return False
        if self.places and self.places.rooms_of(room):
            return self.places.checked(room) == room and self.places.door_default(room) is not None
        return True

    def _doors_in(self, sentence, speaker, before, leavers, applied):
        """Door changes in one sentence of narration. The door is the one the
        sentence names ("Bedroom 1's door"), or else the actor's: the room
        they left when they leave ("eases the door shut behind her"),
        otherwise the room they're in. Someone inside opening a door catches
        whoever is listening at it (_caught)."""
        found = []
        for state, pattern in (("closed", _DOOR_SHUT), ("open", _DOOR_OPEN)):
            for match in pattern.finditer(sentence):
                if "door" not in sentence[:match.end()].casefold() or self._negated(sentence, match.start()):
                    continue
                found.append((match.start(), state))
        for start, state in sorted(found):
            actor = self._actor(sentence, start, speaker)
            now = self.state["characters"][actor]["location"] if actor else None
            was = before["characters"][actor]["location"] if actor else None
            near = now or was or self.active_location()
            room = self._door_named(sentence, near) if near else None
            if room is None:
                # The room they left: a "leave" event, or (whatever kind the
                # model gave the move, e.g. "arrive" in the kitchen) a move
                # this message with the door shut "behind" them.
                moved = bool(was) and now != was
                behind = moved and re.search(r"\bbehind\b", sentence, re.IGNORECASE)
                room = was if (was and (actor in leavers or behind)) else (now or was)
            if self._has_door(room):
                self._set_door(room, state)
                if state == "open" and actor and was and perception.same_room(was, room):
                    self._caught(room, actor, applied)

    def _set_door(self, room, state):
        rooms = self.state.setdefault("rooms", {})
        if perception.door(room, self.state, self.places) == state:
            return
        key = next((label for label in rooms if perception.same_room(label, room)), room)
        rooms.setdefault(key, {})["door"] = state
        self.room_changes.append(f"{perception.room_name(room)} door {state}")

    def _caught(self, room, opener, applied):
        """Someone inside `room` (`opener`) opened its door: whoever was
        listening at it is caught (Eric, Dec 8). They stop listening, and
        everyone involved is told for a few messages (describe_for). If the
        opener stays in the room, the listener is face to face with them in
        the doorway, so they count as in the room from now on; if the opener
        came out past them, they stay where they were."""
        people = self.state["characters"]
        for name, info in people.items():
            if name == opener or not info.get("listening") or not perception.same_room(info["listening"], room):
                continue
            info.pop("listening", None)
            where = people[opener]["location"]
            if where and perception.same_room(where, room):
                self._set(name, "location", where, applied)
            info["caught_listening"] = {"room": room, "by": opener, "left": CAUGHT_FOR}
            self.room_changes.append(f"{opener} opens the door of {perception.room_name(room)} "
                                     f"and catches {name} listening")

    def _listening_in(self, sentence, speaker, frozen, before, applied):
        """Someone starting or stopping to listen at a door in one sentence.
        The room is the one the sentence names, or the room of the people it
        names, or the only other room of the building with anyone in it.
        The listener is outside that room (Eric, Dec 8), whatever the scene
        call made of the words: "presses his ear to Bonnie's door" can come
        back as going in, as a place called "Bonnie's door", or as leaving
        (_listening_spot)."""
        people = self.state["characters"]
        user = self.user_character_name
        for match in _STOP_LISTENING.finditer(sentence):
            actor = self._actor(sentence, match.start(), speaker)
            if actor and people[actor].pop("listening", None):
                self.room_changes.append(f"{actor} stops listening")
        for match in _LISTEN.finditer(sentence):
            if self._negated(sentence, match.start()):
                continue
            actor = self._actor(sentence, match.start(), speaker)
            if not actor or actor in frozen or (actor == user and speaker != user):
                continue
            now = people[actor]["location"]
            was = (before["characters"].get(actor) or {}).get("location")
            # Where they were is the best guide to the building: where the
            # scene call put them may be the room itself, "Bonnie's door", or nowhere.
            place = next((spot for spot in (was, now) if spot and self._rooms_near(spot)), None) or was or now
            if not place:
                continue
            own = was or now
            others = lambda label: (perception.same_building(label, place)
                                    and not perception.same_room(label, own))
            named = [self._door_named(sentence, place), self._room_in(sentence[match.start():], place),
                     self._room_in(sentence, place)]     # "creeps up to Bedroom 1 and listens at the door"
            target = next((room for room in named if room and others(room)), None)
            if target is None:
                rooms = []
                for name in self._names_in(sentence[match.start():]):
                    location = people[name]["location"]
                    if name != actor and location and others(location):
                        rooms.append(location)
                if len({tuple(self._location_parts(room)) for room in rooms}) == 1:
                    target = rooms[0]
            if target is None:
                rooms = [info["location"] for name, info in people.items()
                         if name != actor and info["location"] and others(info["location"])
                         and len(self._location_parts(info["location"])) > 1]
                if len({tuple(self._location_parts(room)) for room in rooms}) == 1:
                    target = rooms[0]
            if target and others(target):
                spot = self._listening_spot(target, now, was, sentence)
                if perception.in_large_building(target, self.places) and not _HALL.search(perception.room_name(spot)):
                    continue    # a hotel: only at the door, from the hallway (Eric, Dec 10)
                if spot != now:
                    self._set(actor, "location", spot, applied)
                if people[actor].get("listening") != target:
                    people[actor]["listening"] = target
                    self.room_changes.append(f"{actor} listening at {perception.room_name(target)}")

    def _listening_spot(self, target, now, was, sentence):
        """Where someone listening at `target`'s door stands: outside it, in
        its building. Another room of the building the narration just took
        them to (a hallway on file) stands; listening through a wall (no door
        named) is from where they are; at the door, it's the building's
        hallway on file, or the building with the room unknown ("Apartment")."""
        def outside(spot):
            return bool(spot) and len(self._location_parts(spot)) > 1 \
                and perception.same_building(spot, target) and not perception.same_room(spot, target)

        if now != was and outside(now):
            return now
        if not re.search(r"\bdoor\b", sentence, re.IGNORECASE):
            for spot in (now, was):
                if outside(spot):
                    return spot
        hall = next((room for room in self._rooms_near(target)
                     if _HALL.search(perception.room_name(room)) and outside(room)), None)
        return hall or target.split("/")[0].strip()

    def rooms_summary(self):
        """Door states and who is listening at a door, for /scene. "" before
        rooms (scene state version 2) or when there is nothing to say. Only
        the buildings someone is in: a story's places file can list a dozen
        bathrooms."""
        if not self.strict:
            return ""
        lines = []
        occupied = {self._location_parts(info["location"])[0].casefold()
                    for info in self.state["characters"].values()
                    if info.get("location") and self._location_parts(info["location"])}
        doors = {}
        for room in dict.fromkeys([*self.places.labels(), *sorted(self.state.get("rooms", {}))]):
            parts = self._location_parts(room)
            state = perception.door(room, self.state, self.places)
            if state and parts and parts[0].casefold() in occupied:
                building = room.split("/")[0].strip()
                doors.setdefault(building.casefold(), (building, []))[1].append(
                    f"{perception.room_name(room)} {state}")
        for building, listed in doors.values():
            lines.append(f"Doors ({building}): " + ", ".join(listed))
        for name, info in self.state["characters"].items():
            if info.get("listening"):
                lines.append(f"{name} is listening at the door of {info['listening']}")
        return "\n".join(lines)

    def describe_for(self, viewer, focus_location=None):
        """The scene as `viewer` can see it, for their turn prompt
        (perception.py): where they are and who is in the room with them.
        Anyone else is only "not with you", with no location. While the
        user's location is unknown, everyone is together. `viewer` None is
        an off-screen scene's narrator. A thread from before rooms gets
        describe()."""
        if not self.strict:
            return self.describe()
        people = self.state["characters"]
        user = self.user_character_name
        offscreen = focus_location is not None
        together = not offscreen and self.active_location() is None
        place = (people.get(viewer) or {}).get("location") if viewer else None
        place = place or focus_location
        if viewer == user:
            lines = [f"{user} (the user character): {place or 'location not established yet'}"]
            you = user
        elif viewer:
            lines = [f"{viewer} (you): {place or 'location not established yet'}"]
            you = "you"
        else:
            lines = [f"Off-screen scene: {place}"]
            you = None
        for name in self.all_character_names:
            if name == viewer or (offscreen and name == user):
                continue
            info = people[name]
            label = f"{name} (the user character)" if name == user else name
            here = together or bool(place and info["location"] and perception.same_room(info["location"], place))
            if here:
                status = f"here with {you}" if you else "here"
                if info["participation"] == "unavailable":
                    status = "here, unavailable (asleep or out of it)"
                elif info["participation"] == "silent":
                    status += "; silent"
            elif offscreen:
                status = "not here"
            else:
                status = f"not with {you}; can answer only if called by name"
            lines.append(f"- {label}: {status}")
        lines += self._caught_lines(viewer, place, together, you)
        seating = self.seating(place) if place and not together else {}
        if seating:
            lines.append(car_seats.seating_note(seating, place, car_seats.layout(place, self.places), user))
        return "\n".join(lines)

    def _caught_lines(self, viewer, place, together, you):
        """Who was just caught listening at a door, for the people involved:
        the listener, whoever opened the door, and anyone in that room."""
        people = self.state["characters"]
        lines = []
        for name in self.all_character_names:
            caught = (people.get(name) or {}).get("caught_listening")
            if not caught:
                continue
            room, by = caught.get("room"), caught.get("by")
            involved = viewer in (name, by) or together \
                or bool(place and room and perception.same_room(place, room))
            if not involved:
                continue
            who = you if viewer == name and you else name
            opener = you if viewer == by and you else by
            lines.append(f"Just now: {opener} opened the door of {perception.room_name(room)} "
                         f"and caught {who} listening outside it.")
        return lines

    @staticmethod
    def _parse_header(header):
        """(place, time skip) for a scene-header sentence ("Saturday, the home
        opener." gives ("Home Opener", True)), or None when the sentence is
        a beat rather than a header. The place is "" when only the time is
        given ("Second half.")."""
        text = header.strip().rstrip(".!?").strip()
        if not text or ":" in text or ";" in text or len(text.split()) > 12:
            return None
        parts = []
        for segment in text.split(","):
            parts += [part.strip() for part in _HEADER_SPLIT.split(segment.strip(), maxsplit=1) if part.strip()]
        place, skip = "", False
        timed = any(_HEADER_TIME.match(part) for part in parts)
        opening = text.split()[0]
        for part in parts:
            if part.casefold() == "back":
                continue    # "Back at the apartment." (it was a place called "Back")
            if part.casefold() == "meanwhile":
                return None     # a cut-away from the user's scene, not where the user is
            if _HEADER_TIME.match(part):
                skip = skip or bool(_HEADER_SKIP.match(part) or _TIME_SKIP.search(part))
                continue
            if _HEADER_IDIOM.match(part):
                return None     # "In the meantime, the rain picks up." is a beat
            match = _HEADER_PLACE.match(part)
            words = part.split()
            opener = words[0].casefold() in {"at", "in", "inside", "outside", "by", "near", "on", "back",
                                             "the", "a", "an"}
            lone = len(words) == 1 and words[0].casefold() in _HEADER_LONE_PLACES
            proper = all(word[0].isupper() for word in words if word.casefold() not in {"of", "the", "and", "&"})
            if not match or not (opener or lone or proper) or len(words) > 6 \
                    or any(word.casefold() in _HEADER_VERBS for word in words):
                return None
            label = re.split(r"\s+(?:in|at|on|near|by)\s+", match.group("place"), maxsplit=1)[0]
            if label.startswith("The ") and len(label.split()) > 1 and label.split()[1].islower():
                label = label[4:]
            if not (_HEADER_PREP.match(part) or lone):
                # "the film room", "the home opener", "Hecht" after a time: a
                # place, an event or a name. Not "The lights flicker.",
                # "Rain." or "Back with the group." (a capital that only
                # opens the sentence names nothing).
                named = any(word[0].isupper() for word in label.split()
                            if word.casefold() not in {"the", "a", "an", "of", "and", "&"}
                            and (timed or word != opening))
                if label.split()[-1].casefold() not in _HEADER_NOUNS and not named:
                    return None
            if not place:
                place = label if any(c.isupper() for c in label) else label.title()
        return place, skip

    def _scene_header(self, segments):
        """(header sentence, (place, time skip)) when a message opens with a
        scene header, else None."""
        first = segments[0] if segments else {}
        if first.get("type") != "narration":
            return None
        header = re.split(r"(?<=[.!?])\s", first["text"].strip(), maxsplit=1)[0]
        names = [name.casefold() for name in self.all_character_names]
        # A name in a place's name ("Eric's apartment", "Malik's room") isn't
        # someone acting (live, dec10c: "*The next evening, at Eric's
        # apartment.*" and "*Eric's apartment, film night.*" left everyone in
        # the Pike house kitchen for the rest of the run).
        if any(re.search(rf"\b{re.escape(name)}\b(?!['’]s\b)", header.casefold()) for name in names):
            return None  # "Jordan steps outside…" is an action, not a header
        if re.search(r"\b(?:i|we|he|she|they)\b", header, re.IGNORECASE):
            return None  # "She storms out to the parking lot." is an action too
        parsed = self._parse_header(header)
        if parsed is None:
            # "The two of them head to the locker room." is a beat, but
            # "In the tunnel, Dana holds up her phone." can set the scene
            return self._lead_place(header)
        return header, parsed

    def _lead_place(self, header):
        """(lead, (place, False)) when a beat opens with a place the story
        knows: "*In the tunnel, Dana Kim holds up her phone*" right after
        Bonnie headed for the tunnel, "*At the Rat, the quiz has started*"
        with the Rat in the places file. The lead alone is the header then,
        so a place the rest of the sentence names isn't taken for it. Not
        "in the meantime" or "at last", which name no place the story knows;
        not a spot ("at the counter"); and not the building the user is in
        or a room of it ("in the kitchen, the kettle whistles", from the
        living room, is what they hear; moves inside a building are the
        events' and _led_along's)."""
        match = _LEAD_PLACE.match(header.strip())
        if not match:
            return None
        lead = match.group(0).strip()
        parsed = self._parse_header(lead)
        if not parsed or not parsed[0] or parsed[1]:
            return None
        place = parsed[0]
        if place.casefold() in IN_ROOM_SPOTS or place.split()[-1].casefold() in IN_ROOM_SPOTS:
            return None
        user = self.user_character_name
        was_at = self.state["characters"][user]["location"]
        listed = self.places.canonical(place, speaker=user, near=was_at) if self.places else None
        known = listed or self.match_location(place, near=was_at)
        if not known:
            return None
        if was_at and perception.same_building(known, was_at) \
                and self._location_parts(known) != self._location_parts(was_at):
            return None     # (where they are now is fine: their own "I head in" already moved them)
        return lead, parsed

    def _header_building(self, segments):
        """The building of the places file a scene header names ("*Saturday
        at my apartment.*" from Eric: "Eric's Apartment"), or None."""
        found = self._scene_header(segments) if self.places else None
        if not found or not found[1][0]:
            return None
        listed = self.places.canonical(found[1][0], speaker=self.user_character_name)
        return listed.split("/")[0].strip() if listed else None

    def _follow_scene_header(self, segments, applied, frozen, places=(), before=None):
        """The user narrates their own scene. A message that opens with a
        scene header ("*That evening at The Rat, the campus bar.*", "*Next
        morning, the film room.*", "*Saturday, the home opener.*") puts the
        user there, even when it only says who else is there, and the place
        comes from the header itself when the model gives none.

        Who comes along: the characters the message names (not "without
        Taylor"), or, when it names nobody, with "both of them", "they" or
        "everyone", the people who were with the user. Nobody else follows the user to a new place.
        At the user's opening nobody is with them yet, so only the people
        it names come (Eric, Dec 9, error 49).
        After a time skip ("next morning", "that evening", a weekday) the
        others keep their places here; time_skip.py then places them
        plausibly (ROADMAP task 15, which replaced the Dec 7 rule that
        unplaced them)."""
        found = self._scene_header(segments)
        if found is None:
            return []
        header, parsed = found
        user = self.user_character_name
        # The places file first: a recorded label sharing one word ("Bonnie's
        # Apartment" for "at Eric's apartment") isn't the place the header
        # names (live, dec10d: Eric went to Bonnie's apartment for film night).
        place = None
        if self.places and parsed[0] and self.places.canonical(
                parsed[0], speaker=user, near=self.state["characters"][user]["location"]):
            place = parsed[0]
        candidates = [c["location"] for c in applied if c.get("location")] + list(places)
        if place is None:
            place = next((label for label in candidates if self._named_in(label, header)), None)
        if place is None:
            place = next((loc for loc in self.known_locations() if self._named_in(loc, header)), None)
        if place is None and parsed[0]:
            place = parsed[0]
        if place is None:
            return []
        changes = []
        user = self.user_character_name
        moved = {c["character"] for c in applied if c.get("location")}
        was_at = self.state["characters"][user]["location"]
        if was_at and not parsed[1] and place.split()[-1].casefold() in _HEADER_EVENTS \
                and not (self.places and self.places.canonical(place, speaker=user, near=was_at)) \
                and not any(self._same_place(place, known) for known in self.known_locations()):
            place = was_at     # an event with no time skip happens where the user is
        # A place of the story's places file by its label ("*Saturday at my
        # apartment.*" from Eric is "Eric's Apartment", "the Pike house" is
        # "Pike House"), else the recorded label it means.
        listed = self.places.canonical(place, speaker=user, near=was_at) if self.places else None
        listed = listed or self._listed_within(place, user, was_at)
        if listed and len(self._location_parts(listed)) == 1 and self.places.rooms_of(listed):
            # "... crammed onto the couches in the living room": the room
            # of that building a sentence naming the user puts them in.
            for sentence in _SENTENCE.split(" ".join(s["text"] for s in segments if s.get("type") == "narration")):
                if self._named_in(user, sentence) or re.search(r"\b(?:I|we|us)\b", sentence):
                    room = self._room_stated(sentence, listed)
                    if room:
                        listed = room
                        break
        if listed:
            place = self.places.checked(listed)
        elif user not in moved:
            place = self.resolve_location(place, near=was_at)
            checked, why = self.sensible_place(place)
            if why:
                # "*Friday, the scrimmage.*" (error 59, Eric, Dec 10): an event
                # is at the place the places file holds it ("events"), else
                # where the user is; a spot or a person is where the user is.
                held = self.places.event_place(place) if why.startswith("an event") and self.places else None
                self.room_changes.append(f"\"{place}\" is {why}" + (f": {held}" if held else ""))
                place = held or was_at
                if not place:
                    return changes
            else:
                place = checked
        if user not in moved and not self._scene_same(self.state["characters"][user]["location"] or "", place):
            self.state["characters"][user]["location"] = place
            self.state["characters"][user].pop("inferred", None)
            changes.append({"character": user, "location": place})

        narration = " ".join(s["text"] for s in segments if s.get("type") == "narration")
        coming = [name for name in self._names_in(narration)
                  if name in self.character_names and not self._said_absent(name, narration)
                  and not self._only_in_left_thing(name, narration)]
        if not coming and (_PLURAL.search(narration) or _EVERYONE.search(narration) or _WE.search(narration)):
            # "both of them" with nobody named: the people who were with the
            # user before this message (the user's own "I head to the
            # tunnel" may already have moved them).
            with_user = (before or self.state)["characters"][user]["location"]
            for name in self.character_names if with_user else ():
                location = self.state["characters"][name]["location"]
                if location and self._scene_same(location, with_user):
                    coming.append(name)
        for name in dict.fromkeys(coming):
            # Frozen characters come too: a header sets the scene, it doesn't
            # move anyone, and someone refusing what Eric proposes there
            # ("Armband swap. Bonnie, your half.") is still in it.
            info = self.state["characters"][name]
            if name in moved or info["participation"] == "unavailable":
                continue
            theirs = place
            if self.places and len(self._location_parts(place)) == 1 and self.places.rooms_of(place):
                # "Bonnie walks to the balcony overlooking Biscayne Bay" in the
                # header (live, dec10u): the room their own sentence names.
                for sentence in re.split(r"(?<=[.!?;])\s+", narration):
                    if self._named_in(name, sentence):
                        room = self._room_stated(sentence, place)
                        if room:
                            theirs = room
                            break
            if info["location"] is not None and self._scene_same(info["location"], theirs):
                continue
            info["location"] = theirs
            info.pop("inferred", None)
            changes.append({"character": name, "location": theirs})
        return changes

    def _only_in_left_thing(self, name, narration):
        """Whether every mention of `name` in `narration` is in something
        they left behind ("the empty chair Malik left": live, dec10u, where
        it brought Malik into Eric's apartment; error 91 the other way)."""
        first = re.escape(name.split()[0])
        left = re.compile(rf"\b(?:the|a|an|that|this|her|his)\s+(?:[a-z]+\s+){{0,2}}{_LEFT_THINGS}\s+"
                          rf"{first}\s+(?:had\s+|just\s+)?left\b", re.IGNORECASE)
        mentions = len(re.findall(rf"\b{first}\b", narration))
        return bool(mentions) and len(left.findall(narration)) >= mentions

    def place(self, name, location, inferred=False):
        """Put `name` at `location` (None: not established). `inferred`
        marks a place time_skip.py guessed rather than one a message showed:
        "probably" in describe(), until a message places them."""
        info = self.state["characters"][name]
        info["location"] = location
        if inferred and location:
            info["inferred"] = True
        else:
            info.pop("inferred", None)

    def set_participation(self, name, value):
        if value in PARTICIPATION_STATES:
            self.state["characters"][name]["participation"] = value

    def inferred(self, name):
        return bool(self.state["characters"][name].get("inferred"))

    def _said_absent(self, name, narration):
        """Whether the narration names someone only to say they're not here:
        "without Taylor", "Taylor is still at work", "Taylor texts"."""
        for label in self._labels(name):
            label = re.escape(label)
            if re.search(rf"\b(?:without|except|no\s+sign\s+of|missing)\s+{label}\b", narration, re.IGNORECASE):
                return True
            if re.search(rf"\b{label}(?:'s)?\s+(?:isn't|is\s+not|wasn't|was\s+not|never|hasn't|has\s+not|"
                         rf"texts|texted|calls|called|is\s+still\s+at|is\s+at|was\s+at|stayed|stays)\b",
                         narration, re.IGNORECASE):
                return True
        return False

    # ----- places --------------------------------------------------------------

    @staticmethod
    def _named_in(label, narration):
        """Whether a word of the location label appears in the narration
        (compared on their first five letters, so "stadium's" counts)."""
        def stems(text):
            words = re.findall(r"[a-z]+", text.casefold())
            return {word[:5] for word in words if len(word) >= 3 and word not in _LABEL_FILLER}
        return bool(stems(label) & stems(narration))

    @staticmethod
    def _location_parts(label):
        """Normalized hierarchical parts of a location label (presence.py)."""
        return stage.place_parts(label)

    @staticmethod
    def _same_place(a, b):
        """Equal, ancestor, or bare-room location labels (presence.py)."""
        return stage.same_place(a, b)

    def same_place(self, a, b):
        return self._same_place(a, b)

    @property
    def strict(self):
        """Whether rooms are told apart (scene state version 3, "rooms"):
        then "Apartment" and "Apartment / Kitchen" are different scenes."""
        return "rooms" in self.state

    def _scene_same(self, a, b):
        """Whether two labels are one scene: the same room with rooms told
        apart (perception.same_room), otherwise the same place, one inside
        the other included (presence.same_place)."""
        return perception.same_room(a, b) if self.strict else self._same_place(a, b)

    def scene_same(self, a, b):
        return self._scene_same(a, b)

    def active_location(self):
        return self.state["characters"][self.user_character_name]["location"]

    def known_locations(self):
        """Distinct recorded locations, in the order characters are listed.
        A room inside a place already listed isn't listed again."""
        locations = []
        for name in self.all_character_names:
            location = self.state["characters"][name]["location"]
            if location and not any(self._same_place(location, seen) for seen in locations):
                locations.append(location)
        return locations

    def recorded_locations(self):
        """Every distinct location label on record, rooms included."""
        return list(dict.fromkeys(
            info["location"] for info in self.state["characters"].values() if info.get("location")
        ))

    def match_location(self, text, near=None):
        """The recorded location label `text` means, or None: the same words
        once normalized ("the rat" for "The Rat"), the same place ("Locker
        Room" for "Cobb Stadium / Locker Room"), or its main word ("the
        stadium" for "Cobb Stadium"). `near` decides between two rooms with
        the same name; still ambiguous gives None (presence.py)."""
        return stage.match_place(text, self.recorded_locations(), near)

    def resolve_location(self, text, near=None):
        """The label to store for a place string: the recorded label it
        means, or `text` tidied as a new place ("the parking lot" gives
        "Parking Lot"), so one place keeps one label."""
        return stage.resolve_place(text, self.recorded_locations(), near)

    def location_of(self, name):
        return self.state["characters"][name]["location"]

    def presence(self, focus_location=None):
        """Each character's status in the scene: here, silent, unavailable,
        elsewhere or unplaced, with what that lets them do (presence.py).
        In a thread with rooms, "here" means the same room."""
        return stage.presence(self.state, self.user_character_name, focus_location, self._scene_same)

    def perceivers(self, focus_location=None):
        """Who sees and hears what happens in the scene: characters here or
        silent, and the user character in their own scene."""
        return [name for name, info in self.presence(focus_location).items() if info["perceives"]]

    def eligible_characters(self, focus_location=None):
        """Return normal speakers and characters callable by direct address.

        By default the scene is wherever the user character is. While the
        user's location isn't established, everyone (not unavailable) is in
        it. Once it is, a character must be recorded there: someone recorded
        elsewhere, with no location, or marked silent can only answer a
        direct call. Unavailable characters are excluded from both lists.

        With `focus_location`, the scene is an off-screen location instead:
        only available characters recorded there can speak, and nobody is
        addressable, since the user isn't present to call on anyone.

        Both lists come from presence() ("here" speaks; everyone callable
        can be called by name).
        """
        seen = self.presence(focus_location)
        eligible = [name for name in self.character_names if seen.get(name, {}).get("speaks")]
        addressable = [name for name in self.character_names if seen.get(name, {}).get("callable")]
        return eligible, addressable

    def describe(self):
        """Who is where, for prompts and /scene."""
        user = self.user_character_name
        here = self.active_location()
        lines = [f"{user} (the user character): {here or 'location not established yet'}"]
        for name in self.character_names:
            info = self.state["characters"][name]
            location = info["location"]
            if here is None:
                where = location or "location not established"
                status = f"with {user}"
            elif location and self._scene_same(location, here):
                where, status = location, f"here with {user}"
            else:
                where = location or "location not established"
                status = f"not with {user}; can answer only if called by name"
            if location and info.get("inferred"):
                where = f"probably {location}"      # guessed at a time skip (time_skip.py)
            if info["participation"] == "unavailable":
                status = "unavailable"
            elif info["participation"] == "silent":
                status += "; silent"
            lines.append(f"- {name}: {where} ({status})")
        return "\n".join(lines)
