"""Auto-launch entrypoint when invoked via PSF-signed `Play Pokemon FireRed.exe` (renamed pythonw.exe)."""
import os, sys
from pathlib import Path

if Path(sys.executable).stem.lower().startswith('play'):
    import boot
    shots = os.environ.get('FIRERED_TEST_SHOTS', '')
    if shots:
        sys.argv = [sys.argv[0], '--test', '--shots', shots]
    boot.main()
    os._exit(0)
