"""SQLite persistence for stories, characters, threads, messages and memories.

One database file holds everything. A *thread* is one playthrough of a story.
Each message row stores the scene state as it stood after that message, so
undo is a plain DELETE: the scene is restored from whichever row is now last.

Deletes are permanent (no soft delete), and child rows go with their parents
through ON DELETE CASCADE. SQLite only enforces that when
`PRAGMA foreign_keys = ON` is set on the connection, which `Store` does.
"""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


# The project folder is one up from engine/.
DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "stories.db"
SCHEMA_VERSION = 9

# Millisecond timestamps, so "most recently used thread" is unambiguous.
NOW = "(strftime('%Y-%m-%d %H:%M:%f', 'now'))"

SCHEMA = """
CREATE TABLE stories (
    id          INTEGER PRIMARY KEY,
    title       TEXT NOT NULL UNIQUE,
    premise     TEXT NOT NULL DEFAULT '',
    settings    TEXT NOT NULL DEFAULT '{}',          -- JSON
    created_at  TEXT NOT NULL DEFAULT {NOW}
);

CREATE TABLE characters (
    id          INTEGER PRIMARY KEY,
    story_id    INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    is_user     INTEGER NOT NULL DEFAULT 0 CHECK (is_user IN (0, 1)),
    position    INTEGER NOT NULL DEFAULT 0,
    profile     TEXT NOT NULL,                       -- JSON
    UNIQUE (story_id, name)
);
CREATE UNIQUE INDEX one_user_character_per_story
    ON characters(story_id) WHERE is_user = 1;

CREATE TABLE threads (
    id          INTEGER PRIMARY KEY,
    story_id    INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    settings    TEXT NOT NULL DEFAULT '{}',          -- JSON: thinking, length_mode
    forked_from INTEGER REFERENCES threads(id) ON DELETE SET NULL,
    created_at  TEXT NOT NULL DEFAULT {NOW},
    updated_at  TEXT NOT NULL DEFAULT {NOW}
);

-- AUTOINCREMENT so ids are never reused; later memory entries refer to them.
CREATE TABLE messages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id    INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    turn         INTEGER NOT NULL,                   -- user turn number, from 1
    batch        INTEGER NOT NULL,                   -- 0 = user message, 1+ = AI batches
    speaker      TEXT NOT NULL,
    message_type TEXT NOT NULL CHECK (message_type IN ('user', 'character')),
    segments     TEXT NOT NULL,                      -- JSON list of {type, text}
    tier         TEXT,                               -- length tier for AI messages
    scene_state  TEXT NOT NULL,                      -- JSON snapshot after this message
    created_at   TEXT NOT NULL DEFAULT {NOW},
    focus_location TEXT,                             -- off-screen scene location, NULL = with the user
    agency_state TEXT,                               -- JSON snapshot of open decisions after this message
    relationship_state TEXT,                         -- JSON snapshot of relationship changes after this message
    memory_state TEXT,                               -- JSON: messages covered by memories, story day
    perception   TEXT,                               -- JSON: who perceived it and how (perception.py)
    character_state TEXT                             -- JSON snapshot of moods, aims and the change ledger (character_state.py)
);
CREATE INDEX messages_by_thread ON messages(thread_id, id);
""".replace("{NOW}", NOW)

# Memories (memory.py). Every row hangs off the newest message it came from,
# so deleting that message (undo, retry) deletes the memory too. A summary,
# a resolved promise, a fact that supersedes an older one, a repeat and a
# settled feeling mark the rows they replace; deleting the new row clears the
# mark (SET NULL), so the old ones come back. Knowing something hangs off the
# message where the character learned it, so undoing a telling takes it back.
#
# Three layers (schema 9, Eric, Dec 8):
#   episodic   what happened: events, conversations (things said), promises,
#              secrets and chapter summaries; "times" counts a repeat
#   semantic   what people know: facts, with "subject" (who or what it is
#              about) and "attribute" (what about them: "position")
#   emotional  what it meant to one person: a feeling or a changed view,
#              known only by its owner, about "subject", with the feeling in
#              "attribute", its strength in "importance", "open" or
#              "resolved", and "source_id": the episodic memory behind it
MEMORY_TABLE = """
CREATE TABLE {table} (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id        INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    kind             TEXT NOT NULL CHECK (kind IN ('event', 'conversation', 'fact', 'promise', 'secret',
                                                  'summary', 'feeling', 'arc_change')),
    layer            TEXT NOT NULL DEFAULT 'episodic' CHECK (layer IN ('episodic', 'semantic', 'emotional')),
    text             TEXT NOT NULL,
    participants     TEXT NOT NULL DEFAULT '[]',      -- JSON list of names
    subject          TEXT,
    attribute        TEXT,
    location         TEXT,
    story_day        INTEGER NOT NULL DEFAULT 0,
    importance       INTEGER NOT NULL DEFAULT 2 CHECK (importance BETWEEN 1 AND 5),
    status           TEXT CHECK (status IN ('open', 'kept', 'broken', 'resolved')),
    times            INTEGER NOT NULL DEFAULT 1,
    source_id        INTEGER REFERENCES memories(id) ON DELETE SET NULL,
    first_message_id INTEGER,
    last_message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    replaced_by      INTEGER REFERENCES memories(id) ON DELETE SET NULL
);
"""
MEMORY_INDEXES = """
CREATE INDEX memories_by_thread ON memories(thread_id, id);
CREATE INDEX memories_by_message ON memories(last_message_id);
CREATE INDEX memories_by_replacement ON memories(replaced_by);
CREATE INDEX memories_by_source ON memories(source_id);
"""
KNOWERS_SCHEMA = """
CREATE TABLE memory_knowers (
    memory_id      INTEGER NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    character      TEXT NOT NULL,
    via_message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    PRIMARY KEY (memory_id, character)
);
CREATE INDEX knowers_by_message ON memory_knowers(via_message_id);
"""
MEMORY_SCHEMA = MEMORY_TABLE.format(table="memories") + MEMORY_INDEXES + KNOWERS_SCHEMA

# The memories table as schema 4 created it (one layer), for upgrading old
# databases step by step.
MEMORY_SCHEMA_V4 = """
CREATE TABLE memories (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id        INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    kind             TEXT NOT NULL CHECK (kind IN ('event', 'fact', 'promise', 'secret', 'summary', 'arc_change')),
    text             TEXT NOT NULL,
    participants     TEXT NOT NULL DEFAULT '[]',
    location         TEXT,
    story_day        INTEGER NOT NULL DEFAULT 0,
    importance       INTEGER NOT NULL DEFAULT 2 CHECK (importance BETWEEN 1 AND 5),
    status           TEXT CHECK (status IN ('open', 'kept', 'broken')),
    first_message_id INTEGER,
    last_message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    replaced_by      INTEGER REFERENCES memories(id) ON DELETE SET NULL
);
CREATE INDEX memories_by_thread ON memories(thread_id, id);
CREATE INDEX memories_by_message ON memories(last_message_id);
CREATE INDEX memories_by_replacement ON memories(replaced_by);
""" + KNOWERS_SCHEMA

# Schema 8 to 9: SQLite can't change a CHECK, so the memories table is
# rebuilt (with foreign keys off, see Store._migrate) and every row keeps
# its id, so the knowers still point at it. Facts become the semantic layer.
MEMORY_LAYERS_MIGRATION = MEMORY_TABLE.format(table="memories_v9") + """
INSERT INTO memories_v9 (id, thread_id, kind, layer, text, participants, location, story_day,
                         importance, status, first_message_id, last_message_id, replaced_by)
    SELECT id, thread_id, kind, CASE kind WHEN 'fact' THEN 'semantic' ELSE 'episodic' END,
           text, participants, location, story_day, importance, status, first_message_id,
           last_message_id, replaced_by
    FROM memories;
DROP TABLE memories;
ALTER TABLE memories_v9 RENAME TO memories;
""" + MEMORY_INDEXES

SCHEMA += MEMORY_SCHEMA

# How each character has developed in one playthrough (character_arcs.py).
# Each row is a snapshot: the character's whole current change list, saved
# when you accept /evolve's changes, hanging off the newest message at that
# moment. The latest row per character is the one in force, so undoing that
# message (or retrying its batch) brings back the version from before.
ARC_SCHEMA = """
CREATE TABLE character_arcs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id   INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
    character   TEXT NOT NULL,
    changes     TEXT NOT NULL,                        -- JSON change list (card_edits.py format)
    message_id  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT {NOW}
);
CREATE INDEX arcs_by_thread ON character_arcs(thread_id, character, id);
CREATE INDEX arcs_by_message ON character_arcs(message_id);
""".replace("{NOW}", NOW)

SCHEMA += ARC_SCHEMA

# Upgrades from each older schema version to the next.
MIGRATIONS = {
    1: "ALTER TABLE messages ADD COLUMN focus_location TEXT;",
    2: "ALTER TABLE messages ADD COLUMN agency_state TEXT;",
    3: "ALTER TABLE messages ADD COLUMN relationship_state TEXT;",
    4: "ALTER TABLE messages ADD COLUMN memory_state TEXT;" + MEMORY_SCHEMA_V4,
    5: ARC_SCHEMA,
    6: "ALTER TABLE messages ADD COLUMN perception TEXT;",
    7: "ALTER TABLE messages ADD COLUMN character_state TEXT;",
    8: MEMORY_LAYERS_MIGRATION,
}


def _loads(value, default):
    return json.loads(value) if value else default


def _dumps(value):
    return json.dumps(value, ensure_ascii=False)


class Store:
    def __init__(self, path=DEFAULT_DB_PATH):
        in_memory = str(path) == ":memory:"
        if not in_memory:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # autocommit=True: every statement commits on its own unless it runs
        # inside `transaction()`, which issues an explicit BEGIN.
        self.conn = sqlite3.connect(str(path), autocommit=True)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if not in_memory:
            self.conn.execute("PRAGMA journal_mode = WAL")
        self._depth = 0
        self._migrate()

    def close(self):
        self.conn.close()

    def _migrate(self):
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        if version == SCHEMA_VERSION:
            return
        if version > SCHEMA_VERSION or (version and version not in MIGRATIONS):
            raise RuntimeError(
                f"Database schema version {version} is not supported "
                f"(expected {SCHEMA_VERSION}). Is the app older than the database?"
            )
        # Rebuilding a table (schema 9) drops the old one, which with foreign
        # keys on would delete every row that points at it. Foreign keys can
        # only be switched outside a transaction. Rows keep their ids, so
        # every reference still holds afterwards.
        self.conn.execute("PRAGMA foreign_keys = OFF")
        try:
            with self.transaction():
                if version == 0:
                    self.conn.executescript(SCHEMA)
                else:
                    while version < SCHEMA_VERSION:
                        self.conn.executescript(MIGRATIONS[version])
                        version += 1
                self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        finally:
            self.conn.execute("PRAGMA foreign_keys = ON")

    @contextmanager
    def transaction(self):
        """All-or-nothing block. Nested calls join the outer transaction."""
        if self._depth:
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return

        self.conn.execute("BEGIN IMMEDIATE")
        self._depth = 1
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        else:
            self.conn.execute("COMMIT")
        finally:
            self._depth = 0

    # ----- stories and characters -------------------------------------------

    def sync_story(self, title, characters, user_character, premise="", settings=None):
        """Create the story if needed, update its premise and settings, and
        replace its cast with the given profiles. Returns the story id."""
        settings_json = _dumps(settings or {})
        with self.transaction():
            row = self.conn.execute(
                "SELECT id FROM stories WHERE title = ?", (title,)
            ).fetchone()
            if row is None:
                story_id = self.conn.execute(
                    "INSERT INTO stories (title, premise, settings) VALUES (?, ?, ?)",
                    (title, premise, settings_json),
                ).lastrowid
            else:
                story_id = row["id"]
                self.conn.execute(
                    "UPDATE stories SET premise = ?, settings = ? WHERE id = ?",
                    (premise, settings_json, story_id),
                )

            self.conn.execute("DELETE FROM characters WHERE story_id = ?", (story_id,))
            for position, profile in enumerate(characters):
                self.conn.execute(
                    "INSERT INTO characters (story_id, name, is_user, position, profile) "
                    "VALUES (?, ?, 0, ?, ?)",
                    (story_id, profile["name"], position, _dumps(profile)),
                )
            self.conn.execute(
                "INSERT INTO characters (story_id, name, is_user, position, profile) "
                "VALUES (?, ?, 1, ?, ?)",
                (story_id, user_character["name"], len(characters), _dumps(user_character)),
            )
        return story_id

    def sync_pack(self, pack):
        """Import a loaded story pack (see story_pack.load_pack)."""
        return self.sync_story(
            pack["title"], pack["characters"], pack["user_character"],
            premise=pack["premise"], settings=pack["settings"],
        )

    def list_stories(self):
        rows = self.conn.execute(
            """
            SELECT s.id, s.title, COUNT(t.id) AS threads, MAX(t.updated_at) AS last_used
            FROM stories s
            LEFT JOIN threads t ON t.story_id = s.id
            GROUP BY s.id
            ORDER BY s.title
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def find_story(self, key):
        """Find a story by id or (case-insensitive) title. Returns id or None."""
        key = str(key).strip().lstrip("#")
        if key.isdigit():
            row = self.conn.execute("SELECT id FROM stories WHERE id = ?", (int(key),)).fetchone()
        else:
            row = self.conn.execute(
                "SELECT id FROM stories WHERE title = ? COLLATE NOCASE", (key,)
            ).fetchone()
        return row["id"] if row else None

    def load_story(self, story_id):
        row = self.conn.execute(
            "SELECT * FROM stories WHERE id = ?", (story_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"No story with id {story_id}.")
        cast = self.conn.execute(
            "SELECT is_user, profile FROM characters WHERE story_id = ? ORDER BY position",
            (story_id,),
        ).fetchall()
        user = next((json.loads(c["profile"]) for c in cast if c["is_user"]), None)
        if user is None:
            raise ValueError(f"Story {story_id} has no user character.")
        return {
            "id": row["id"],
            "title": row["title"],
            "premise": row["premise"],
            "settings": _loads(row["settings"], {}),
            "characters": [json.loads(c["profile"]) for c in cast if not c["is_user"]],
            "user_character": user,
        }

    # ----- threads ----------------------------------------------------------

    def create_thread(self, story_id, title=None, settings=None):
        with self.transaction():
            if title is None:
                count = self.conn.execute(
                    "SELECT COUNT(*) FROM threads WHERE story_id = ?", (story_id,)
                ).fetchone()[0]
                title = f"Conversation {count + 1}"
            return self.conn.execute(
                "INSERT INTO threads (story_id, title, settings) VALUES (?, ?, ?)",
                (story_id, title, _dumps(settings or {})),
            ).lastrowid

    def get_thread(self, thread_id):
        row = self.conn.execute(
            "SELECT * FROM threads WHERE id = ?", (thread_id,)
        ).fetchone()
        if row is None:
            return None
        thread = dict(row)
        thread["settings"] = _loads(thread["settings"], {})
        return thread

    def latest_thread(self, story_id=None):
        """The most recently used thread, in one story or across all stories."""
        if story_id is None:
            row = self.conn.execute(
                "SELECT id FROM threads ORDER BY updated_at DESC, id DESC LIMIT 1"
            ).fetchone()
        else:
            row = self.conn.execute(
                "SELECT id FROM threads WHERE story_id = ? ORDER BY updated_at DESC, id DESC LIMIT 1",
                (story_id,),
            ).fetchone()
        return row["id"] if row else None

    def list_threads(self, story_id=None):
        """Saved playthroughs, most recently used first, in one story or all.
        Each has its turn count, the story day it has reached and its
        settings (starting changes and save points live there)."""
        where = "" if story_id is None else "WHERE t.story_id = ?"
        rows = self.conn.execute(
            f"""
            SELECT t.id, t.title, t.updated_at, t.forked_from, t.story_id, t.settings,
                   s.title AS story_title,
                   COALESCE(MAX(m.turn), 0) AS turns,
                   (SELECT memory_state FROM messages WHERE thread_id = t.id
                    ORDER BY id DESC LIMIT 1) AS last_memory_state
            FROM threads t
            JOIN stories s ON s.id = t.story_id
            LEFT JOIN messages m ON m.thread_id = t.id
            {where}
            GROUP BY t.id
            ORDER BY t.updated_at DESC, t.id DESC
            """,
            () if story_id is None else (story_id,),
        ).fetchall()
        threads = []
        for row in rows:
            thread = dict(row)
            thread["settings"] = _loads(thread["settings"], {})
            thread["day"] = (_loads(thread.pop("last_memory_state"), None) or {}).get("day", 0)
            threads.append(thread)
        return threads

    def find_thread(self, key, story_id=None):
        """A thread by id ("12" or "#12") or by title (case-insensitive; in
        `story_id` when given, the most recently used if several match).
        Returns its id or None."""
        key = str(key).strip()
        if key.lstrip("#").isdigit():
            thread = self.get_thread(int(key.lstrip("#")))
            if thread and (story_id is None or thread["story_id"] == story_id):
                return thread["id"]
            if key.startswith("#"):
                return None
        sql = "SELECT id FROM threads WHERE title = ? COLLATE NOCASE"
        params = [key]
        if story_id is not None:
            sql += " AND story_id = ?"
            params.append(story_id)
        row = self.conn.execute(sql + " ORDER BY updated_at DESC, id DESC LIMIT 1", params).fetchone()
        return row["id"] if row else None

    def rename_thread(self, thread_id, title):
        self.conn.execute("UPDATE threads SET title = ? WHERE id = ?", (title, thread_id))

    def delete_thread(self, thread_id):
        """Permanently delete a playthrough with its messages, memories and
        character development. Forks of it are kept (they're independent
        copies). Returns True if it existed."""
        with self.transaction():
            return self.conn.execute("DELETE FROM threads WHERE id = ?", (thread_id,)).rowcount > 0

    def update_thread_settings(self, thread_id, settings):
        self.conn.execute(
            "UPDATE threads SET settings = ? WHERE id = ?", (_dumps(settings), thread_id)
        )

    def touch_thread(self, thread_id):
        self.conn.execute(
            "UPDATE threads SET updated_at = " + NOW + " WHERE id = ?", (thread_id,)
        )

    def fork_thread(self, thread_id, up_to_turn=None, title=None, up_to_message=None):
        """Copy a thread (optionally only through `up_to_turn`, or through
        the message `up_to_message`, as a save point does) into a new,
        independent thread. Returns the new thread id."""
        source = self.get_thread(thread_id)
        if source is None:
            raise KeyError(f"No thread with id {thread_id}.")
        with self.transaction():
            new_id = self.conn.execute(
                "INSERT INTO threads (story_id, title, settings, forked_from) "
                "VALUES (?, ?, ?, ?)",
                (
                    source["story_id"],
                    title or f"{source['title']} (fork)",
                    _dumps(source["settings"]),
                    thread_id,
                ),
            ).lastrowid
            limit = up_to_turn if up_to_turn is not None else 2 ** 62
            message_limit = up_to_message if up_to_message is not None else 2 ** 62
            self.conn.execute(
                """
                INSERT INTO messages (thread_id, turn, batch, speaker, message_type,
                                      segments, tier, scene_state, created_at,
                                      focus_location, agency_state, relationship_state,
                                      memory_state, perception, character_state)
                SELECT ?, turn, batch, speaker, message_type,
                       segments, tier, scene_state, created_at, focus_location,
                       agency_state, relationship_state, memory_state, perception, character_state
                FROM messages
                WHERE thread_id = ? AND turn <= ? AND id <= ?
                ORDER BY id
                """,
                (new_id, thread_id, limit, message_limit),
            )
            self._copy_memories(thread_id, new_id)
            self._copy_arcs(thread_id, new_id)
            self._remap_character_state(thread_id, new_id)
            self._remap_save_points(source["settings"], thread_id, new_id)
        return new_id

    def _remap_save_points(self, settings, old_thread, new_thread):
        """A fork keeps the save points whose message it copied, pointing at
        the copies."""
        points = settings.get("save_points")
        if not points:
            return
        message_map = self._message_map(old_thread, new_thread)
        kept = [{**point, "message_id": message_map[point["message_id"]]}
                for point in points if point.get("message_id") in message_map]
        self.update_thread_settings(new_thread, {**settings, "save_points": kept})

    def _message_map(self, old_thread, new_thread):
        """Old message id -> new, for a fork (messages were copied in id order)."""
        def ids(thread):
            return [row[0] for row in self.conn.execute(
                "SELECT id FROM messages WHERE thread_id = ? ORDER BY id", (thread,))]
        return dict(zip(ids(old_thread), ids(new_thread)))

    def _remap_character_state(self, old_thread, new_thread):
        """Point the change ledger's evidence (character_state.py) at the copied
        messages: their message ids, and scene labels made from them."""
        message_map = self._message_map(old_thread, new_thread)

        def scene(label):
            if isinstance(label, str) and label[1:].isdigit() and int(label[1:]) in message_map:
                return f"s{message_map[int(label[1:])]}"
            return label

        rows = self.conn.execute(
            "SELECT id, character_state FROM messages WHERE thread_id = ? AND character_state IS NOT NULL",
            (new_thread,),
        ).fetchall()
        for row in rows:
            state = json.loads(row["character_state"])
            for entry in state.get("ledger") or []:
                for proof in entry.get("evidence") or []:
                    if proof.get("message") in message_map:
                        proof["message"] = message_map[proof["message"]]
                    proof["scene"] = scene(proof.get("scene"))
            if isinstance(state.get("scene"), dict):
                state["scene"]["id"] = scene(state["scene"].get("id"))
            self.conn.execute("UPDATE messages SET character_state = ? WHERE id = ?",
                              (_dumps(state), row["id"]))

    def _copy_arcs(self, old_thread, new_thread):
        """Copy character development whose message was copied."""
        message_map = self._message_map(old_thread, new_thread)
        for row in self.conn.execute(
            "SELECT character, changes, message_id, created_at FROM character_arcs "
            "WHERE thread_id = ? ORDER BY id", (old_thread,)
        ).fetchall():
            message_id = message_map.get(row["message_id"])
            if message_id is not None:
                self.conn.execute(
                    "INSERT INTO character_arcs (thread_id, character, changes, message_id, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (new_thread, row["character"], row["changes"], message_id, row["created_at"]),
                )

    # ----- character development (character_arcs.py) --------------------------

    def save_arc(self, thread_id, character, changes, message_id):
        """Record `character`'s whole current change list in this thread, tied
        to `message_id`. Returns the row id."""
        return self.conn.execute(
            "INSERT INTO character_arcs (thread_id, character, changes, message_id) VALUES (?, ?, ?, ?)",
            (thread_id, character, _dumps(changes), message_id),
        ).lastrowid

    def load_arcs(self, thread_id):
        """{character: {"changes": [...], "message_id": id}}: the latest
        change list for each character in this thread."""
        arcs = {}
        for row in self.conn.execute(
            "SELECT character, changes, message_id FROM character_arcs WHERE thread_id = ? ORDER BY id",
            (thread_id,),
        ):
            arcs[row["character"]] = {"changes": json.loads(row["changes"]), "message_id": row["message_id"]}
        return arcs

    def _copy_memories(self, old_thread, new_thread):
        """Copy the memories whose messages were copied, pointing them at the
        new message and memory ids. Messages were copied in id order, so the
        n-th old message is the n-th new one."""
        message_map = self._message_map(old_thread, new_thread)
        memory_map, replaced = {}, []
        rows = self.conn.execute(
            "SELECT * FROM memories WHERE thread_id = ? ORDER BY id", (old_thread,)
        ).fetchall()
        for row in rows:
            last = message_map.get(row["last_message_id"])
            if last is None:
                continue
            memory_map[row["id"]] = self.conn.execute(
                """
                INSERT INTO memories (thread_id, kind, layer, text, participants, subject, attribute,
                                      location, story_day, importance, status, times,
                                      first_message_id, last_message_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (new_thread, row["kind"], row["layer"], row["text"], row["participants"], row["subject"],
                 row["attribute"], row["location"], row["story_day"], row["importance"], row["status"],
                 row["times"], message_map.get(row["first_message_id"]), last),
            ).lastrowid
            if row["replaced_by"] is not None:
                replaced.append((row["id"], "replaced_by", row["replaced_by"]))
            if row["source_id"] is not None:
                replaced.append((row["id"], "source_id", row["source_id"]))
        for old_id, column, old_target in replaced:
            if old_target in memory_map:
                self.conn.execute(
                    f"UPDATE memories SET {column} = ? WHERE id = ?",
                    (memory_map[old_target], memory_map[old_id]),
                )
        for old_id, new_memory in memory_map.items():
            for knower in self.conn.execute(
                "SELECT character, via_message_id FROM memory_knowers WHERE memory_id = ? ORDER BY rowid",
                (old_id,)
            ).fetchall():
                via = message_map.get(knower["via_message_id"])
                if via is not None:
                    self.conn.execute(
                        "INSERT INTO memory_knowers (memory_id, character, via_message_id) VALUES (?, ?, ?)",
                        (new_memory, knower["character"], via),
                    )

    # ----- messages ---------------------------------------------------------

    def load_messages(self, thread_id):
        rows = self.conn.execute(
            "SELECT * FROM messages WHERE thread_id = ? ORDER BY id", (thread_id,)
        ).fetchall()
        return [
            {
                "id": row["id"],
                "turn": row["turn"],
                "batch": row["batch"],
                "speaker": row["speaker"],
                "message_type": row["message_type"],
                "segments": json.loads(row["segments"]),
                "tier": row["tier"],
                "scene_state": json.loads(row["scene_state"]),
                "focus_location": row["focus_location"],
                "agency_state": _loads(row["agency_state"], None),
                "relationship_state": _loads(row["relationship_state"], None),
                "memory_state": _loads(row["memory_state"], None),
                "perception": _loads(row["perception"], None),
                "character_state": _loads(row["character_state"], None),
            }
            for row in rows
        ]

    def add_message(self, thread_id, turn, batch, speaker, message_type,
                    segments, scene_state, tier=None, focus_location=None,
                    agency_state=None, relationship_state=None, memory_state=None,
                    perception=None, character_state=None):
        def optional(value):
            return None if value is None else _dumps(value)

        with self.transaction():
            message_id = self.conn.execute(
                """
                INSERT INTO messages (thread_id, turn, batch, speaker, message_type,
                                      segments, tier, scene_state, focus_location,
                                      agency_state, relationship_state, memory_state, perception,
                                      character_state)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (thread_id, turn, batch, speaker, message_type,
                 _dumps(segments), tier, _dumps(scene_state), focus_location,
                 optional(agency_state), optional(relationship_state), optional(memory_state),
                 optional(perception), optional(character_state)),
            ).lastrowid
            self.touch_thread(thread_id)
        return message_id

    def update_relationship_state(self, message_id, relationship_state):
        """Replace a message's relationship snapshot. Used after a batch's
        relationship events are applied, on the batch's last message."""
        self.conn.execute(
            "UPDATE messages SET relationship_state = ? WHERE id = ?",
            (_dumps(relationship_state), message_id),
        )

    def update_character_state(self, message_id, character_state):
        """Replace a message's character-state snapshot (character_state.py).
        Used after a batch's moods, aims and ledger are updated, on the
        batch's last message, and when /evolve settles proposals, on the
        newest message."""
        self.conn.execute(
            "UPDATE messages SET character_state = ? WHERE id = ?",
            (_dumps(character_state), message_id),
        )

    def update_scene_state(self, message_id, scene_state):
        """Replace a message's scene snapshot. Used once, after a time skip
        places people (time_skip.py), on the user message that skipped, so
        undo and retry keep the placements with it."""
        self.conn.execute(
            "UPDATE messages SET scene_state = ? WHERE id = ?",
            (_dumps(scene_state), message_id),
        )

    def update_perception(self, message_id, perception):
        """Replace a message's perception record. Used once, when the router's
        reading of a user message settles a delivery its words left open
        (perception.py), before anyone has answered it."""
        self.conn.execute(
            "UPDATE messages SET perception = ? WHERE id = ?",
            (None if perception is None else _dumps(perception), message_id),
        )

    def mark_memory_covered(self, thread_id, from_message_id, covered):
        """Record that the first `covered` messages have been turned into
        memories, on every message from `from_message_id` (the last one
        covered) to the newest. Each keeps its own story day."""
        self.conn.execute(
            "UPDATE messages SET memory_state = json_set(COALESCE(memory_state, '{}'), '$.covered', ?) "
            "WHERE thread_id = ? AND id >= ?",
            (covered, thread_id, from_message_id),
        )

    # ----- memories ---------------------------------------------------------

    def add_memory(self, thread_id, kind, text, last_message_id, knowers=(), *,
                   participants=(), location=None, story_day=0, importance=2,
                   status=None, first_message_id=None, via_message_id=None,
                   layer=None, subject=None, attribute=None, times=1, source_id=None):
        """Add one memory and who knows it (learned at `via_message_id`,
        default the memory's own last message). `knowers` may also hold
        (name, via message id) pairs, for a row that carries an older row's
        knowers forward. The layer follows the kind unless given: facts are
        semantic, feelings emotional, the rest episodic. Returns the memory id."""
        layer = layer or {"fact": "semantic", "feeling": "emotional"}.get(kind, "episodic")
        with self.transaction():
            memory_id = self.conn.execute(
                """
                INSERT INTO memories (thread_id, kind, layer, text, participants, subject, attribute,
                                      location, story_day, importance, status, times, source_id,
                                      first_message_id, last_message_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (thread_id, kind, layer, text, _dumps(list(participants)), subject, attribute,
                 location, story_day, importance, status, times, source_id,
                 first_message_id, last_message_id),
            ).lastrowid
            for item in knowers:
                name, via = item if isinstance(item, (tuple, list)) else (item, None)
                self.add_knower(memory_id, name, via or via_message_id or last_message_id)
        return memory_id

    def memory_knowers(self, memory_id):
        """[(character, message id where they learned it)] for one memory."""
        return [(row["character"], row["via_message_id"]) for row in self.conn.execute(
            "SELECT character, via_message_id FROM memory_knowers WHERE memory_id = ? ORDER BY rowid",
            (memory_id,),
        )]

    def add_knower(self, memory_id, character, via_message_id):
        """`character` learns a memory at `via_message_id`. Knowing it
        already (from an earlier message) is kept as it is."""
        return self.conn.execute(
            "INSERT OR IGNORE INTO memory_knowers (memory_id, character, via_message_id) VALUES (?, ?, ?)",
            (memory_id, character, via_message_id),
        ).rowcount

    def replace_memories(self, memory_ids, replacement_id):
        self.conn.executemany(
            "UPDATE memories SET replaced_by = ? WHERE id = ?",
            [(replacement_id, memory_id) for memory_id in memory_ids],
        )

    def load_memories(self, thread_id, include_replaced=False):
        """Memories in creation order, each with its knowers (a list)."""
        where = "" if include_replaced else " AND replaced_by IS NULL"
        rows = self.conn.execute(
            f"SELECT * FROM memories WHERE thread_id = ?{where} ORDER BY id", (thread_id,)
        ).fetchall()
        knowers = {}
        for row in self.conn.execute(
            """
            SELECT k.memory_id, k.character FROM memory_knowers k
            JOIN memories m ON m.id = k.memory_id
            WHERE m.thread_id = ? ORDER BY k.rowid
            """,
            (thread_id,),
        ):
            knowers.setdefault(row["memory_id"], []).append(row["character"])
        memories = []
        for row in rows:
            memory = dict(row)
            memory["participants"] = _loads(row["participants"], [])
            memory["knowers"] = knowers.get(row["id"], [])
            memories.append(memory)
        return memories

    def delete_turn(self, thread_id, turn):
        """Permanently delete every message in one turn."""
        with self.transaction():
            deleted = self.conn.execute(
                "DELETE FROM messages WHERE thread_id = ? AND turn = ?", (thread_id, turn)
            ).rowcount
            self.touch_thread(thread_id)
        return deleted

    def delete_batch(self, thread_id, turn, batch):
        """Permanently delete one AI response batch within a turn."""
        with self.transaction():
            deleted = self.conn.execute(
                "DELETE FROM messages WHERE thread_id = ? AND turn = ? AND batch = ?",
                (thread_id, turn, batch),
            ).rowcount
            self.touch_thread(thread_id)
        return deleted
