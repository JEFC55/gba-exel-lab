import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook


class EmulationTest(unittest.TestCase):
    def test_real_homebrew_frames_and_cells(self):
        core = os.environ.get("MGBA_CORE")
        if not core:
            self.skipTest("Set MGBA_CORE to the official mGBA libretro library")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            rom = base / "test.gba"
            subprocess.run([sys.executable, "-m", "gba_excel_lab.homebrew", str(rom)], check=True)
            colors = []
            for button in ("none", "a"):
                output = base / f"{button}.xlsx"
                subprocess.run([sys.executable, "-m", "gba_excel_lab", "--core", core,
                                "--rom", str(rom), "--frames", "8", "--button", button,
                                "--output", str(output)], check=True)
                book = load_workbook(output)
                sheet = book.active
                self.assertEqual((sheet.max_column, sheet.max_row), (240, 160))
                self.assertTrue(all(cell.fill.patternType == "solid" for row in sheet.iter_rows() for cell in row))
                # mGBA expands 5-bit green to 6 bits by shifting (62, not 63).
                for row, col, expected in ((1, 1, "FF0000"), (1, 240, "00FA00"),
                                           (160, 1, "0000FF"), (160, 240, "FFFAFF")):
                    fill = sheet.cell(row, col).fill
                    self.assertEqual(fill.patternType, "solid")
                    self.assertEqual(fill.fgColor.rgb[-6:], expected)
                colors.append(sheet.cell(80, 120).fill.fgColor.rgb[-6:])
                book.close()
            self.assertEqual(colors, ["FFFA00", "00FAFF"])

    def test_rejects_bad_frame_count(self):
        result = subprocess.run([sys.executable, "-m", "gba_excel_lab", "--core", "unused",
                                 "--rom", "unused", "--frames", "0", "--output", "unused.xlsx"],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("frames", result.stderr)

    def test_rejects_non_gba_and_prevents_overwrite(self):
        core = os.environ.get("MGBA_CORE")
        if not core:
            self.skipTest("Set MGBA_CORE")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            output = base / "existing.xlsx"
            output.write_bytes(b"keep")
            command = [sys.executable, "-m", "gba_excel_lab", "--core", core,
                       "--rom", str(base / "bad.gba"), "--output", str(output)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output.read_bytes(), b"keep")
            self.assertIn("already exists", result.stderr)
            output.unlink()
            (base / "bad.gba").write_bytes(b"\x00" * 256)
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("rejected the ROM", result.stderr)
            self.assertFalse(output.exists())
