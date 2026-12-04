"""Hermes Agent: every conversation is rows in one live SQLite file (state.db, WAL).
session-finder reads it read-only, mirrors each session to its own jsonl, and indexes,
searches and syncs the mirror. parent_session_id ties delegate_task runs (source
'subagent') and continuations (after compression or /new) to an earlier session."""
from __future__ import annotations

import json
import shutil
import sqlite3
import unittest

from tests.sf_testkit import SHOW_ARGS, FinderCase, find_session, ns

MAIN = "local-" + "a1" * 32
CHILD = "local-" + "b2" * 32
NEXT = "c3d4e5f6a7b8"
WEB = "fe07d826c977"

SCHEMA = """
create table sessions (id text primary key, source text not null, parent_session_id text,
    started_at real not null, ended_at real, end_reason text, cwd text, model text,
    title text, transcript_revision integer not null default 0);
create table messages (id integer primary key autoincrement, session_id text not null,
    role text not null, content text, tool_call_id text, tool_calls text, tool_name text,
    timestamp real not null, _compressed_summary integer not null default 0,
    active integer not null default 1);
"""


class HermesTest(FinderCase):
    def setUp(self) -> None:
        super().setUp()
        self.db = self.hermes_home / "state.db"
        con = self.connect()
        con.executescript(SCHEMA)
        con.execute("pragma journal_mode=wal")
        con.close()
        self.t = 1796300000.0

    def connect(self):
        return sqlite3.connect(self.db, isolation_level=None)

    def run_sql(self, sql, params=()):
        con = self.connect()
        try:
            con.execute(sql, params)
        finally:
            con.close()

    def session(self, sid, source="local", parent=None, title=None, cwd="D:\\Sandbox",
                end_reason=None):
        self.run_sql(
                        "insert into sessions (id, source, parent_session_id, started_at,"
                        " end_reason, cwd, model, title) values (?,?,?,?,?,?,?,?)",
                        (sid, source, parent, self.t, end_reason, cwd, "gpt-x", title))

    def msg(self, sid, role, content="", tool_calls=None, tool_name=None, summary=0):
        self.t += 1
        self.run_sql(
                        "insert into messages (session_id, role, content, tool_calls, tool_name,"
                        " timestamp, _compressed_summary) values (?,?,?,?,?,?,?)",
                        (sid, role, content, json.dumps(tool_calls) if tool_calls else None,
                         tool_name, self.t, summary))

    def chat(self, sid, ask, answer, **kw):
        self.session(sid, **kw)
        self.msg(sid, "user", ask)
        self.msg(sid, "assistant", "", tool_calls=[{"id": "call_1", "type": "function",
                 "function": {"name": "read_file", "arguments": "{\"path\": \"D:\\\\x\"}"}}])
        self.msg(sid, "tool", "{\"content\": \"secret tool output\"}", tool_name="read_file")
        self.msg(sid, "assistant", answer)

    def mirror_file(self, sid):
        return self.roots["hm"] / f"{sid}.jsonl"

    # -- listing and reading ---------------------------------------------------------

    def test_listed_with_db_title_cwd_and_first_question(self):
        self.chat(MAIN, "how do I tune the cache", "use a bigger one",
                  title="Cache tuning", cwd="D:\\Work")
        row = self.only(self.rows("hm"), MAIN)
        self.assertEqual(row["title"], "Cache tuning")
        self.assertEqual(row["cwd"], "D:\\Work")
        self.assertEqual(row["first_user"], "how do I tune the cache")
        self.assertEqual(row["src"], "hm")

    def test_session_without_messages_is_not_listed(self):
        self.session(WEB, source="webui", title="empty")
        self.assertEqual([r for r in self.rows("hm") if r["id"] == WEB], [])

    def test_show_has_dialogue_but_no_tool_output(self):
        self.chat(MAIN, "where is the token", "in the vault")
        rc, out = self.show(f"hm|{MAIN[:14]}", role="all")
        self.assertEqual(rc, 0, out)
        self.assertIn("where is the token", out)
        self.assertIn("in the vault", out)
        self.assertNotIn("secret tool output", out)

    def test_tag_is_long_enough_for_local_ids(self):
        self.chat(MAIN, "a", "b")
        self.chat("local-" + "a1" * 2 + "ff" * 30, "c", "d")
        tags = {find_session.tag_of(r) for r in self.rows("hm")}
        self.assertEqual(len(tags), 2)

    def test_grep_finds_answer_text(self):
        self.chat(MAIN, "small talk", "the flux capacitor is fine")
        rc, out = self.grep("capacitor", source="hm")
        self.assertEqual(rc, 0, out)
        self.assertIn("flux capacitor", out)

    def test_hermes_alias(self):
        self.assertEqual(find_session.norm_source("hermes"), "hm")

    # -- parent links ----------------------------------------------------------------

    def test_delegate_run_hangs_under_its_parent(self):
        self.chat(MAIN, "research two things", "done", title="Research")
        self.chat(CHILD, "subtask goal", "subtask result", source="subagent", parent=MAIN)
        rows = self.rows("hm")
        child = self.only(rows, CHILD)
        self.assertEqual(child["parent"], MAIN)
        self.assertEqual(child["agent"], "subagent")
        self.assertTrue(find_session.is_sub(child))
        rc, out = self.list_(source="hm")
        self.assertNotIn("subtask goal", out)
        rc, out = self.show(f"hm|{MAIN[:14]}")
        self.assertIn(f"hm|{CHILD[:14]}", out)
        rc, out = self.show(f"hm|{CHILD[:14]}")
        self.assertIn("sub-agent of", out)
        self.assertIn(f"hm|{MAIN[:14]}", out)

    def test_delegate_runs_started_together_get_their_own_tags(self):
        self.chat(MAIN, "split the work", "done", title="Split")
        kids = ["20261204_171645_d5be35", "20261204_171645_992ef4", "20261204_170056_bb77df"]
        for k in kids:
            self.chat(k, f"CONTEXT:\nshared notes\n\nTASK:\nwork on {k[-6:]}",
                      "ok", source="subagent", parent=MAIN)
        rows = self.rows("hm")
        tags = {find_session.tag_of(self.only(rows, k)) for k in kids}
        self.assertEqual(tags, {f"hm|{k}" for k in kids})
        rc, out = self.show(f"hm|{MAIN[:14]}")
        for k in kids:
            self.assertIn(f"hm|{k}", out)
        for ref in (f"hm|{kids[0]}", kids[0][-6:], f"hm|{kids[0][-6:]}"):
            rc, out = self.show(ref, role="all")
            self.assertEqual(rc, 0, out)
            self.assertIn("work on d5be35", out)
            self.assertIn(f"sub-agent of hm|{MAIN[:14]}", out)
        rc, out = self.list_(source="hm", subagents=True)
        self.assertIn(f"hm|{kids[1]}", out)

    def test_every_delegate_run_is_marked_and_titled_by_its_goal(self):
        self.chat(MAIN, "split the work", "done")
        self.chat("20261204_170056_abf3e9", "CONTEXT:\nnotes\n\nTASK:\nTranslate five PDFs\nmore",
                  "ok", source="subagent", parent=MAIN, title="Subagent: CONTEXT:")
        self.chat("20261204_170056_bb77df", "CONTEXT:\nnotes\n\nTASK:\nCount the folders",
                  "ok", source="subagent", parent=MAIN)
        self.chat("20261204_170056_891e3e", "Just do it", "ok", source="subagent", parent=MAIN)
        rows = self.rows("hm")
        self.assertEqual(self.only(rows, "20261204_170056_abf3e9")["title"],
                         "[subagent] Translate five PDFs")
        self.assertEqual(self.only(rows, "20261204_170056_bb77df")["title"],
                         "[subagent] Count the folders")
        self.assertEqual(self.only(rows, "20261204_170056_891e3e")["title"], "[subagent] Just do it")

    def test_compression_continuation_is_listed_as_own_session(self):
        self.chat(MAIN, "long job", "part one", end_reason="compression")
        self.session(NEXT, parent=MAIN)
        self.msg(NEXT, "user", "summary of the earlier turns", summary=1)
        self.msg(NEXT, "user", "carry on please")
        self.msg(NEXT, "assistant", "part two")
        row = self.only(self.rows("hm"), NEXT)
        self.assertEqual(row["agent"], "compressed")
        self.assertFalse(find_session.is_sub(row))
        self.assertEqual(row["first_user"], "carry on please")
        rc, out = self.show(f"hm|{NEXT}", role="all")
        self.assertIn("continued after context compression", out)
        self.assertNotIn("summary of the earlier turns", out)

    def test_new_session_after_reset_follows_the_old_one(self):
        self.chat(MAIN, "first", "one", end_reason="session_reset")
        self.chat(NEXT, "second", "two", parent=MAIN)
        row = self.only(self.rows("hm"), NEXT)
        self.assertEqual(row["agent"], "next")
        self.assertFalse(find_session.is_sub(row))

    def test_show_of_another_session_is_recorded_as_a_ref(self):
        self.chat(MAIN, "read the old one", "ok")
        self.msg(MAIN, "assistant", "", tool_calls=[{"id": "c2", "type": "function", "function": {
            "name": "terminal",
            "arguments": json.dumps({"command": "python find_session.py show cl|db444e85"})}}])
        row = self.only(self.rows("hm"), MAIN)
        self.assertEqual([r["tag"] for r in row.get("refs", [])], ["cl|db444e85"])

    # -- the live database -----------------------------------------------------------

    def test_reads_while_hermes_holds_a_write_transaction(self):
        self.chat(MAIN, "before the lock", "ok")
        writer = self.connect()
        writer.execute("begin immediate")
        writer.execute("insert into messages (session_id, role, content, timestamp)"
                       " values (?, 'user', 'uncommitted words', 1)", (MAIN,))
        try:
            row = self.only(self.rows("hm"), MAIN)
            self.assertEqual(row["first_user"], "before the lock")
            self.assertNotIn("uncommitted words", self.mirror_file(MAIN).read_text("utf-8"))
            writer.execute("commit")  # the reader left no lock behind
        finally:
            writer.close()

    def test_new_messages_only_append_to_the_mirror(self):
        self.chat(MAIN, "first question", "first answer")
        self.rows("hm")
        before = self.mirror_file(MAIN).read_bytes()
        self.msg(MAIN, "user", "second question")
        self.rows("hm")
        after = self.mirror_file(MAIN).read_bytes()
        self.assertTrue(after.startswith(before))
        self.assertIn(b"second question", after[len(before):])

    def test_unchanged_session_keeps_its_mirror_mtime(self):
        self.chat(MAIN, "q", "a")
        self.rows("hm")
        m = self.mirror_file(MAIN).stat().st_mtime_ns
        self.rows("hm")
        self.assertEqual(self.mirror_file(MAIN).stat().st_mtime_ns, m)

    def test_session_deleted_in_hermes_leaves_the_mirror(self):
        self.chat(MAIN, "keep", "ok")
        self.chat(CHILD, "drop", "ok")
        self.rows("hm")
        self.run_sql("delete from messages where session_id = ?", (CHILD,))
        self.run_sql("delete from sessions where id = ?", (CHILD,))
        ids = {r["id"] for r in self.rows("hm")}
        self.assertEqual(ids, {MAIN})

    def test_missing_database_keeps_the_old_mirror(self):
        self.chat(MAIN, "keep me", "ok")
        self.rows("hm")
        self.db.unlink()
        for extra in ("state.db-wal", "state.db-shm"):
            (self.hermes_home / extra).unlink(missing_ok=True)
        self.assertEqual({r["id"] for r in self.rows("hm")}, {MAIN})

    # -- sync --------------------------------------------------------------------------

    def test_sync_pushes_growth_as_new_chunks_and_text(self):
        self.chat(MAIN, "a shared hermes chat", "answer one", title="Shared")
        self.cloud_on = True
        self.cloud_dir.mkdir(exist_ok=True)
        find_session.sync_once(None)
        self.msg(MAIN, "user", "a later question")
        find_session.sync_once(None)
        index = json.loads((self.cloud_dir / find_session.HOST / "_index.json").read_text("utf-8"))
        e = next(x for x in index["sessions"] if x["src"] == "hm")
        self.assertEqual(e["id"], MAIN)
        self.assertEqual(e["title"], "Shared")
        self.assertEqual(len(e["chunks"]), 2)
        self.assertTrue(e["text"].startswith(f"_search/{find_session.HOST}/hm/"))


class MissingChunkTest(FinderCase):
    """A cloud session whose chunk list names a file the mirror does not have."""

    def test_show_skips_a_missing_chunk(self):
        from tests.sf_testkit import cl_session
        p = cl_session(self.roots["cl"], "db444e85-0000-4000-8000-000000000001",
                       first="the opening words")
        self.cloud_on = True
        self.cloud_dir.mkdir(exist_ok=True)
        find_session.sync_once(None)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "timestamp": "2026-11-20T11:00:00Z",
                                "message": {"role": "user", "content": "the later words"}}) + "\n")
        find_session.sync_once(None)
        other = self.cloud_dir / "OTHERPC"
        shutil.copytree(self.cloud_dir / find_session.HOST, other)
        chunks = sorted((other / "cl").rglob("*.zst"))
        self.assertEqual(len(chunks), 2)
        chunks[0].unlink()
        rc, out = self.call(find_session.cmd_show, SHOW_ARGS,
                            session="cl@OTHERPC|db444e85", host="all")
        self.assertEqual(rc, 0, out)
        self.assertIn("the later words", out)
        self.assertNotIn("the opening words", out)


if __name__ == "__main__":
    unittest.main()
