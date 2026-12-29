<!-- Sample data. Title: Keep the selected folder when retrying a failed upload -->

When an upload failed and you pressed Retry, the file went to the root folder instead of the one you picked. It looked like the upload had vanished.

Retry rebuilt the job from the file alone, so the folder was dropped. It now reuses the original job.

Fixes #412

## Verification

- Added a test that fails an upload to `Photos/2026`, then retries it. On `main` it fails with `expected "Photos/2026", received "/"`. It passes on this branch.
- `npm test`: 214 passed. `npm run lint`: clean.
- Not checked: the mobile app, which has its own retry code.

**Risk:** if the folder is deleted between the failure and the retry, the retry now shows the usual "folder not found" error. Before, it saved to the root.

Created with Claude Opus 5.6 in Claude Code.
