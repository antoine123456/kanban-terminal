import asyncio
import os
import tempfile
import unittest

from kanban_terminal.app import KanbanApp, color_name, file_colors, tag_color
from kanban_terminal.model import Board, columns_rule, sort_milestones
from kanban_terminal.snippets import table_tags

NOTES = """## Règles
- columns: Lire, En cours de lecture, Archivé

## Tags
| tag | description | couleur |
|---|---|---|
| @roman | les romans | vert |
| *v1 | version 1 | #ff00aa |
| @x | rien | pasunecouleur |

## Livres
- [Lire] Dune @roman
- [en cours de lecture] Le Horla
- [X] Germinal
- un livre sans marque
- [ui] une marque inconnue

## Pending
- une idée
"""


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class FreeColumnsTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".md")
        os.write(fd, NOTES.encode()); os.close(fd)
        self.b = Board(self.path)

    def tearDown(self):
        os.remove(self.path)

    def card(self, start):
        return next(c for c in self.b.cards if c.text.startswith(start))

    def test_columns_from_the_rules(self):
        self.assertEqual(columns_rule(["## Règles", "- colonnes: A, B,  , A"]), ["A", "B"])
        self.assertIsNone(columns_rule(["## Idées", "- columns: A, B"]))   # only in the Rules
        self.assertEqual(self.b.columns, [("c0", "Lire"), ("c1", "En cours de lecture"), ("c2", "Archivé")])
        self.assertEqual((self.b.first_key, self.b.done_key), ("c0", "c2"))

    def test_the_mark_is_the_column(self):
        cols = {c.text: c.col for c in self.b.cards}
        self.assertEqual(cols["Dune"], "c0")
        self.assertEqual(cols["Le Horla"], "c1")               # case ignored, a long name
        self.assertEqual(cols["Germinal"], "c2")               # [X]: the last
        self.assertEqual(cols["un livre sans marque"], "c0")   # a card, not a note of the one above
        self.assertEqual(cols["une idée"], "c0")               # Pending is a section like the others
        self.assertIsNone(self.card("Dune").custom_mark)       # the column isn't shown as a tag
        self.assertEqual(self.card("une marque").custom_mark, "ui")
        self.assertIn("Pending", self.b.work_sections)

    def test_move_and_add(self):
        self.b.move(self.card("Dune"), "c1")
        self.assertIn("- [En cours de lecture] Dune @roman", read(self.path))
        self.b.move(self.card("une marque"), "c2")
        self.assertIn("- [Archivé] une marque inconnue @ui", read(self.path))   # [ui] kept as a tag
        self.b.add("Candide", "Livres", "c1")
        self.assertIn("- [En cours de lecture] Candide", read(self.path).split("## Pending")[0])

    def test_milestone_keeps_the_column(self):
        out = sort_milestones(NOTES.replace("- [Lire] Dune @roman", "- [Lire] Dune *v1 @roman").split("\n"))
        self.assertIn("- [Lire] Dune @roman @v1", out)
        self.assertNotIn("@Lire", "\n".join(out))

    def test_colours_from_the_tags_table(self):
        self.assertEqual(self.b.tag_colors, {"roman": "vert", "v1": "#ff00aa", "x": "pasunecouleur"})
        self.assertEqual(self.b.tag_info["roman"], "les romans")
        self.assertEqual(table_tags(NOTES.split("\n"))["roman"], "les romans")   # snippets: the description only
        self.assertEqual(color_name("Bright red"), "bright_red")
        self.assertIsNone(color_name("pasunecouleur"))
        self.assertEqual(file_colors(self.b.tag_colors), {"roman": "green", "v1": "#ff00aa"})

    def test_ui(self):
        async def run():
            app = KanbanApp(self.path, repo=None)
            app.gh.available = False
            async with app.run_test(size=(140, 16)) as pilot:
                await pilot.pause()
                self.assertEqual([len(app.shown[k]) for k in ("c0", "c1", "c2")], [4, 1, 1])
                self.assertEqual(tag_color("roman"), "green")    # the file's colour
                self.assertEqual(tag_color("v1"), "#ff00aa")
                self.assertEqual(app.focused_col(), "c0")
                await pilot.press("shift+right")                  # Dune → « En cours de lecture »
                await pilot.pause()
                self.assertIn("- [En cours de lecture] Dune @roman", read(self.path))
                self.assertEqual(app.focused_col(), "c1")
                await pilot.press("3")                            # → « Archivé »
                await pilot.pause()
                self.assertIn("- [Archivé] Dune @roman", read(self.path))
                await pilot.press("a", *"Candide", "enter")      # in the column you're in
                await pilot.pause()
                self.assertIn("- [Archivé] Candide", read(self.path))
                # the columns change in the file: the board follows
                text = read(self.path).replace("- columns: Lire, En cours de lecture, Archivé", "- columns: Lire, Fini")
                with open(self.path, "w", encoding="utf-8") as f:
                    f.write(text)
                app.reload()
                await pilot.pause()
                await pilot.pause()
                self.assertEqual([w.id for w in app.query(".col")], ["col-c0", "col-c1"])
                # no more « columns: »: the four again
                text = read(self.path).replace("- columns: Lire, Fini\n", "")
                with open(self.path, "w", encoding="utf-8") as f:
                    f.write(text)
                app.reload()
                await pilot.pause()
                await pilot.pause()
                self.assertEqual(len(app.query(".col")), 4)
                self.assertIn("inbox", app.shown)
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
