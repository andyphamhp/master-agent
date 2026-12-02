import glob
import json
import os
import unittest

from helpers import A, B, W1, W2, ProjectCase

LEGACY_STATE = {
    "sweep-state.json": '{"routed": {"1": "abc"}}',
    "reports-seen.json": json.dumps({W1: "t1", W2: "t2"}),
    "pending-starts.json": "{}",
    "agent-ledger.json": "{}",
    "away-state.json": '{"on": false}',
    "inbox.jsonl": '{"ts": "x"}\n',
    "inbox.offset": "13",
    "quiet-count": "1",
}
ITEMS = "# Open\n\n| # | Item |\n| --- | --- |\n| 1 | keep me |\n"


class MigrationTest(ProjectCase):
    def legacy(self):
        self.write(ITEMS, "open-items.md")
        self.write("# memory\n", "notes.md")
        self.write("brief", "briefs", "a.md")
        for name, text in LEGACY_STATE.items():
            self.write(text, "state", name)

    def test_migration_keeps_open_items(self):
        self.legacy()
        out = self.focus("join", "--title", "ios")
        self.assertIn("MIGRATED\tmain", out)
        self.assertIn("ASK\tmain", out)
        self.assertEqual(self.read("focus", "main", "open-items.md"), ITEMS)
        for name, text in LEGACY_STATE.items():
            self.assertEqual(self.read("focus", "main", "state", name), text, name)
            self.assertFalse(os.path.exists(self.path("state", name)), name)
        self.assertFalse(os.path.exists(self.path("open-items.md")))
        backup, = glob.glob(self.path("archive", "pre-focus-*"))
        self.assertEqual(self.read(backup, "open-items.md"), ITEMS)
        for name, text in LEGACY_STATE.items():
            self.assertEqual(self.read(backup, "state", name), text, name)

    def test_shared_files_stay_where_they_are(self):
        self.legacy()
        self.write("lock", "state", "memory.lock")
        self.write("{}", "state", "duty-sweep-state.json")
        self.focus("join", "--title", "ios")
        for parts in (("notes.md",), ("briefs", "a.md"), ("state", "memory.lock"),
                      ("state", "duty-sweep-state.json")):
            self.assertTrue(os.path.exists(self.path(*parts)), parts)

    def test_main_is_unattended_and_owns_the_old_sessions(self):
        self.legacy()
        self.focus("join", "--title", "ios")
        rec = self.record("main")
        self.assertIsNone(rec["session"])
        self.assertEqual(sorted(w["id"] for w in rec["workers"]), [W1, W2])
        self.focus("attach", "main", me=B)
        self.assertEqual(self.record("main")["session"]["host"], B)

    def test_migration_runs_once(self):
        self.legacy()
        self.focus("join", "--title", "ios")
        self.write("written later by an old bridge", "open-items.md")
        out = self.focus("join", "--title", "ios")
        self.assertNotIn("MIGRATED", out)
        self.assertIn("LEGACY_FILES", out)
        self.assertEqual(self.read("focus", "main", "open-items.md"), ITEMS)
        self.assertEqual(self.read("open-items.md"), "written later by an old bridge")

    def test_refuses_while_an_old_bridge_is_registered(self):
        self.legacy()
        with open(self.registry, "w") as f:
            json.dump({"bridges": [{"repo": self.repo, "notes": self.notes, "session": "s"}]}, f)
        out = self.focus("join", "--title", "ios", ok=False)
        self.assertIn("LEGACY_BRIDGE", out)
        self.assertEqual(self.read("open-items.md"), ITEMS)
        self.assertEqual(self.focus_ids(), [])

    def test_fresh_project_has_nothing_to_migrate(self):
        out = self.focus("join", "--title", "ios")
        self.assertNotIn("MIGRATED", out)
        self.assertEqual(self.focus_ids(), ["ios-aaaa"])


if __name__ == "__main__":
    unittest.main()
