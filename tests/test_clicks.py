import asyncio
import os
import tempfile
import unittest

from kanban_terminal.app import Ask, KanbanApp
from kanban_terminal.autotag import suggest, words
from kanban_terminal.model import Board

FILE = """## Idées
- [ ] la couleur des tags dans le tableau @ui
- [ ] couleur du titre et des tags @ui @splash
- [ ] le gantt et sa ligne rouge @gantt

## Pending
"""


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class AutoTagTest(unittest.TestCase):
    def test_words(self):
        self.assertEqual(words("La Couleur des tags (#12) @ui *v1"), {"couleur", "tags"})

    def test_suggest(self):
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, FILE.encode()); os.close(fd)
        cards = Board(path).cards
        self.assertEqual(suggest("changer la couleur des tags", cards)[0], "ui")
        self.assertNotIn("ui", suggest("la couleur @ui", cards))           # already there
        self.assertEqual(suggest("la ligne rouge du gantt", cards), ["gantt"])
        self.assertEqual(suggest("rien à voir", cards), [])
        os.remove(path)


class ClicksTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".md")
        os.write(fd, FILE.encode()); os.close(fd)

    def tearDown(self):
        os.remove(self.path)

    def test_clicks_and_the_field(self):
        async def run():
            app = KanbanApp(self.path, repo=None)
            app.gh.available = False
            async with app.run_test(size=(120, 24)) as pilot:
                await pilot.pause()
                # a double click on a card: it is edited
                await pilot.click("#list-todo", offset=(3, 1), times=2)
                await asyncio.sleep(app.CLICK_CHAIN_TIME_THRESHOLD + 0.2)
                await pilot.pause()
                self.assertIsInstance(app.screen, Ask)
                self.assertEqual(app.screen.title_, "Modifier la carte")
                self.assertTrue(app.screen.query_one("Input").value.startswith("couleur du titre"))
                # a click outside the box: closed, what is written kept
                app.screen.query_one("Input").value = "couleur du titre, changée @ui @splash"
                await pilot.click(offset=(1, 1))
                await pilot.pause()
                self.assertNotIsInstance(app.screen, Ask)
                self.assertIn("- [ ] couleur du titre, changée @ui @splash", read(self.path))
                # a double click on the empty part of a column: a new card there
                await pilot.click("#list-doing", offset=(3, 6), times=2)
                await asyncio.sleep(app.CLICK_CHAIN_TIME_THRESHOLD + 0.2)
                await pilot.pause()
                self.assertIsInstance(app.screen, Ask)
                self.assertIn("En cours", app.screen.title_)
                # auto tag (⌃T), then a tag from the menu
                await pilot.press(*"la ligne rouge", "ctrl+t")
                await pilot.pause()
                self.assertEqual(app.screen.query_one("Input").value, "la ligne rouge @gantt ")
                app.screen.picked(type("E", (), {"value": "splash", "select": app.screen.query_one("#tag-menu")})())
                await pilot.pause()
                self.assertEqual(app.screen.query_one("Input").value, "la ligne rouge @gantt @splash ")
                await pilot.press("enter")
                await pilot.pause()
                self.assertIn("- [_] la ligne rouge @gantt @splash", read(self.path))
                # a triple click: the column full screen, again: all of them
                await pilot.click("#list-doing", offset=(3, 6), times=3)
                await asyncio.sleep(app.CLICK_CHAIN_TIME_THRESHOLD + 0.2)
                await pilot.pause()
                self.assertEqual(app.zoomed, "doing")
                self.assertNotIsInstance(app.screen, Ask)                  # not a double as well
                await pilot.click("#list-doing", offset=(3, 6), times=3)
                await pilot.pause()
                self.assertIsNone(app.zoomed)
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
