"""Codex Guardian review rollouts always show the same title, named or not."""
from __future__ import annotations

import json
from pathlib import Path

from tests.sf_testkit import FinderCase, _write, find_session

PARENT = "01a260bf-d174-7f50-b864-48b31951643a"
GUARDIANS = {
    # Codex wrote a thread_name for some reviews, not for others.
    "01a260c1-38f4-7fd0-8e0c-f26b59473c9b":
        "The following is the Codex agent history whose request action you are assessing.",
    "01a260c5-5374-70c0-b12a-2700fce0d757":
        "The following is the Codex agent history added since your last approval assessment.",
    "01a260d0-afb3-7a91-8e76-0a322ca4da2e":
        "The following is the Codex agent history added since your last approval assessment.",
}


def guardian_rollout(root, sid, first, parent=PARENT) -> Path:
    meta = {"id": sid, "cwd": "/work"}
    if parent:
        meta.update(source={"subagent": {"other": "guardian"}}, parent_thread_id=parent)
    path = Path(root) / "sessions" / "2026" / "12" / "11" / f"rollout-2026-12-11T00-20-05-{sid}.jsonl"
    return _write(path, [
        {"timestamp": "2026-12-10T16:20:05Z", "type": "session_meta", "payload": meta},
        {"timestamp": "2026-12-10T16:20:05Z", "type": "response_item",
         "payload": {"type": "message", "role": "user",
                     "content": [{"type": "input_text", "text": first}]}},
        {"timestamp": "2026-12-10T16:20:09Z", "type": "response_item",
         "payload": {"type": "message", "role": "assistant",
                     "content": [{"type": "output_text", "text": '{"outcome":"allow"}'}]}},
    ])


class GuardianTitleTest(FinderCase):
    def rows_by_id(self):
        return {r["id"]: r for r in self.rows()}

    def test_named_and_unnamed_reviews_share_one_title(self):
        root = self.roots["cx"]
        for sid, first in GUARDIANS.items():
            guardian_rollout(root, sid, first)
        named = next(iter(GUARDIANS))
        (root / "session_index.jsonl").write_text(
            json.dumps({"id": named, "thread_name": "Guardian review"}) + "\n",
            encoding="utf-8")
        rows = self.rows_by_id()
        for sid in GUARDIANS:
            self.assertEqual(rows[sid]["title"], "[guardian] Guardian review", sid)
            self.assertEqual(rows[sid]["parent"], PARENT)
            self.assertTrue(find_session.is_sub(rows[sid]))

    def test_old_review_without_parent_id_gets_same_title(self):
        sid = "01a1ffff-0000-7000-8000-000000000001"
        guardian_rollout(self.roots["cx"], sid,
                         "The following is the Codex agent history added since your last approval assessment.",
                         parent=None)
        row = self.rows_by_id()[sid]
        self.assertEqual(row["agent"], "guardian")
        self.assertEqual(row["title"], "[guardian] Guardian review")

    def test_unnamed_review_keeps_its_prompt_searchable(self):
        sid = "01a260c5-5374-70c0-b12a-2700fce0d757"
        guardian_rollout(self.roots["cx"], sid, GUARDIANS[sid])
        row = self.rows_by_id()[sid]
        self.assertTrue(row["first_user"].startswith("The following is the Codex agent history"))
