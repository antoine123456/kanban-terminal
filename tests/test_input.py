import unittest

from kanban_terminal.app import tolerant_input


class TolerantInputTest(unittest.TestCase):
    def test_bad_byte_does_not_raise(self):
        # the pasted traceback: 0x81 at position 4, an old-style mouse report
        tolerant_input()
        from textual.drivers import linux_driver
        decode = linux_driver.getincrementaldecoder("utf-8")().decode
        out = decode(b"\x1b[M \x81!", final=False)
        self.assertTrue(out.startswith("\x1b[M "))
        self.assertEqual(decode("é".encode()[:1]) + decode("é".encode()[1:]), "é")  # still incremental


if __name__ == "__main__":
    unittest.main()
