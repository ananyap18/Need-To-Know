---
description: Summarize a chapter's progress (current chapter by default, or pass a number)
argument-hint: "[chapter number]"
---

Summarize chapter $ARGUMENTS of the NeedToKnow plan (if no number was given, use the current
chapter: the first one in `PLAN.md` with an unchecked box).

Read `PLAN.md`, `HISTORY.md` and `MEMORY.md`, and the chapter branch's commits:
`git log --oneline main..chapter-N-<topic>`.

Reply in this shape, short and in plain words:

- **Chapter N: title.** Its 30-second summary, in one sentence.
- **Done:** each ticked task in a line, with what it delivered.
- **Left:** each unchecked task in a line; mark the next one.
- **Done-when check:** what still stands between the chapter and its **Done when** line.
- **Decisions and gotchas** recorded in `MEMORY.md` during this chapter.
- **Branch:** commits ahead of `main`, whether it's pushed, and whether it's ready for a PR.

Don't change any files.
