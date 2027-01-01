import argparse
from pathlib import Path

from .emulator import BUTTONS, capture
from .workbook import export_cells


def main():
    parser = argparse.ArgumentParser(description="Export a GBA frame into Excel cells")
    parser.add_argument("--core", type=Path, required=True, help="Official mGBA libretro library")
    parser.add_argument("--rom", type=Path, required=True, help="Local authorized .gba ROM")
    parser.add_argument("--frames", type=int, default=8)
    parser.add_argument("--button", choices=BUTTONS, default="none")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.frames <= 3600:
        parser.error("--frames must be between 1 and 3600")
    if args.output.suffix.lower() != ".xlsx":
        parser.error("--output must be an .xlsx file")
    if args.output.exists():
        parser.error("--output already exists")
    try:
        frame = capture(args.core, args.rom, args.frames, args.button)
        export_cells(frame, args.output)
    except (ValueError, OSError, AttributeError) as exc:
        parser.error(str(exc))
    print(f"Exported 240 x 160 cells: {args.output}")


if __name__ == "__main__":
    main()
