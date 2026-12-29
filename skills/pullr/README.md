# pullr

Find an issue maintainers want fixed, prove the fix, and follow the PR through
review.

It's an agent skill for Claude Code and Codex. Start with a run that can't
write to GitHub:

```text
/pullr owner/repo --discover     # Claude Code
$pullr owner/repo --discover     # Codex
```

You get a short list with reasons. This one is sample data:

> **Fix next: #412 Retrying a failed upload loses the selected folder**
> Score 92/100, confidence high
>
> - A maintainer confirmed it and wrote "happy to take a PR".
> - Retrying puts the file in the root folder, so people think it's gone.
>
> **Skipped**
>
> - #398 Dark mode flashes white on load: fix already underway in #405.

If you like the pick, give pullr the issue URL.

## What to type

Shown for Claude Code. In Codex, type `$pullr`.

| Type | What happens | Writes to GitHub? |
|---|---|---|
| `/pullr owner/repo --discover` | Ranks open issues and says what it skipped and why. | No |
| `/pullr owner/repo --local` | Fixes and proves the best one on a local branch. | No |
| `/pullr owner/repo` | Finds, fixes, and proves issues, opens PRs, and answers review. | **Yes** |
| `/pullr <issue URL>` | Same, for that issue. | **Yes** |
| `/pullr <PR URL> --review` | Looks for ways the PR is wrong and tells you. | No |
| `/pullr --status` | Shows what's submitted, passing CI, approved, and merged. | No |
| `/pullr owner/repo --resume` | Picks up where it stopped. | Only if that run could |

Leave out the repo to use the one you're in. `--limit N` caps new PRs, or issues
listed with `--discover`. The default is 3.

pullr never merges, force-pushes, or signs a CLA. It stops if the repo doesn't
take AI contributions.

## What it writes

See a sample [PR body](examples/pr-body.md) and
[reviewer reply](examples/reviewer-reply.md). Both say an AI wrote
them.

## Install

If you already have a skill folder called `pullr`, move it first.

```bash
git clone https://github.com/walomat/wstack

# Claude Code
mkdir -p ~/.claude/skills && cp -R wstack/skills/pullr ~/.claude/skills/

# Codex
mkdir -p ~/.agents/skills && cp -R wstack/skills/pullr ~/.agents/skills/
```

To update, get the latest version and replace the installed copy. This repo keeps
a single commit, so a plain `git pull` won't work, and the reset drops any edits
you made inside the clone:

```bash
git -C wstack fetch && git -C wstack reset --hard origin/main

# Claude Code
rm -rf ~/.claude/skills/pullr && cp -R wstack/skills/pullr ~/.claude/skills/

# Codex
rm -rf ~/.agents/skills/pullr && cp -R wstack/skills/pullr ~/.agents/skills/
```

On Windows, run these in Git Bash. Restart the app if the skill doesn't show up.

## Requirements

- `git` and a signed-in [GitHub CLI](https://cli.github.com) (`gh`).
- Python 3.9 or newer, with nothing to install.

## Make it yours

Put preferences in your `CLAUDE.md` or `AGENTS.md`, so updates don't erase them:

```md
For pullr: review with GPT Sol. Only pick issues labeled "help wanted".
```

- **Saved progress** lives in `~/.local/state/pullr`. Set `PULLR_STATE` to move
  it.
- **Usage reserve:** pullr stops with 10% of your Claude session or Codex week
  left, when it can read the number. Codex works on its own. Claude Code only
  gives it to status line scripts, so have yours save its input to a file and
  set `PULLR_CLAUDE_USAGE` to that path. Otherwise pullr says it couldn't
  measure it.

## How it works

One skill picks a playbook: [bug](references/playbooks/bug.md),
[performance](references/playbooks/performance.md),
[review](references/playbooks/review.md), or
[CI failure](references/playbooks/ci-failure.md). Issues are
[scored](references/ranking.md) mostly on whether maintainers
asked for the fix.

A [small script](scripts/pullr.py) checks the account, permission,
AI policy, duplicates, and proof before each PR. It's a guardrail, not a
sandbox: an agent with your `gh` login could still ignore it.

To run the tests, which never touch GitHub: `python3 -m unittest discover tests` from the
repo root

## Thanks

The writing style follows [tstack](https://github.com/t3dotgg/tstack) by Theo
Browne, including its comment callout. The playbook approach comes from
[pstack](https://github.com/cursor/plugins/tree/main/pstack) by Lauren Tan. You
don't need either one.
