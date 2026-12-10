"""One-shot calls: an Antigravity conversation runs `claude -p` through its claude /
claude-review skill and leaves a sidecar with agent "call:<mode>"."""
from __future__ import annotations

from tests.sf_testkit import FinderCase, cl_session, find_session, write_sidecar

AG_CALLER = "8824e099-e63d-4d81-9e1b-302e6184eb40"
CL_CALL = "5f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b"


class CallTest(FinderCase):
    def setUp(self) -> None:
        super().setUp()
        t = cl_session(self.roots["cl"], CL_CALL, first="Review the uncommitted changes")
        write_sidecar(t, src="ag", id=AG_CALLER, agent="call:review",
                      title="Review the uncommitted changes")

    def test_call_row_points_at_the_caller(self):
        row = self.only(self.rows(), CL_CALL)
        self.assertEqual(row["parent"], AG_CALLER)
        self.assertEqual(row["parent_src"], "ag")
        self.assertEqual(row["agent"], "call:review")
        self.assertTrue(find_session.is_call(row))
        self.assertTrue(find_session.is_sub(row))  # hidden from the plain list

    def test_link_note_says_call_not_sub_agent(self):
        row = self.only(self.rows(), CL_CALL)
        self.assertEqual(find_session.link_note(row),
                         "↳ one-shot call (review) made by ag|8824e099")

    def test_caller_counts_calls_separately(self):
        call = self.only(self.rows(), CL_CALL)
        caller = {"src": "ag", "id": AG_CALLER, "host": "", "title": "Lead",
                  "mtime": "2026-12-11 10:00", "bytes": 2048, "cwd": "", "first_user": ""}
        kids = find_session.children_of([caller, call])
        out = find_session.fmt([caller], kids=kids)
        self.assertIn("+ 1 call(s) to other agents", out)
        self.assertNotIn("sub-agent", out)

    def test_side_chat_is_not_a_call(self):
        self.assertFalse(find_session.is_call({"agent": "side"}))
        self.assertFalse(find_session.is_call({"agent": ""}))
