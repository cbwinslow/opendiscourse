#!/bin/bash
# merge_pr.sh NUMBER COMMIT: wait for the checks, merge that exact commit, update the main folder (skill opendiscourse-ship).
# A cancelled check counts as not passed: --watch alone let #281 merge after GitHub cancelled the macOS job.
R=cbwinslow/opendiscourse
sleep 60
for try in 1 2 3 4 5; do   # GitHub cancels a macOS job it finds no machine for (zero steps); only that is run again
  gh pr checks "$1" -R $R --watch -i 30 >/dev/null
  U=$(gh pr checks "$1" -R $R 2>/dev/null | awk -F"\t" '$2=="fail"{print $4}'); [ -z "$U" ] && break
  for u in $U; do J=${u##*/job/}; S=$(gh api "repos/$R/actions/jobs/$J" -q '"\(.conclusion) \(.steps|length)"' 2>/dev/null)
    [ "$S" = "cancelled 0" ] || { echo "STOPPED: a check on #$1 failed: $u"; exit 1; }; done
  [ $try = 5 ] && { echo "STOPPED: no macOS machine for #$1 after 5 tries"; exit 1; }
  gh run rerun --failed -R $R "$(echo "$U" | head -1 | sed -E 's#.*/runs/([0-9]+)/.*#\1#')"; sleep 90
done
C=$(gh pr checks "$1" -R $R 2>/dev/null)
B=$(awk -F"\t" 'NF>1 && $2!="pass" && $2!="skipping"{print $1"="$2}' <<<"$C")
[ -z "$B" ] || { echo "STOPPED: #$1 not green: $B"; exit 1; }
N=$(awk -F"\t" '$2=="pass" && ($1=="fast"||$1=="test"||$1~/^portable/)' <<<"$C" | wc -l)
[ "$N" -ge 5 ] || { echo "STOPPED: only $N of 5 test jobs passed on #$1"; exit 1; }
gh pr merge "$1" -R $R --squash --match-head-commit "$2" || { echo "STOPPED: #$1 did not merge"; exit 1; }
cd "$(git -C "$(dirname "$0")" worktree list --porcelain | sed -n "1s/^worktree //p")" && git fetch -q && git merge --ff-only origin/main || { echo "STOPPED: main folder not updated"; exit 1; }
echo "DONE: #$1 merged and main folder updated"
