# Our commands no longer lock Git

2026-12-31. Every `research-db` command asks Git which version of the code is running. `git status` also refreshes its index and holds
`index.lock` meanwhile. On the busy server it passed the 5-second limit, was killed, and the lock stayed: the next commit in that folder failed.

- Both places that ask (`command_tracker.py`, `ingestion/base.py`) now use `git --no-optional-locks`, which reads without locking.
- A lock that stayed behind has 0 bytes and no running `git` process. Check both before you move it away, and only in your own worktree.
