import asyncio
import os
import tempfile
import unittest

from kanban_terminal import splash as sp
from kanban_terminal.app import KanbanApp


class SplashTest(unittest.TestCase):
    def test_frames(self):
        f = [sp.plain(x, 100, 14) for x in sp.frames(100, 14, ["red", "blue"], seed=1)]
        self.assertNotIn("by coda", f[0])                               # « by coda » isn't there at first
        born = next(i for i, x in enumerate(f) if "by coda" in x)
        self.assertGreater(born, sp.DECODE)                             # it comes out of the title
        self.assertIn("t e r m i n a l", f[born])
        self.assertTrue(all(ord(c) < 128 for x in f for c in x))        # pure ASCII
        self.assertNotIn("by coda", f[-1])                              # gone back, then exploded
        ink = lambda x: sum(c not in " \n" for c in x)
        self.assertLess(ink(f[-1]), ink(f[born]))                       # flying off
        self.assertEqual(sp.plain(sp.frames(20, 8)[0], 30, 8).strip(), "kanban-terminal  by coda")   # too small: one line

    def test_colours_and_runs(self):
        frames = sp.frames(100, 14, ["red", "blue"], seed=2)
        styles = {str(s.style) for f in frames for _, _, t in f for s in t.spans}
        self.assertIn("bold red", styles)                               # the title: one solid colour
        self.assertTrue({"red", "blue"} <= styles)                      # flashing in the board's colours
        for f in frames:                                                # runs: no overlap, nothing else drawn
            cells = [(x + i, y) for x, y, t in f for i in range(t.cell_len)]
            self.assertEqual(len(cells), len(set(cells)))

    def test_fonts_fit(self):
        for w, h in ((100, 14), (60, 12), (40, 8)):
            font, x0, y0, tw = sp.layout(w, h)
            self.assertLessEqual(x0 + tw, w)
        self.assertIsNone(sp.layout(20, 8))

    def test_over_the_board_usable_at_once(self):
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, b"## Pending\n- une idee\n"); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None, splash=True)
            app.gh.available = False
            async with app.run_test(size=(100, 20)) as pilot:
                await pilot.pause()
                await pilot.pause()
                self.assertTrue(app.query(".spark"))                     # the welcome is playing,
                self.assertTrue(app.query_one("#board").display)         # over the board, shown
                self.assertEqual(len(app.screen_stack), 1)
                await pilot.press("a")                                   # the key ends it and does its job
                await pilot.pause()
                self.assertFalse(app.query(".spark"))
                self.assertEqual(len(app.screen_stack), 2)               # « Nouvelle carte »
        asyncio.run(run())
        os.remove(path)


if __name__ == "__main__":
    unittest.main()
