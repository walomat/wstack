# Example: `--discover`

Sample data. `acme/app` and its issues are made up.

---

**acme/app** · 14 open issues read, 1 worth fixing, 2 skipped

**Fix next: [#412 Retrying a failed upload loses the selected folder](https://github.com/acme/app/issues/412)**
Score 92/100, confidence high

- A maintainer confirmed it and wrote "happy to take a PR".
- Retrying puts the file in the root folder, so people think it's gone.
- The steps in the issue are exact, and `upload.test.ts` already covers
  retries.

**Skipped**

- #398 Dark mode flashes white on load: fix already underway in #405.
- #371 Add a plugin system: maintainers are still debating the design.

Outside PRs here usually get a first reply within a week. AI help is allowed if
it's disclosed (`CONTRIBUTING.md`). Usage reserve: not measurable in this
session.

Nothing was written to GitHub. To fix it:
`pullr https://github.com/acme/app/issues/412`
