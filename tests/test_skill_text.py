"""SKILL.md is what the master follows: every command in it must exist and run as written."""
import os
import re
import shlex
import unittest

from helpers import A, B, SKILL, W1, ProjectCase

SCRIPTS = ("focus.py", "memory.py", "bridge-inbox.py", "sweep.py", "reports.py", "pending-start.py")
SPAN = re.compile(r"`(?:python3 -I \S*/)?((?:%s) [^`]*)`" % "|".join(map(re.escape, SCRIPTS)))

with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
    TEXT = handle.read()


def commands():
    # The cron prompt quotes its commands with backticks too, so this finds them as well.
    return sorted(set(SPAN.findall(TEXT)))


class SkillTextTest(ProjectCase):
    def argv(self, command, other):
        values = {"N": self.notes, "id": other, "sid": W1, "name": "job", "title": "t", "path": "apps/web",
                  "branch": "feat/x", "worktree": self.repo, "n": "7", "text": "words", "kind": "fact",
                  "brief": "/tmp/brief.md", "file": "-"}

        def value(match):
            self.assertIn(match.group(1), values, f"unknown placeholder in: {command}")
            return shlex.quote(values[match.group(1)])

        return shlex.split(re.sub(r"<([A-Za-z]+)>", value, command))

    def test_every_command_is_accepted_by_its_script(self):
        self.git_init()
        self.create("web", me=A)
        other = self.create("ios", me=B)
        self.assertGreater(len(commands()), 15)
        for command in commands():
            with self.subTest(command=command):
                script, *args = self.argv(command, other)
                if args[:1] == ["watch"]:
                    args.append("--once")
                r = self.run_script(script, args, me=A, stdin="[]")
                self.assertNotRegex(r.stderr, r"(?i)usage:|Traceback")

    def test_the_whole_flow_is_covered(self):
        found = " | ".join(commands())
        for needed in ("focus.py join", "focus.py attach", "focus.py list", "focus.py own", "focus.py move",
                       "focus.py claim", "focus.py release", "focus.py heartbeat", "memory.py add",
                       "memory.py lock", "memory.py unlock", "bridge-inbox.py register",
                       "bridge-inbox.py watch", "bridge-inbox.py quiet", "bridge-inbox.py unregister",
                       "sweep.py --notes", "reports.py --notes", "pending-start.py --notes <N> owner",
                       "pending-start.py --notes <N> add", "pending-start.py --notes <N> agent-start",
                       "pending-start.py --notes <N> agent-done", "pending-start.py --notes <N> done",
                       "pending-start.py --notes <N> tick"):
            self.assertIn(needed, found)

    def test_every_script_mention_names_the_notes_folder(self):
        for command in commands():
            if command not in ("bridge-inbox.py hook", "bridge-inbox.py list"):
                self.assertIn("--notes <N>", command)

    def test_nothing_from_the_single_bridge_setup_is_left(self):
        for old in ("--nonce", "register --repo", "{linked:true}", "BRIDGE_NOTES", "linked: true"):
            self.assertNotIn(old, TEXT)
        self.assertNotRegex(TEXT.lower(), r"pivo|unitvn|gitbook|cd-ctl")

    def test_front_matter_keeps_the_name(self):
        self.assertRegex(TEXT, r"\A---\nname: master-agent\ndescription: [^\n]+\n---\n")
        description = TEXT.split("\ndescription: ", 1)[1].split("\n", 1)[0]
        self.assertNotIn(": ", description)  # unquoted YAML: a second colon breaks the front matter
        self.assertLessEqual(len(description), 1024)


if __name__ == "__main__":
    unittest.main()
