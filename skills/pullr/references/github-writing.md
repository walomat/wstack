# GitHub writing

## Pull requests

Use the repo's template and title style. Recent merged PRs show both. The title
says what users get back:

> ❌ Refactor upload retry state handling

> ✅ Keep the selected folder when retrying a failed upload

The first one describes your work. The second tells a maintainer whether they
care.

Then, in this order:

1. What users ran into and why it mattered, in their terms.
2. The cause and the fix, in a few sentences. No file inventory.
3. **Verification:** what failed before, what passes now, the commands, and
   what you couldn't check. Only results you saw.
4. The risk, if there is a real one, and the issue link.
5. `Created with <model> in <harness>.`, unless the repo forbids it. Use the
   name the harness reports, or the harness alone if it reports none. Name any
   other agent that wrote part of the change. Never guess.

[A complete PR body](../examples/pr-body.md).

## Comments

Comment only when it moves the review forward. Open with this callout unless
the repo's policy rules it out, and put the answer below it:

```md
> [!NOTE]
> 🤖 **<model> responding on behalf of <public GitHub login>**

<Direct answer, then the evidence that supports it.>
```

The callout belongs in comments only, never in PR bodies or commits. Skip
thanks and status updates. If the reviewer is right, say what changed. If
they're not, show the run that says otherwise.

[A complete reply](../examples/reviewer-reply.md).

## Before posting

Keep each paragraph and bullet on one line. GitHub shows wrapped lines as line
breaks.

Write the text to a file outside the checkout, reread it as rendered Markdown,
and run `pullr.py check-text <file> --kind pr|comment`. It catches credentials,
home folders, emails, and layout mistakes. It can't tell whether a claim is
true or a customer name is private, so check those yourself.

`pullr.py comment <repo> <number> --body-file <file>` posts to the PR
conversation and returns the URL. It won't post the same text twice. For PRs
that pullr didn't open, it needs `--user-asked`, and only when the user did.

Replying inside an inline review thread isn't supported. Answer in the
conversation and link to the thread.
