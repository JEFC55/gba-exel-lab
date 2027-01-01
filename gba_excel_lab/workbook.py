"""Export a frame as real Excel cells, not an embedded image."""
from pathlib import Path
import struct

from openpyxl import Workbook
from openpyxl.styles import PatternFill
from openpyxl.utils import get_column_letter

from .emulator import HEIGHT, WIDTH


def export_cells(frame: bytes, output: Path):
    if len(frame) != WIDTH * HEIGHT * 2:
        raise ValueError("Invalid RGB565 frame size")
    book = Workbook()
    sheet = book.active
    sheet.title = "GBA"
    sheet.sheet_view.showGridLines = False
    fills = {}
    for index, (pixel,) in enumerate(struct.iter_unpack("<H", frame)):
        if pixel not in fills:
            red = (pixel >> 11) * 255 // 31
            green = ((pixel >> 5) & 63) * 255 // 63
            blue = (pixel & 31) * 255 // 31
            fills[pixel] = PatternFill("solid", fgColor=f"FF{red:02X}{green:02X}{blue:02X}")
        y, x = divmod(index, WIDTH)
        sheet.cell(y + 1, x + 1).fill = fills[pixel]
    for x in range(1, WIDTH + 1):
        sheet.column_dimensions[get_column_letter(x)].width = 1
    for y in range(1, HEIGHT + 1):
        sheet.row_dimensions[y].height = 6
    output.parent.mkdir(parents=True, exist_ok=True)
    book.save(output)
    book.close()
