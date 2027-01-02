---
name: opendiscourse-ship
description: 'Take finished OpenDiscourse work from a worktree to a merged pull request, and leave Linear, the log and the folders in order. Use when work is ready to commit, push, open as a pull request or merge, when checks fail on a pull request, or when asked to ship.'
---

# OpenDiscourse ship

## Steps

1. **Rebase and look for clashes.** `git fetch && git rebase origin/main`. Compare your files with those of other open pull requests
   (`gh pr list --json number,files`). On a clash, tell its owner and agree who goes first.
2. **Check locally.** `just check-fast`; the tests of any database code you changed (`just check-db`, in parts that can run side by side);
   the built page if `web/` changed. Say what was not run.
3. **Log it.** One new file in `docs/log/` as its README says.
4. **Open it.** Small commits, then a pull request whose text says what is now true, what was checked, what is not done, and the Linear issue.
5. **Read the automatic reviews.** They arrive some minutes after the checks start:
   `gh api repos/{owner}/{repo}/pulls/<n>/comments` and `gh pr view <n> --comments`. For each: correct, then fix it with a test and reply; wrong,
   then reply why. Push, and repeat until a push brings no new valid remark.
6. **Merge that exact commit.** `git pull` first (a formatting bot may have added a commit), then start it so that it outlives your turn:
   `systemd-run --user --unit=od-ship-<n> "$PWD/scripts/merge_pr.sh" <n> <full commit>`
   It waits for all checks, runs again only a Mac job that GitHub cancelled, and stops if the commit changed or a check failed. Read
   `journalctl --user -u od-ship-<n>` once at the end; do not poll.
7. **After the merge:** Linear issue to Done with the link and the counted result, your worktree and branch removed. Before removing it, run
   `git status` and check that nothing is left in it.
   First look for source files in it: `git status --porcelain --ignored`, and count the rows of `ingest.artifact` whose
   `local_path` starts with the folder's path. Files the database points to are evidence: copy them into `DATA_ROOT`,
   compare the checksum, correct `local_path`, and only then remove the folder. A live load is run from the main checkout.

## Stop and ask

- The pull request is the operator's or another session's: only they decide the merge.
- A check fails for a reason you did not cause: show it, do not work around it.
- The change deletes data, rewrites published rows, or touches `.env`.
