# wstack

The agent skills I use, in one place. They work in Claude Code and Codex.

## Skills

### Mine

| Skill | Say | What it does |
|---|---|---|
| [`pullr`](skills/pullr/README.md) | "pullr" + a repo | Finds an issue maintainers want fixed, proves the fix, and follows the PR through review. Never merges. |

Try it without writing anything to GitHub:

```text
/pullr owner/repo --discover     # Claude Code
$pullr owner/repo --discover     # Codex
```

### From tstack

Copied unchanged from [t3dotgg/tstack](https://github.com/t3dotgg/tstack) by
Theo Browne, at commit `b4260d8`.

| Skill | Say | What it does |
|---|---|---|
| `full-send` | "full send" | Takes a change to a merged PR with nobody watching: proves it, reviews it, files it, babysits it, merges it. |
| `full-stop` | "full stop" | Same as `full-send`, but stops when the PR is ready for you to merge. |
| `council` | "council" | Gets review from three models from different providers, and loops until they agree. |
| `sol-loop` | "sol loop" | Reviews a change with GPT Sol in a loop until both agents agree. |
| `file-pr` | "file a PR" | Files a short PR that leads with the problem, not an inventory of changes. |
| `takeover` | "take over" | Finishes someone else's PR, branch, or agent thread, and keeps their credit. |
| `babysit-pr` | "babysit" | Watches a PR through CI and review bots, and fixes the real findings. |
| `modernize` | "modernize" | Rebases an old PR and decides if it should still exist. |
| `catch-up` | "catch up" | Gets you back into an old thread: drops and cleans up obsolete work, or modernizes it and summarizes where it stands. |
| `leaving-pr-comments` | (automatic) | Formats comments that an agent posts on your behalf. |

Some skills call others. Install the ones they need too:

- `full-send` uses `sol-loop`, `file-pr`, and `babysit-pr`.
- `full-stop` uses `full-send`.
- `takeover` uses `modernize`, `file-pr`, `babysit-pr`, and `leaving-pr-comments`.
- `file-pr`, `babysit-pr`, `modernize`, and `catch-up` use `leaving-pr-comments`.

## Install

```bash
git clone https://github.com/walomat/wstack
mkdir -p ~/.claude/skills && cp -R wstack/skills/* ~/.claude/skills/   # Claude Code
mkdir -p ~/.agents/skills && cp -R wstack/skills/* ~/.agents/skills/   # Codex
```

This replaces files in skills you already have under the same names. To install
or update only `pullr`, see [its page](skills/pullr/README.md#install).

## Requirements

- An authenticated [GitHub CLI](https://cli.github.com) (`gh`).
- Python 3.9 or newer for `pullr` and `babysit-pr`.
- `council` and `sol-loop` need subagents on other providers' models.

## Add a skill

Create `skills/<name>/SKILL.md` with a `name` and a `description` that says
what triggers it. Then add a row to the table above.

## License

[MIT](LICENSE). The tstack skills keep
[their own MIT notice](licenses/tstack-LICENSE).
