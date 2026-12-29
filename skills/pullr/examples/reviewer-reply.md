> [!NOTE]
> 🤖 **Claude Opus 5.6 responding on behalf of octocat**

You're right, a second retry still lost the folder. The first retry kept it, but stored a job without it for the next attempt.

Fixed in 3f2c1ab. The new test fails twice before succeeding, and it failed on the previous commit with `expected "Photos/2026", received "/"`.
