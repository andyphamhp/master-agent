# master-agent

A Claude Code skill that turns one session into a **master (bridge) session**: it relays your commands to sessions it starts, reports their results back, tracks their PRs, and never does the work itself. Several master sessions can run on one project, each with its own focus and a shared memory.

## Requirements

| Needs | Why |
| --- | --- |
| Claude desktop app (Code tab) | Uses its session tools: `mcp__ccd_session__*`, `mcp__ccd_session_mgmt__*`, `mcp__ccd_pr__*`. It does not work in the plain CLI |
| `python3` (3.9+) | The helper scripts (stdlib only) |
| `gh` CLI, signed in | PR, review and CI status in the sweep |
| A git repository | The notes folder lives in `<repo>/.claude/session-bridge-notes/` |

## Install

```bash
cp -R master-agent ~/.claude/skills/master-agent
```

The path matters: `SKILL.md` and the Stop hook call the scripts as `~/.claude/skills/master-agent/<script>`.

### Stop hook (what it does, and why it is global)

The inbox needs a Stop hook so a worker's turn end wakes the right master. Add to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "Stop": [
      { "hooks": [ { "type": "command", "command": "python3 -I ~/.claude/skills/master-agent/bridge-inbox.py hook" } ] }
    ]
  }
}
```

The hook runs after **every** Claude Code session on the machine. It reads the session's id and working directory, appends one line to a local inbox file when the session belongs to a registered master, and always exits 0. It makes no network calls. It writes `~/.claude/session-bridge/bridges.json` (the registry) and files under `<repo>/.claude/session-bridge-notes/`. Remove the hook to turn the inbox off; the sweep still works.

## Use

Say "act as the master agent" (or run `/master-agent`) in a session. The session joins a focus, reads the notes, arms the sweep, and from then on starts planning sessions for new tasks and relays between you and its workers.

Project-specific rules (PR flow, plan format, review bot, CD command) go in `<repo>/.claude/session-bridge-notes/notes.md` and `config.json`, not in the skill.

## Away mode

Optional and opt-in. The app refuses to start a session on a turn you did not write. Away mode never works around that: a refused start waits for you, and only if you enabled Away mode does the master start a background subagent for it instead. Leave it off if you do not want unattended work.

## Tests

```bash
python3 -I -m unittest discover -s tests
```

## License

MIT, see `LICENSE`.
