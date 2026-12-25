import asyncio
import os
import subprocess
import tempfile
import unittest

from kanban_terminal import __version__
from kanban_terminal import version as ver
from kanban_terminal.app import KanbanApp, main, new_file
from kanban_terminal.model import Board


class NewFileTest(unittest.TestCase):
    def test_a_folder_without_an_idea_file_gets_one(self):
        with tempfile.TemporaryDirectory() as d:
            path = new_file(d)
            self.assertEqual(path, os.path.join(d, "idee.md"))
            b = Board(path)
            self.assertEqual(b.inbox_section, "Pending")
            self.assertIn("Idées", b.work_sections)
            with self.assertRaises(FileExistsError):   # never over an existing one
                new_file(d)


class VersionTest(unittest.TestCase):
    def folder(self, files: dict[str, str]) -> str:
        d = tempfile.mkdtemp()
        for name, text in files.items():
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        return os.path.join(d, "idee.md")

    def test_where_the_project_version_comes_from(self):
        idea = "## Règles\n- version: 2.1-beta\n\n## Idées\n"
        self.assertEqual(ver.project_version(self.folder({"idee.md": idea, "pyproject.toml": 'version = "9"'})), "2.1-beta")
        py = '[project]\nname = "x"\nversion = "0.4.0"\n[tool.other]\nversion = "7"\n'
        self.assertEqual(ver.project_version(self.folder({"idee.md": "## Idées\n", "pyproject.toml": py})), "0.4.0")
        self.assertEqual(ver.project_version(self.folder({"idee.md": "", "package.json": '{"version": "1.3.0"}'})), "1.3.0")
        p = self.folder({"idee.md": ""})
        self.assertIsNone(ver.project_version(p))
        d = os.path.dirname(p)
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", d], check=True)
        subprocess.run(git + ["-C", d, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        subprocess.run(git + ["-C", d, "tag", "v3.0"], check=True)
        self.assertEqual(ver.project_version(p), "v3.0")

    def test_label(self):
        self.assertEqual(ver.label("1.2"), "v1.2")
        self.assertEqual(ver.label("v1.2"), "v1.2")

    def test_on_screen(self):
        p = self.folder({"idee.md": "## Règles\n- version: 1.2\n\n## Pending\n- une idée\n"})

        async def run():
            app = KanbanApp(p, repo=None)
            app.gh.available = False
            async with app.run_test(size=(100, 16)) as pilot:
                await pilot.pause()
                self.assertTrue(str(app.query_one("#bar").render()).rstrip().endswith("v1.2"))     # top right
                self.assertEqual(str(app.query_one("#app-version").render()).strip(), f"KT v{__version__}")
                av = app.query_one("#app-version").region
                self.assertEqual((av.right, av.y), (100, 15))                                     # bottom right
                await pilot.press("@")                                                           # a card, starting with @
                await pilot.pause()
                inp = app.screen.query_one("Input")
                self.assertEqual((inp.value, inp.cursor_position), ("@", 1))
                await pilot.press(*"ui ma carte", "enter")
                await pilot.pause()
                self.assertIn("- @ui ma carte", open(p, encoding="utf-8").read())
        asyncio.run(run())



class DetailLineTest(unittest.TestCase):
    def test_no_card_chosen_no_line(self):
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, "## Idées\n- [ ] une carte\n\n## Pending\n".encode()); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None)
            app.gh.available = False
            async with app.run_test(size=(100, 16)) as pilot:
                await pilot.pause()
                board = app.query_one("#board").region.height
                self.assertTrue(app.query_one("#detail").display)       # « À faire »: its card's line
                await pilot.press("right")                             # « En cours », empty
                await pilot.pause()
                self.assertFalse(app.query_one("#detail").display)      # no « — » line
                self.assertEqual(app.query_one("#board").region.height, board + 1)   # the board gets it
                await pilot.press("left")
                await pilot.pause()
                self.assertTrue(app.query_one("#detail").display)
        asyncio.run(run())
        os.remove(path)


if __name__ == "__main__":
    unittest.main()
