import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from host.cli import main
from host.frame import REFERENCE
from host.service import execute


class ApplicationTests(unittest.TestCase):
    def test_file_entry_point(self):
        # A 2x1 binary PPM containing zero bytes and 0xff.
        image = b"P6\n2 1\n255\n\xff\x00\x80\x00\xff\xfe"
        with tempfile.TemporaryDirectory() as folder:
            source, cipher, target = (Path(folder) / n for n in ("sample.ppm", "file.ccr", "out.ppm"))
            source.write_bytes(image)
            for action, a, b in [("encrypt", source, cipher), ("decrypt", cipher, target)]:
                with patch("sys.argv", ["cli", action, "SPN", str(a), str(b)]), patch(
                    "host.cli.getpass", side_effect=["a6", bytes(range(32)).hex()]
                ):
                    main()
            self.assertEqual(target.read_bytes(), image)

    def test_wrong_algorithm(self):
        frame = execute(b"abc", "SPN", b"A", bytes(32), REFERENCE).data
        with self.assertRaises(ValueError):
            execute(frame, "LFSR", b"A", bytes(32), REFERENCE, True)

    def test_missing_backend(self):
        with self.assertRaises(ValueError):
            execute(b"", "AES-128/GCM", bytes(16), b"", "FPGA_HARDWARE")


class DashboardTests(unittest.TestCase):
    def test_text_encryption(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file("frontend/dashboard.py").run()
        for cipher in ("LFSR", "SPN", "AES-128/GCM"):
            app.selectbox[0].select(cipher).run()
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.success)
