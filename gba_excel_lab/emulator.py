"""Minimal libretro frontend for the official mGBA core. No audio or saves."""
import ctypes as C
from pathlib import Path

WIDTH, HEIGHT = 240, 160
BUTTONS = {"none": -1, "b": 0, "select": 2, "start": 3, "up": 4, "down": 5,
           "left": 6, "right": 7, "a": 8, "l": 10, "r": 11}

Environment = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
Video = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
Audio = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
AudioBatch = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
Poll = C.CFUNCTYPE(None)
Input = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


class GameInfo(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p),
                ("size", C.c_size_t), ("meta", C.c_char_p)]


def capture(core_path: Path, rom_path: Path, frames: int, button: str) -> bytes:
    """Run bounded frames and return tightly packed RGB565 pixels."""
    if not 1 <= frames <= 3600:
        raise ValueError("frames must be between 1 and 3600")
    if button not in BUTTONS:
        raise ValueError("Unknown button")
    if rom_path.suffix.lower() != ".gba" or not 192 <= rom_path.stat().st_size <= 32 * 1024 * 1024:
        raise ValueError("Expected a .gba ROM between 192 bytes and 32 MiB")
    rom = C.create_string_buffer(rom_path.read_bytes())
    core = C.CDLL(str(core_path.resolve(strict=True)))
    core.retro_api_version.restype = C.c_uint
    if core.retro_api_version() != 1:
        raise ValueError("Unsupported libretro API version")

    frame = None
    problem = None
    pixel_format = None

    @Environment
    def environment(command, data):
        nonlocal pixel_format
        if command == 10 and data:  # SET_PIXEL_FORMAT
            pixel_format = C.cast(data, C.POINTER(C.c_int))[0]
            return pixel_format == 2  # RGB565
        return False

    @Video
    def video(data, width, height, pitch):
        nonlocal frame, problem
        if not data:  # duplicate previous frame
            return
        if pixel_format != 2 or (width, height) != (WIDTH, HEIGHT) or pitch < WIDTH * 2:
            problem = "Expected 240x160 RGB565 frame"
            return
        frame = b"".join(C.string_at(data + y * pitch, WIDTH * 2) for y in range(HEIGHT))

    @Audio
    def audio(left, right):
        pass

    @AudioBatch
    def audio_batch(data, count):
        return count

    @Poll
    def poll():
        pass

    @Input
    def input_state(port, device, index, key):
        return int(port == 0 and device == 1 and index == 0 and key == BUTTONS[button])

    for symbol, callback in (
        ("retro_set_environment", environment), ("retro_set_video_refresh", video),
        ("retro_set_audio_sample", audio), ("retro_set_audio_sample_batch", audio_batch),
        ("retro_set_input_poll", poll), ("retro_set_input_state", input_state),
    ):
        setter = getattr(core, symbol)
        setter.argtypes = [type(callback)]
        setter.restype = None
        setter(callback)

    core.retro_load_game.argtypes = [C.POINTER(GameInfo)]
    core.retro_load_game.restype = C.c_bool
    for symbol in ("retro_init", "retro_run", "retro_unload_game", "retro_deinit"):
        method = getattr(core, symbol)
        method.argtypes = []
        method.restype = None

    info = GameInfo(str(rom_path).encode(), C.cast(rom, C.c_void_p), len(rom) - 1, None)
    core.retro_init()
    loaded = False
    try:
        if pixel_format != 2:
            raise ValueError("mGBA core must support RGB565")
        loaded = core.retro_load_game(C.byref(info))
        if not loaded:
            raise ValueError("mGBA rejected the ROM")
        for _ in range(frames):
            core.retro_run()
            if problem:
                raise ValueError(problem)
        if frame is None:
            raise ValueError("mGBA produced no video frame")
        return frame
    finally:
        if loaded:
            core.retro_unload_game()
        # The libretro core owns global state; call capture once per process.
        core.retro_deinit()
