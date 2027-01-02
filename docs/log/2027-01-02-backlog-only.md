# Work the backlog before adding anything

2027-01-02. Operator decision. Rules only: no code, schema or data change.

- New rule "Backlog first" in `AGENTS.md`. It replaces "proactive initiative" and "three recommendations in every reply", which kept adding work while
  older work stayed open.
- No new source, feature or study until the open "finish or fix" issues in Linear are done, unless the operator asks. At most two issues `In Progress`.
- `docs/TAKEOVER-PLAN.md` section 4 puts research and new sources on hold behind the fixes.
- Claude, OpenCode and Gemini work side by side (operator). `AGENTS.md` now says how: claim the issue, push often, leave other tools' branches alone,
  and have a different tool check the work before it merges. This replaces "Claude owns the whole project".
- Each tool now takes work from its own list on the coordination board (Linear CLO-319). Provider terms read on 2027-01-02: Google's Antigravity terms (section 6) permit calling the unmodified
  tool from another harness, by ACP or headless; they forbid using its login tokens in other software. OpenCode documents `opencode acp`.
  The "do not delegate to Gemini" rule came from unreviewed merges (#26), not from a provider's policy.
