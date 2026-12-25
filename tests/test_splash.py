import asyncio
import os
import tempfile
import unittest

from kanban_terminal import splash as sp
from kanban_terminal.app import KanbanApp


class SplashTest(unittest.TestCase):
    def test_frames(self):
        f = sp.frames(100, 14, seed=1)
        self.assertNotIn("by coda", f[0].plain)                        # « by coda » isn't there at first
        later = [x.plain for x in f]
        born = next(i for i, x in enumerate(later) if "by coda" in x)
        self.assertGreater(born, sp.DECODE)                             # it comes out of the title
        self.assertIn("t e r m i n a l", later[born])
        self.assertTrue(all(ord(c) < 128 for x in later for c in x))    # pure ASCII
        self.assertTrue(all(len(x.split("\n")) == 14 for x in later))   # the whole board's place
        self.assertNotIn("by coda", later[-1])                          # gone back, then exploded
        self.assertLess(sum(c != " " and c != "\n" for c in later[-1]),
                        sum(c != " " and c != "\n" for c in later[born]))   # flying off
        self.assertEqual(sp.frames(20, 8)[0].plain, "kanban-terminal  by coda")   # too small: one line

    def test_fonts_fit(self):
        for w, h in ((100, 14), (60, 12), (40, 8)):
            font, x0, y0, tw = sp.layout(w, h)
            self.assertLessEqual(x0 + tw, w)
        self.assertIsNone(sp.layout(20, 8))

    def test_in_the_interface_and_a_key_skips_it(self):
        fd, path = tempfile.mkstemp(suffix=".md")
        os.write(fd, b"## Pending\n- une idee\n"); os.close(fd)

        async def run():
            app = KanbanApp(path, repo=None, splash=True)
            app.gh.available = False
            async with app.run_test(size=(100, 20)) as pilot:
                await pilot.pause()
                await pilot.pause()
                self.assertEqual(len(app.screen_stack), 1)            # not a screen on top
                self.assertTrue(app.screen.has_class("splash-view"))
                self.assertTrue(app.query_one("#bar").display)        # the bar stays
                self.assertFalse(app.query_one("#board").display)
                await pilot.press("a")
                await pilot.pause()
                self.assertFalse(app.screen.has_class("splash-view"))
                self.assertEqual(len(app.screen_stack), 1)            # « a » didn't open « Nouvelle carte »
                self.assertTrue(app.query_one("#board").display)
        asyncio.run(run())
        os.remove(path)


if __name__ == "__main__":
    unittest.main()
