"""Launcher for Pokémon FireRed for Excel (runs under PSF-signed pythonw.exe with zero console)."""
import ctypes, os, sys, traceback
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
TITULO = 'Pokémon FireRed for Excel'

def caixa(texto, icone=0x30):
    ctypes.windll.user32.MessageBoxW(None, texto, TITULO, icone)

def main():
    site = AQUI.parent / 'runtime' / 'Lib' / 'site-packages'
    dll = site / 'pywin32_system32'
    if dll.is_dir():
        try:
            os.add_dll_directory(str(dll))
        except Exception:
            pass
        os.environ['PATH'] = str(dll) + os.pathsep + os.environ.get('PATH', '')
    for p in (AQUI, site, site / 'win32', site / 'win32' / 'lib'):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))

    if not (AQUI.parent / 'game' / 'index.html').exists():
        return caixa('Game files are missing.\n\nExtract the whole zip first (right-click -> Extract All), then double-click Play Pokemon FireRed.')

    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, 'Excel.Application'))
    except Exception:
        return caixa('Pokémon FireRed for Excel requires Microsoft Excel for Windows (desktop, Microsoft 365 or Office 2016+).\n\nIt does not run on Excel for the web, Mac, or mobile.')

    navs = (
        r'C:\Program Files\Google\Chrome\Application\chrome.exe',
        r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    )
    if not any(os.path.exists(n) for n in navs):
        return caixa('Microsoft Edge or Google Chrome is required to render the 240x160 GBA cells inside Excel.')

    try:
        import bridge
        bridge.cli(sys.argv[1:])
    except SystemExit as e:
        if e.code not in (None, 0):
            caixa(str(e.code))
    except Exception:
        err = traceback.format_exc()
        try:
            (RAIZ / 'firered-log.txt').write_text(err, encoding='utf8')
        except Exception:
            pass
        caixa('Something went wrong starting Pokémon FireRed for Excel.\nSee firered-log.txt for details.\n\n' + err[-550:], 0x10)

if __name__ == '__main__':
    main()
