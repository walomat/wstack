# Finding work worth doing

The question: which open issue would a maintainer be glad to see fixed, by
someone they don't know, this week?

## Learn what maintainers want

Look at the last 20 or so merged and closed PRs, plus recent issue replies.
Note who merges, how fast outside PRs move, what gets turned down, and which
labels mean yes (`help wanted`, `accepted`, `confirmed`). A maintainer saying
"PRs welcome" beats any label. If outside PRs sit for months, say so.

Read code for unreported bugs only when open issues run dry, and count those as
low demand.

## Rule out first

Reject these before scoring, with
`pullr.py note <repo> <key> --status rejected --reason "..."`:

- `pullr.py overlap <repo> <issue>` isn't clear: closed, assigned, or a fix is
  underway. It only sees linked PRs, so also search open and closed PRs by
  keyword and changed file.
- A maintainer declined it, or it's still a design debate.
- The behavior is intended. Check tests, docs, and `git log`.
- You can't reproduce it or test a fix here.

## Score the rest

Rate each factor 0 to 5 and save it. The script does the math.

| Factor | Weight | 5 means |
|---|---|---|
| `demand` | 30 | A maintainer asked for this fix |
| `impact` | 25 | Common use breaks, or data is lost |
| `provable` | 20 | It fails on demand, and a test can catch it |
| `small` | 15 | One cause, a diff read in minutes |
| `clear` | 10 | Everyone agrees on the right behavior |

```bash
pullr.py note acme/app 412 --issue 412 --title "Retry drops the folder" \
  --score '{"demand":5,"impact":4,"provable":5,"small":4,"clear":5}' \
  --confidence high --evidence "Maintainer confirmed it in the thread"
pullr.py rank acme/app
```

Confidence (`low`, `medium`, `high`) says how sure you are of the evidence. It
never changes the score. Report the two side by side.

Skip anything under 60 unless the user picked it. If nothing clears the bar,
say that and open nothing.
