import asyncio
import os
import tempfile
import unittest

from kanban_terminal import tidy
from kanban_terminal.model import Board, parse, sort_milestones

FILE = """## Règles
- *v9 not a card

## Idées
- [ ] old

## v1
- [ ] already there @v1

ui:
- [ ] a ui card @ui @v1
## Correction
- [X] fixed

## Pending
- P1 *v1 add the colour @ui
  - a note
- P2 *v1 no tag at all
- P3 *v2 new milestone @bug
- [_] *v1 a new group @doc
- P4 **bold** and *italic* stay"""


def cards(text):
    return {c.text: (c.section, c.group, c.col, c.tags, c.notes) for c in parse(text.split("\n"))[0]}


class SortTest(unittest.TestCase):
    def test_to_the_milestone_section_and_tag_group(self):
        out = "\n".join(sort_milestones(FILE.split("\n")))
        got = cards(out)
        self.assertEqual(got["add the colour"], ("v1", "ui", "todo", ["ui", "v1"], ["a note"]))   # existing group, note kept
        self.assertEqual(got["no tag at all"][:2], ("v1", None))                                  # top of the section
        self.assertEqual(got["a new group"][:3], ("v1", "doc", "doing"))                           # group made, mark kept
        self.assertEqual(got["new milestone"][:2], ("v2", "bug"))                                  # section made
        self.assertLess(out.index("## v2"), out.index("## Correction"))                            # before the tail
        self.assertEqual(got["P4 **bold** and *italic* stay"][0], "Pending")
        self.assertIn("- *v9 not a card", out)                                                     # Règles: left alone
        self.assertNotIn("\n\n\n", out)
        self.assertEqual(sort_milestones(out.split("\n")), out.split("\n"))                        # stable

    def test_tidy_and_the_board_sort_too(self):
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, FILE.encode()); os.close(fd)
        try:
            tidy.tidy(path)
            self.assertEqual(cards(open(path, encoding="utf-8").read())["new milestone"][0], "v2")
            b = Board(path)
            b.add("from the board *v3 @ui")
            self.assertEqual(cards(open(path, encoding="utf-8").read())["from the board"][:3], ("v3", "ui", "todo"))
        finally:
            os.remove(path)
            snip = os.path.join(os.path.dirname(path), ".vscode", "markdown.code-snippets")
            if os.path.exists(snip):
                os.remove(snip)

    def test_typed_in_the_app(self):
        from kanban_terminal.app import KanbanApp
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, FILE.encode()); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None)
            app.gh.available = False
            async with app.run_test(size=(140, 20)) as pilot:
                await pilot.press("left", "a")                  # « À trier »
                await pilot.pause()
                await pilot.press(*"la couleur *v", "tab")       # * completes the milestone
                await pilot.pause()
                await pilot.press(*"@ui", "enter")
                await pilot.pause()
                self.assertEqual(cards(open(path, encoding="utf-8").read())["la couleur"][:2], ("v1", "ui"))
                self.assertEqual(app.current().text, "la couleur")   # selected where it went
        try:
            asyncio.run(run())
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
