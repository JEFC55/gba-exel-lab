"""Generate an original, silent GBA program without third-party assets or BIOS."""
import argparse
import struct
from pathlib import Path


def generate_rom() -> bytes:
    # ARM7TDMI code: mode 3, DMA a bitmap from ROM into VRAM,
    # then repaint a horizontal stripe according to KEYINPUT bit A.
    instructions = []
    literals = []

    def emit(word):
        instructions.append(word)

    def ldr(register, value):
        literals.append((len(instructions), register, value))
        emit(0)

    ldr(0, 0x04000000)  # DISPCNT
    ldr(1, 0x0403)      # Mode 3 + BG2
    emit(0xE1C010B0)    # strh r1,[r0]
    ldr(0, 0x040000D4)  # DMA3 source, destination, count/control
    ldr(1, 0x08000400)  # Bitmap in this ROM
    emit(0xE5801000)    # str r1,[r0]
    ldr(1, 0x06000000)
    emit(0xE5801004)
    ldr(1, 0x80009600)  # enable, 38400 halfwords
    emit(0xE5801008)
    ldr(4, 0x04000130)  # KEYINPUT (active low)
    ldr(5, 0x06000000 + 72 * 240 * 2)
    ldr(6, 16 * 240)
    ldr(2, 0x03FF)      # yellow
    ldr(3, 0x7FE0)      # cyan
    main = len(instructions)
    emit(0xE1D410B0)    # ldrh r1,[r4]
    emit(0xE3110001)    # tst r1,#1
    emit(0x11A01002)    # movne r1,r2
    emit(0x01A01003)    # moveq r1,r3
    emit(0xE1A00005)    # mov r0,r5
    emit(0xE1A07006)    # mov r7,r6
    loop = len(instructions)
    emit(0xE0C010B2)    # strh r1,[r0],#2
    emit(0xE2577001)    # subs r7,r7,#1
    emit(0x1A000000 | ((loop - len(instructions) - 2) & 0xFFFFFF))
    emit(0xEA000000 | ((main - len(instructions) - 2) & 0xFFFFFF))

    for index, register, value in literals:
        offset = (len(instructions) - index - 2) * 4
        instructions[index] = 0xE59F0000 | (register << 12) | offset
        emit(value)

    # Zero-filled logo region is intentional; use an emulator, not hardware.
    rom = bytearray(0x400)
    struct.pack_into("<I", rom, 0, 0xEA00002E)  # b 0xC0
    rom[0xA0:0xAC] = b"EXCEL LAB   "
    rom[0xAC:0xB0] = b"XLAB"
    rom[0xB0:0xB2] = b"00"
    rom[0xB2] = 0x96
    rom[0xBD] = (-sum(rom[0xA0:0xBD]) - 0x19) & 0xFF
    code = struct.pack(f"<{len(instructions)}I", *instructions)
    rom[0xC0:0xC0 + len(code)] = code
    for y in range(160):
        for x in range(240):
            color = ((0x001F, 0x03E0), (0x7C00, 0x7FFF))[y >= 80][x >= 120]
            rom.extend(struct.pack("<H", color))
    return bytes(rom)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as handle:
        handle.write(generate_rom())


if __name__ == "__main__":
    main()
