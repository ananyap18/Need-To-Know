---
description: Pick up the next unchecked task in PLAN.md and start it on the chapter branch
---

Start the next task of the NeedToKnow plan.

1. Read `PLAN.md`, the newest entry in `HISTORY.md`, and `MEMORY.md`.
2. Find the current chapter (the first one with an unchecked box) and its first unchecked task.
3. Make sure you are on that chapter's branch, `chapter-N-<topic>`. If it doesn't exist yet,
   tell the user and propose creating it from an up-to-date `main`; never commit to `main`.
4. In a few lines, tell the user which task it is, what "done" looks like for it, and your
   plan as small Conventional Commits. If it needs more than a few commits, propose splitting
   it in `PLAN.md` first.
5. Build it. Any change to search, answers, agent tools, caching or memory comes with a leak
   test reusing the permission matrix. All checks must pass on every commit:
   `cd backend && uv run pytest && uv run ruff check . && uv run mypy`.
6. When it's done: tick the box in `PLAN.md`, add a short `HISTORY.md` entry (what changed,
   why, what's next), and record decisions and gotchas in `MEMORY.md`.
7. Ask before pushing, merging, deploying or deleting anything.

$ARGUMENTS
