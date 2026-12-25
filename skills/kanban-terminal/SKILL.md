---
name: kanban-terminal
description: Work from an idea file shown by kanban-terminal (idee.md, ideas.md, TODO.md with « ## Pending », « ## Plan », cards « - [ ] … @tag (#12) »). Use when the user says « continue with the pending », « traite le pending », asks to add or move cards, to plan work on the Gantt, or to set up kanban-terminal in a project.
---

# kanban-terminal

The user follows your work live in **kanban-terminal**: the board (`kanban`) and its
Gantt (key **G**, or `gantt idee.md`) read the project's idea file and redraw at every
save. The full format is in `~/Documents/kanban-terminal/docs/pour-claude.md`: read it
once per session before your first change to the file.

## The file is shared: targeted edits only

The user edits it at the same time, and `kanban-tidy --watch` tidies it at every save.

- Change it **line by line** with Edit, after reading the lines you change. Never Write
  the whole file, never a script that reads it all and writes it back.
- A line the user changed meanwhile keeps their version.
- If an older version comes back (an editor saving over), say so and redo only your own changes.

## « Continue with the pending »

1. **Read** « ## Pending » (or Inbox / À trier): each `- Pn …` line is a request. A pasted
   log under an item is the proof of a bug: read it.
2. **Plan on the Gantt** before working: replace the content of « ## Plan » (just above
   Pending) with one card per step, `@claude` for yours, `@toi` last for what the user
   must try, each with its slots in real minutes:
   ```markdown
   - [ ] fix the double « su sus » (#41) @claude @bug
     - gantt: 0-2
   - [ ] try it @toi
     - gantt: 8-10
   ```
   Set `- start:` in « ## Règles » to the real time: `date "+%Y-%m-%d %H:%M"`.
   A typical step (a fix, a small function and its test) takes 1 to 3 minutes; docs
   and commit about 2.
3. **One GitHub issue per change** (`gh issue create`), its number `(#n)` in the card.
4. **While working**, keep the red line moving: the current step `[_]` with a note
   `  - at: 40%`, then `[X]` (remove the `at:` line). Update as you go, not at the end.
5. **When an item is done**, it leaves the Pending and becomes a `- [X] …` line in
   « ## Idées » (a bug: « ## Correction »), saying what was done, with `(#n)` and its
   tags. The commit closes the issue (`Closes #n`).
6. **A question**: the detailed answer goes in « ## Réponses détaillées » under
   `### the question`; under the item, one line `  → voir Réponses détaillées`. The item
   leaves the Pending once answered, unless the user still has to decide: then it stays,
   saying what is left to decide.
7. **Check** with `gantt idee.md` (one header line: done / total, ahead or late; if the
   pace « ×p » is far from 1, correct the next estimates).

## The format, in short

```markdown
## Règles                       no cards: rules, Gantt settings, « - version: 1.2 »,
- agents: claude, toi           « - columns: Lire, Archivé » (free columns: the mark
- unit: 1 min                   « - [Lire] … » is the card's column)
- start: 2026-12-25 12:07
## Tags                         | @tag | description | colour (optional) |
## Idées                        a section = a category
- [ ] to do · [_] doing · [X] done (#12) @v1 @bug
- [ ] an idea *v1 @ui           *v1: kanban files it under « ## v1 », group « ui: »
  - a note                      indented lines = the card's notes
## Correction
## Réponses détaillées          no cards
## Plan
## Pending                      the user's inbox, numbered by kanban-tidy (P1, P2…)
```

A new tag: `kanban-tidy` adds it to the Tags table « à décrire »; give it a real
description when you know what it means.

## Setting up a project

- `kanban` in a folder without an idea file creates `idee.md` with these sections.
- In the project's `CLAUDE.md`: `@~/Documents/kanban-terminal/docs/pour-claude.md`.
- `kanban-tidy --watch idee.md` (a VS Code task, runOn folderOpen) numbers the Pending and
  completes the tags at every save; `kanban-snippets` offers the tags while typing `@`.

## Commands

| Command | What it does |
|---|---|
| `kanban [file or folder]` | the board (G Gantt, U tests, ? help) |
| `gantt file [--by task] [--watch]` | the Gantt alone, once or live |
| `kanban-tidy [file] [--watch]` | tidies: Pending numbered, missing tags, snippets |
| `kanban-snippets [file]` | the tags offered while typing `@` in VS Code |
| `tests [folder]` | the project's tests, green / red bar (exit 1 when red) |
