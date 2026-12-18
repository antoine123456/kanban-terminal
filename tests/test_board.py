import asyncio
import os
import tempfile
import unittest

from kanban_terminal.model import Board

def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


SAMPLE = """## Règles

-> une règle

## Idées

- [ ] faire une page de connexion (#9) @v2
- [X] toggle type mode @v1
conjugaison:
- [_] tableau de conjugaison (#51)
laisse moi réfléchir
- Estoy aprendiendo
  - une note indentée

## Correction

- [X] police des indices (#121) @v1

## Pending

- [ui] 1. si la carte ne tient pas
  - sous-note
- pourquoi des points
"""


class BoardTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".md")
        os.write(fd, SAMPLE.encode()); os.close(fd)
        self.b = Board(self.path)

    def tearDown(self):
        os.remove(self.path)

    def text(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def card(self, start):
        return next(c for c in self.b.cards if c.text.startswith(start))

    def test_parse(self):
        cols = {c.text[:12]: c.col for c in self.b.cards}
        self.assertEqual(cols["faire une pa"], "todo")
        self.assertEqual(cols["toggle type "], "done")
        self.assertEqual(cols["tableau de c"], "doing")
        self.assertEqual(cols["1. si la car"], "inbox")
        self.assertEqual(len(self.b.cards), 6)  # « Estoy aprendiendo » is a note
        t = self.card("tableau")
        self.assertEqual(t.group, "conjugaison")
        self.assertIn("Estoy aprendiendo", t.notes)
        self.assertEqual(self.card("faire").tags, ["v2"])
        self.assertEqual(self.card("faire").issues, ["9"])
        self.assertEqual(self.card("1. si").custom_mark, "ui")
        self.assertEqual(self.b.work_sections, ["Idées", "Correction"])

    def test_mark_change_keeps_rest(self):
        self.b.move(self.card("faire"), "doing")
        self.assertIn("- [_] faire une page de connexion (#9) @v2\n", self.text())
        self.assertEqual(self.text().replace("- [_] faire", "- [ ] faire"), SAMPLE)

    def test_inbox_to_section_moves_block(self):
        self.b.move(self.card("1. si"), "todo", "Correction")
        t = self.text()
        self.assertIn("- [X] police des indices (#121) @v1\n- [ ] 1. si la carte ne tient pas @ui\n  - sous-note\n", t)
        self.assertNotIn("- [ui]", t)

    def test_back_to_inbox(self):
        self.b.move(self.card("police"), "inbox")
        self.assertIn("- pourquoi des points\n- police des indices (#121) @v1", self.text())

    def test_edit_after_external_change(self):
        c = self.card("police")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("# ajouté\n" + SAMPLE)          # lines shifted by someone else
        self.b.set_text(c, "police des indices, italique (#121) @v1")
        self.assertIn("- [X] police des indices, italique (#121) @v1", self.text())

    def test_add_and_issue(self):
        self.b.add("nouvelle idée")
        self.assertTrue(self.text().rstrip().endswith("- nouvelle idée"))
        self.b.add_issue(self.card("nouvelle"), 140, "v1")
        self.assertTrue(self.text().rstrip().endswith("- nouvelle idée (#140) @v1"))

    def test_swap_with_notes(self):
        self.b.swap(self.card("1. si la carte"), self.card("pourquoi"))
        self.assertIn("## Pending\n\n- pourquoi des points\n- [ui] 1. si la carte ne tient pas\n  - sous-note\n", self.text())

    def test_answers_section_has_no_cards(self):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("\n## Réponses détaillées\n\n### P1 une question\n- un point de la réponse\n")
        self.b.load()
        self.assertNotIn("Réponses détaillées", self.b.work_sections)
        self.assertFalse(any(c.section == "Réponses détaillées" for c in self.b.cards))

    def test_out_of_the_inbox_by_its_tags(self):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("- P3 une version 1 @ui @v1\n- P4 un bug @bug\n")
        self.b.load()
        self.b.move(self.card("P3 une version 1"), "todo")      # its milestone: « ## v1 », group « ui: »
        self.b.move(self.card("P4 un bug"), "doing")            # a bug: « Correction »
        self.b.move(self.card("pourquoi"), "todo")           # nothing: the first section
        got = {c.text: (c.section, c.group, c.col) for c in self.b.cards}
        self.assertEqual(got["une version 1"], ("v1", "ui", "todo"))
        self.assertEqual(got["un bug"], ("Correction", None, "doing"))
        self.assertEqual(got["pourquoi des points"][0], "Idées")

    def test_tags_table_is_no_section(self):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("\n## Tags\n\n| @v1 | version 1 |\n")
        self.b.load()
        self.assertNotIn("Tags", self.b.work_sections)   # not offered by « Dans quelle section ? »
        self.assertIn("Correction", self.b.work_sections)


class AppTest(unittest.TestCase):
    def test_ui(self):
        from kanban_terminal.app import KanbanApp
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, SAMPLE.encode()); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None)
            app.gh.available = False
            async with app.run_test(size=(140, 16)) as pilot:
                await pilot.pause()
                self.assertEqual(len(app.shown["inbox"]), 2)
                await pilot.press("left")                      # → À trier
                self.assertEqual(app.focused_col(), "inbox")
                await pilot.press("shift+right")               # out of the inbox: no menu, the first section
                await pilot.pause()
                self.assertIn("- [ ] 1. si la carte ne tient pas @ui", read(path).split("## Idées")[1].split("##")[0])
                self.assertEqual(app.focused_col(), "todo")
                app.ESC_WAIT = 0.5
                await pilot.press("escape", "right")           # ⌥→ as iTerm2 / Terminal.app send it: « En cours »
                await asyncio.sleep(0.6)
                self.assertIn("- [_] 1. si la carte ne tient pas @ui", read(path))
                self.assertEqual(app.focused_col(), "doing")
                app.ESC_WAIT = 0.1
                await pilot.press("alt+left", "alt+right")     # ⌥← ⌥→ : « À faire » and back
                await pilot.pause()
                self.assertIn("- [_] 1. si la carte ne tient pas @ui", read(path))
                await pilot.press("4")                         # → Fait
                await pilot.pause()
                self.assertIn("- [X] 1. si la carte ne tient pas @ui", read(path))
                await pilot.press("t")                         # the tag menu (by groups)
                await pilot.pause()
                await pilot.press("u", "i", "enter")           # narrowed to @ui, taken
                await pilot.pause()
                self.assertEqual(app.tag, "ui")
                self.assertEqual(sum(len(v) for v in app.shown.values()), 1)
                await pilot.press("escape")
                self.assertEqual(app.focused_col(), "done")
                await pilot.press("a")                         # in « Fait », the section of its card
                await pilot.pause()
                await pilot.press(*"fini hier", "enter")
                await pilot.pause()
                self.assertIn("- [X] fini hier", read(path).split("## Idées")[1].split("##")[0])   # the moved card's
                await pilot.press("left")                      # « En cours »
                await pilot.press("a")
                await pilot.pause()
                await pilot.press(*"en route", "enter")
                await pilot.pause()
                self.assertIn("- [_] en route", read(path).split("## Idées")[1].split("##")[0])
                self.assertEqual(app.current().text, "en route")
                await pilot.press("left", "left")              # « À trier »
                await pilot.press("a")
                await pilot.pause()
                await pilot.press(*"idee test", "enter")
                await pilot.pause()
                self.assertIn("- idee test", read(path))
                self.assertEqual(app.current().text, "idee test")
                await pilot.press("alt+up")                    # ⌥↑: above « pourquoi des points »
                await pilot.pause()
                self.assertIn("- idee test\n- pourquoi des points", read(path))
                self.assertEqual(app.current().text, "idee test")   # still selected
                await pilot.press("shift+down")                # ⇧↓ too
                await pilot.pause()
                self.assertIn("- pourquoi des points\n- idee test", read(path))
                app.tag = "ui"                                 # a filter, to see Échap leave it alone
                app.ESC_WAIT = 0.5                             # (the pilot is slower than a terminal's single read)
                await pilot.press("escape", "up")              # ⌥↑ as iTerm2 « Esc+ » sends it
                await asyncio.sleep(0.6)
                self.assertIn("- idee test\n- pourquoi des points", read(path))
                self.assertEqual(app.tag, "ui")
                await pilot.press("escape")                    # Échap alone: still clears
                await asyncio.sleep(0.6)
                self.assertIsNone(app.tag)
                app.save_screenshot(os.path.join(tempfile.gettempdir(), "kanban_terminal_test.svg"))
        try:
            asyncio.run(run())
        finally:
            os.remove(path)


class ClickTest(unittest.TestCase):
    def test_click_selects_enter_opens_keys_work_inside(self):
        from textual.widgets import Static
        from kanban_terminal.app import Ask, Detail, KanbanApp
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, SAMPLE.encode()); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None)
            app.gh.available = False
            async with app.run_test(size=(140, 16)) as pilot:
                await pilot.pause()
                lst = app.query_one("#list-inbox")
                await pilot.click("#list-inbox", offset=(3, 1))     # 2nd card, other column
                await pilot.pause()
                self.assertEqual(app.focused_col(), "inbox")
                self.assertEqual(lst.highlighted, 1)
                await asyncio.sleep(0.4)
                await pilot.click("#list-inbox", offset=(3, 1))     # again: still only selected
                await asyncio.sleep(0.4)
                await pilot.pause()
                self.assertNotIsInstance(app.screen, Detail)
                await pilot.press("enter")                          # Entrée: the detail
                await pilot.pause()
                self.assertIsInstance(app.screen, Detail)
                body = lambda: str(app.screen.query_one("#detail-body", Static).render())
                self.assertIn("pourquoi des points", body())
                await pilot.click(offset=(3, 3))                    # on the 1st card, outside the box: its detail
                await pilot.pause()
                self.assertIsInstance(app.screen, Detail)
                self.assertIn("si la carte", body())
                self.assertEqual(lst.highlighted, 0)
                await pilot.press("e")                              # e works inside the detail
                await pilot.pause()
                self.assertIsInstance(app.screen, Ask)
                await pilot.press("end", *" (bis)", "enter")
                await pilot.pause()
                self.assertIsInstance(app.screen, Detail)           # back to the detail, up to date
                self.assertIn("(bis)", body())
                self.assertIn("(bis)", read(path))
        try:
            asyncio.run(run())
        finally:
            os.remove(path)


class ZoomTest(unittest.TestCase):
    def test_double_click_full_screen(self):
        from kanban_terminal.app import Detail, KanbanApp
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, SAMPLE.encode()); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None)
            app.gh.available = False
            async with app.run_test(size=(140, 16)) as pilot:
                await pilot.pause()
                await pilot.click("#list-inbox", offset=(3, 0))
                await asyncio.sleep(0.2)
                await pilot.double_click("#list-inbox", offset=(3, 0))   # on the selected card: no detail
                await asyncio.sleep(0.4)
                await pilot.pause()
                self.assertNotIsInstance(app.screen, Detail)
                self.assertEqual(app.zoomed, "inbox")
                self.assertFalse(app.query_one("#col-todo").display)
                self.assertGreater(app.query_one("#col-inbox").size.width, 100)
                await pilot.press("right")                               # the next column, full screen
                self.assertEqual(app.zoomed, "todo")
                await pilot.press("escape")                              # the four columns
                await asyncio.sleep(0.1)
                self.assertIsNone(app.zoomed)
                self.assertTrue(app.query_one("#col-todo").display)
                await pilot.press("z")
                self.assertEqual(app.zoomed, "todo")
        try:
            asyncio.run(run())
        finally:
            os.remove(path)


class DetailNavTest(unittest.TestCase):
    def test_arrows_in_the_detail(self):
        from textual.widgets import Static
        from kanban_terminal.app import Detail, KanbanApp
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, SAMPLE.encode()); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None)
            app.gh.available = False
            async with app.run_test(size=(140, 20)) as pilot:
                await pilot.press("left", "enter")                 # À trier, 1st card: detail
                await pilot.pause()
                self.assertIsInstance(app.screen, Detail)
                body = lambda: str(app.screen.query_one("#detail-body", Static).render())
                self.assertIn("si la carte", body())
                await pilot.press("down")                          # the next card, detail still open
                await pilot.pause()
                self.assertIsInstance(app.screen, Detail)
                self.assertIn("pourquoi des points", body())
                await pilot.press("right")                         # À faire
                await pilot.pause()
                self.assertIn("page de connexion", body())
                await pilot.press("escape")
                self.assertEqual(app.focused_col(), "todo")        # the board followed
                await pilot.press("enter")
                await pilot.pause()
                self.assertIsInstance(app.screen, Detail)
                await pilot.click(offset=(1, 1))                   # outside the box: closed
                await pilot.pause()
                self.assertNotIsInstance(app.screen, Detail)
        try:
            asyncio.run(run())
        finally:
            os.remove(path)


class EditFieldTest(unittest.TestCase):
    def test_up_down_and_the_whole_text(self):
        from textual.widgets import Static
        from kanban_terminal.app import Ask, KanbanApp, LineInput
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, SAMPLE.encode()); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None)
            app.gh.available = False
            async with app.run_test(size=(80, 20)) as pilot:
                await pilot.press("e")                             # « faire une page de connexion »
                await pilot.pause()
                self.assertIsInstance(app.screen, Ask)
                inp = app.screen.query_one(LineInput)
                await pilot.press("up")
                self.assertEqual(inp.cursor_position, 0)
                await pilot.press("down")
                self.assertEqual(inp.cursor_position, len(inp.value))
                full = app.screen.query_one("#ask-full", Static)
                self.assertFalse(full.display)                     # short: no copy
                await pilot.press(*(" et encore un long texte qui ne tient plus" * 2))
                await pilot.pause()
                self.assertTrue(full.display)                      # long: the whole text below
                self.assertIn("connexion", str(full.render()))
        try:
            asyncio.run(run())
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
