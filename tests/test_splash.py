import asyncio
import os
import tempfile
import unittest

from kanban_terminal.app import KanbanApp, Splash, splash_frames


class SplashTest(unittest.TestCase):
    def test_frames(self):
        f = splash_frames(80, 24)
        self.assertNotIn("by coda", f[0].plain)                 # drawn bit by bit
        self.assertIn("by coda", f[-1].plain)
        self.assertIn("t e r m i n a l", f[-1].plain)
        self.assertEqual(len({len(x.plain.split("\n")[0]) for x in f}), 1)   # the title keeps its width
        self.assertEqual(splash_frames(20, 24)[0].plain, "kanban-terminal  by coda")   # too narrow: one line

    def test_a_key_skips_it_and_does_nothing_else(self):
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, b"## Pending\n- une idee\n"); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None, splash=True)
            app.gh.available = False
            async with app.run_test(size=(100, 20)) as pilot:
                await pilot.pause()
                self.assertIsInstance(app.screen, Splash)
                await pilot.press("a")
                await pilot.pause()
                self.assertNotIsInstance(app.screen, Splash)
                self.assertEqual(len(app.screen_stack), 1)       # « a » didn't open « Nouvelle carte »
        asyncio.run(run())
        os.remove(path)


if __name__ == "__main__":
    unittest.main()
