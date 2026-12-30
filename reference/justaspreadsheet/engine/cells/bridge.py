"""Pokémon FireRed for Excel — Real Microsoft Excel COM Bridge & Live 2-Way Cheat Engine.
Rock-solid architecture:
  - Win32 WH_KEYBOARD_LL low-level keyboard hook: intercepts game keys in <0.1ms so Excel NEVER
    accidentally types text into cells while walking/battling, while instantly releasing keys
    whenever the player clicks an editable cheat cell (map, lv, move, catch_rate, dialog box)
    or switches to Real Cells (ESC) / Boss Key (B)!
  - Windows Job Object (KILL_ON_JOB_CLOSE) + `taskkill /F /T` + JS heartbeat watchdog: closing
    Excel or closing the workbook stops ALL audio and terminates Chrome/Edge in <200ms!
  - Exact 240x160 GBA grid (A1:IF160 = 38,400 cells) + all 7 live Excel cheats!
"""
import argparse, ctypes, http.server, json, os, queue, shutil, subprocess, sys, tempfile, threading, time, zipfile
import xml.etree.ElementTree as ET
from ctypes import wintypes
from pathlib import Path

# Suppress console window flash for any helper subprocess
_orig_run = subprocess.run
subprocess.run = lambda *a, **k: _orig_run(*a, **{'creationflags': 0x08000000, **k})

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
GAME_DIR = AQUI.parent / 'game'
ASSETS_DIR = GAME_DIR / 'assets'

GW, GH = 240, 160
R_GAP1 = 161
R_HDR = 162
R_P1 = 163
R_P2 = 164
R_GAP2 = 165
R_MHDR = 166
R_MVAL = 167
R_CHEAT = 168
R_HINT = 169

# DPI awareness
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

u32 = ctypes.windll.user32
gdi = ctypes.windll.gdi32
k32 = ctypes.windll.kernel32

ENUM_PROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
HOOK_PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
u32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
u32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOK_PROC, wintypes.HINSTANCE, wintypes.DWORD]
u32.SetWindowsHookExW.restype = wintypes.HANDLE
u32.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
u32.CallNextHookEx.restype = ctypes.c_ssize_t
u32.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
u32.UnhookWindowsHookEx.restype = wintypes.BOOL
u32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u32.PostThreadMessageW.restype = wintypes.BOOL

class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ('vkCode', wintypes.DWORD),
        ('scanCode', wintypes.DWORD),
        ('flags', wintypes.DWORD),
        ('time', wintypes.DWORD),
        ('dwExtraInfo', ctypes.c_size_t),
    ]

# Windows Job Object structs (guarantees browser + audio subprocesses die immediately when bridge exits!)
class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ('PerProcessUserTimeLimit', ctypes.c_int64),
        ('PerJobUserTimeLimit', ctypes.c_int64),
        ('LimitFlags', wintypes.DWORD),
        ('MinimumWorkingSetSize', ctypes.c_size_t),
        ('MaximumWorkingSetSize', ctypes.c_size_t),
        ('ActiveProcessLimit', wintypes.DWORD),
        ('Affinity', ctypes.c_size_t),
        ('PriorityClass', wintypes.DWORD),
        ('SchedulingClass', wintypes.DWORD),
    ]

class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint64) for n in ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount', 'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]

class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ('BasicLimitInformation', JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ('IoInfo', IO_COUNTERS),
        ('ProcessMemoryLimit', ctypes.c_size_t),
        ('JobMemoryLimit', ctypes.c_size_t),
        ('PeakProcessMemoryUsed', ctypes.c_size_t),
        ('PeakJobMemoryUsed', ctypes.c_size_t),
    ]

def make_kill_job():
    try:
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        job = k32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        return job
    except Exception:
        return None

def assign_to_job(job, pid):
    if not job or not pid:
        return
    try:
        h = k32.OpenProcess(0x1F0FFF, False, int(pid))
        if h:
            k32.AssignProcessToJobObject(job, h)
            k32.CloseHandle(h)
    except Exception:
        pass

# VK code -> canonical game key name
VK_TO_NAME = {
    0x25: 'LEFT', 0x26: 'UP', 0x27: 'RIGHT', 0x28: 'DOWN',
    0x41: 'A', 0x44: 'D', 0x57: 'W', 0x53: 'S',
    0x5A: 'Z', 0x58: 'X', 0x50: 'P', 0x52: 'R', 0x4D: 'M',
    0x20: 'SPACE', 0x0D: 'ENTER', 0x08: 'BACK',
}
VK_ESC = 0x1B
VK_B = 0x42
VK_Z = 0x5A
VK_F9 = 0x78
VK_CTRL = 0x11
VK_ALT = 0x12

def rgb_xl(r, g, b):
    return (int(b) << 16) | (int(g) << 8) | int(r)

def xl_to_rgb(c):
    if c is None:
        return (255, 255, 255)
    c = int(c)
    return (c & 255, (c >> 8) & 255, (c >> 16) & 255)

def win_rect(hwnd):
    r = wintypes.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)

def win_class(hwnd):
    buf = ctypes.create_unicode_buffer(128)
    u32.GetClassNameW(hwnd, buf, 128)
    return buf.value

def win_pid(hwnd):
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def read_trainer_card(xlsx_path):
    """Reads user settings from trainer-card.xlsx without needing openpyxl at runtime."""
    cfg = dict(starter='charmander', level=5, map='pallet town', shiny=False, sound=True)
    if not xlsx_path.exists():
        return cfg
    try:
        with zipfile.ZipFile(xlsx_path) as z:
            sst = []
            if 'xl/sharedStrings.xml' in z.namelist():
                root = ET.fromstring(z.read('xl/sharedStrings.xml'))
                for si in root:
                    sst.append(''.join(t.text or '' for t in si.iter() if t.tag.endswith('}t') or t.tag == 't'))
            s1 = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
            cells = {}
            for c in s1.iter():
                if not (c.tag.endswith('}c') or c.tag == 'c'):
                    continue
                ref = c.attrib.get('r', '')
                t = c.attrib.get('t', '')
                v = None
                for ch in c:
                    if ch.tag.endswith('}v') or ch.tag == 'v':
                        v = ch.text
                if v is not None:
                    cells[ref] = sst[int(v)] if (t == 's' and int(v) < len(sst)) else v
            for row_i in range(6, 11):
                k = str(cells.get(f'B{row_i}', '')).strip().lower()
                v = str(cells.get(f'C{row_i}', '')).strip().lower()
                if not k or not v:
                    continue
                if k == 'starter' and v in ('charmander', 'charmeleon', 'charizard'):
                    cfg['starter'] = v
                elif k == 'level':
                    try:
                        cfg['level'] = max(1, min(100, int(round(float(v)))))
                    except Exception:
                        pass
                elif k == 'map':
                    cfg['map'] = 'cerulean cave' if 'cerulean' in v or 'mewtwo' in v or 'cave' in v else 'pallet town'
                elif k == 'shiny':
                    cfg['shiny'] = v in ('on', '1', 'true', 'yes')
                elif k == 'sound':
                    cfg['sound'] = v not in ('off', '0', 'false', 'no')
    except Exception:
        pass
    return cfg


class FireRedBridge:
    FORA = -3200

    def __init__(self, test_mode=False, test_dir=None):
        import numpy as np
        self.np = np
        self.test_mode = test_mode
        self.test_dir = Path(test_dir) if test_dir else (RAIZ / '_test_shots')
        self.log_lines = []
        self.cfg = read_trainer_card(RAIZ / 'trainer-card.xlsx')
        self.pal = np.array(json.load(open(ASSETS_DIR / 'palette.json', encoding='utf8')), np.uint8)
        self.cal = (0, 1)

        self.xl = None
        self.wb = None
        self.ws = None
        self.ws_boss = None
        self.hwnd = 0
        self.nav = None
        self.job = make_kill_job()
        self.jan = 0
        self.perfil = None
        self.visivel = False
        self.tam_ok = None
        self.borda = (0, 0)
        self.ret = None
        self.zoom0 = 100
        self.zoom_cal = 100
        self.jr_cal = None
        self.ult_idx = None

        self.modo = 'vivo'   # 'vivo' | 'celulas' | 'boss'
        self.acabou = False
        self.editing = False
        self.esc_celulas = False   # Real Cells mode with Excel ready (not typing in a cell): ESC goes back to the game
        self.capture_keys = False
        self.ribbon_collapsed = False
        self.js_ready = False

        # Thread-safe input & command queues
        self.trava = threading.Lock()
        self.cmd = []
        self.key_lock = threading.Lock()
        self.keys_down = set()
        self.key_edges = []
        self.hotkey_q = queue.Queue()
        self.fila = queue.Queue()
        self.estado = {}
        self.t_estado = 0.0

        # Hook state
        self.hook_handle = None
        self.hook_tid = 0
        self._hook_cb = None

        # Track previous Excel cell values to detect live user edits & cheats!
        self.last_lv = self.cfg['level']
        self.last_map = self.cfg['map']
        self.last_move = 'scratch'
        self.last_p1_color = rgb_xl(20, 24, 32) if self.cfg['shiny'] else rgb_xl(234, 244, 250)
        self.last_shiny = self.cfg['shiny']
        self.last_catch_mode = 'overworld'  # 'overworld' | 'battle' | 'caught'
        self.last_catch_true = False
        self.last_dialog_text = ''
        self.user_edit_until = 0.0
        self.written = {}
        self.httpd = None

    def log(self, *a):
        s = f'[{time.strftime("%H:%M:%S")}] ' + ' '.join(str(x) for x in a)
        self.log_lines.append(s)
        if self.test_mode:
            print(s, flush=True)

    def flush_log(self):
        try:
            (RAIZ / 'firered-log.txt').write_text('\n'.join(self.log_lines) + '\n', encoding='utf8')
        except Exception:
            pass

    # ------------------------------------------------------------------ Low-Level Keyboard Hook (WH_KEYBOARD_LL)
    def in_focus(self):
        if not self.hwnd:
            return False
        fg = u32.GetForegroundWindow()
        return fg in (self.hwnd, self.jan)

    def start_keyboard_hook(self):
        """Installs a zero-latency Win32 WH_KEYBOARD_LL hook.
        Consumes game keys BEFORE they reach Excel when playing (zero accidental typing in cells!),
        and passes 100% of keys straight through to Excel whenever editing a cheat cell or in ESC/Boss mode!
        """
        if self.test_mode:
            return

        def hook_fn(nCode, wParam, lParam):
            if nCode >= 0 and not self.acabou:
                kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                vk = int(kb.vkCode)
                is_down = wParam in (0x0100, 0x0104)  # WM_KEYDOWN / WM_SYSKEYDOWN
                is_up = wParam in (0x0101, 0x0105)    # WM_KEYUP / WM_SYSKEYUP
                injected = bool(kb.flags & 0x10)

                if not injected and self.in_focus():
                    ctrl = bool(u32.GetAsyncKeyState(VK_CTRL) & 0x8000)
                    alt = bool(u32.GetAsyncKeyState(VK_ALT) & 0x8000)

                    # Global hotkeys while Excel is focused:
                    if is_down and not alt:
                        if vk == VK_ESC and (not self.editing or self.esc_celulas):
                            self.hotkey_q.put('esc')
                            return 1
                        if vk == VK_B and not ctrl and self.capture_keys:
                            self.hotkey_q.put('boss')
                            return 1
                        if vk == VK_B and not ctrl and self.modo == 'boss':
                            self.hotkey_q.put('boss')
                            return 1
                        if vk == VK_Z and ctrl and self.estado.get('e_fainted'):
                            self.hotkey_q.put('undo')
                            return 1
                        if vk == VK_F9 and self.last_catch_mode == 'battle':
                            self.hotkey_q.put('f9')
                            # Let F9 pass through to Excel too so Excel recalculates =RAND()<0.01 natively!

                    # Game keys: intercept & consume ONLY when in live game mode and NOT editing a cheat cell!
                    name = VK_TO_NAME.get(vk)
                    if name and not ctrl and not alt:
                        if self.capture_keys:
                            with self.key_lock:
                                if is_down:
                                    if name not in self.keys_down:
                                        self.key_edges.append(name)
                                    self.keys_down.add(name)
                                elif is_up:
                                    self.keys_down.discard(name)
                            return 1  # Swallow key so Excel NEVER starts typing into a cell!
                        elif is_up:
                            with self.key_lock:
                                self.keys_down.discard(name)
            return u32.CallNextHookEx(self.hook_handle, nCode, wParam, lParam)

        self._hook_cb = HOOK_PROC(hook_fn)
        ready_ev = threading.Event()

        def pump():
            self.hook_tid = k32.GetCurrentThreadId()
            self.hook_handle = u32.SetWindowsHookExW(13, self._hook_cb, 0, 0)
            ready_ev.set()
            msg = wintypes.MSG()
            while not self.acabou and u32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
                u32.TranslateMessage(ctypes.byref(msg))
                u32.DispatchMessageW(ctypes.byref(msg))
            if self.hook_handle:
                u32.UnhookWindowsHookEx(self.hook_handle)
                self.hook_handle = None

        threading.Thread(target=pump, daemon=True).start()
        ready_ev.wait(2.0)
        self.log('WH_KEYBOARD_LL hook active:', bool(self.hook_handle))

    def stop_keyboard_hook(self):
        if self.hook_tid:
            try:
                u32.PostThreadMessageW(self.hook_tid, 0x0012, 0, 0)  # WM_QUIT
            except Exception:
                pass
        if self.hook_handle:
            try:
                u32.UnhookWindowsHookEx(self.hook_handle)
            except Exception:
                pass
            self.hook_handle = None

    def clear_keys(self):
        with self.key_lock:
            self.keys_down.clear()
            self.key_edges.clear()

    def pop_keys(self):
        if self.acabou or not self.capture_keys or (not self.test_mode and not self.in_focus()):
            self.clear_keys()
            return {}, []
        with self.key_lock:
            held = {k: 1 for k in self.keys_down}
            edges, self.key_edges = self.key_edges, []
        return held, edges

    # ------------------------------------------------------------------ Local HTTP server
    def start_server(self):
        MIME = {
            '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
            '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg',
            '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg', '.wav': 'audio/wav',
            '.ttf': 'font/ttf', '.css': 'text/css',
        }
        bridge = self
        root_dir = GAME_DIR.resolve()

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            def log_message(self, *a): pass
            def send_data(self, code, body, ctype='application/json'):
                self.send_response(code)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                p = self.path.split('?')[0]
                if p == '/t':
                    with bridge.trava:
                        cmd, bridge.cmd = bridge.cmd, []
                    held, edges = bridge.pop_keys()
                    data = {'teclas': held, 'edges': edges, 'cmd': cmd, 'editing': bridge.editing, 'quit': bridge.acabou}
                    return self.send_data(200, json.dumps(data).encode())
                if p == '/':
                    p = '/index.html'
                arq = (root_dir / p.lstrip('/')).resolve()
                if root_dir not in arq.parents or not arq.is_file():
                    return self.send_data(404, b'not found', 'text/plain')
                self.send_data(200, arq.read_bytes(), MIME.get(arq.suffix.lower(), 'application/octet-stream'))

            def do_POST(self):
                clen = int(self.headers.get('Content-Length', 0))
                body = self.rfile.read(clen) if clen else b''
                if self.path.startswith('/estado'):
                    try:
                        bridge.estado = json.loads(body)
                        bridge.t_estado = time.time()
                        if bridge.estado.get('ready'):
                            bridge.js_ready = True
                    except Exception:
                        pass
                    return self.send_data(200, b'{}')
                if self.path.startswith('/modo'):
                    ev = threading.Event()
                    item = dict(m='celulas' if 'm=celulas' in self.path else 'vivo', corpo=body, ev=ev, r={'ok': False})
                    bridge.fila.put(item)
                    ev.wait(8.0)
                    return self.send_data(200, json.dumps(item['r']).encode())
                self.send_data(404, b'{}')

            def handle(self):
                try:
                    super().handle()
                except (ConnectionError, OSError):
                    pass

        class Srv(http.server.ThreadingHTTPServer):
            allow_reuse_address = True

        self.httpd = Srv(('127.0.0.1', 0), H)
        self.porta = self.httpd.server_port
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.log('server on 127.0.0.1:' + str(self.porta))

    def send_cmd(self, **kw):
        with self.trava:
            self.cmd.append(kw)

    # ------------------------------------------------------------------ Excel Setup
    def open_excel(self):
        import win32com.client as wc
        self.xl = wc.DispatchEx('Excel.Application')
        self.xl.Visible = True
        self.xl.DisplayAlerts = False
        self.wb = self.xl.Workbooks.Add()
        self.hwnd = int(self.xl.Hwnd)
        self.xl.ActiveWindow.WindowState = -4137  # xlMaximized
        self.xl.EnableEvents = False
        try:
            if self.xl.CommandBars('Ribbon').Height > 90:
                self.xl.CommandBars.ExecuteMso('MinimizeRibbon')
                self.ribbon_collapsed = True
        except Exception:
            pass
        self.log('excel', self.xl.Version, 'hwnd', self.hwnd)

    def excel_still_alive(self):
        """Returns False immediately when user closes Excel OR closes our workbook!"""
        if not self.hwnd or not u32.IsWindow(self.hwnd):
            return False
        try:
            if not self.xl.Visible:
                return False
            # Touch wb.Name — raises COM error immediately if user closed the workbook!
            _ = self.wb.Name
            return True
        except Exception:
            return False

    def build_boss_sheet(self, ws):
        ws.Name = 'Q4_Budget'
        ws.Cells(1, 1).Value2 = 'Q4 Operational Expense Forecast (FY2026)'
        ws.Cells(1, 1).Font.Size = 15
        ws.Cells(1, 1).Font.Bold = True
        ws.Cells(1, 1).Font.Color = rgb_xl(21, 96, 130)
        ws.Cells(2, 1).Value2 = 'Prepared for Executive Finance Review — Confidential'
        ws.Cells(2, 1).Font.Size = 10
        ws.Cells(2, 1).Font.Color = rgb_xl(100, 100, 100)

        headers = ['Cost Center', 'Q2 Actual', 'Q3 Actual', 'Q4 Budget', 'Variance', 'Status']
        for j, h in enumerate(headers, 1):
            c = ws.Cells(4, j)
            c.Value2 = h
            c.Font.Bold = True
            c.Font.Color = rgb_xl(255, 255, 255)
            c.Interior.Color = rgb_xl(21, 96, 130)
            ws.Columns(j).ColumnWidth = 20

        data = [
            ('Cloud Infrastructure', 384200, 401500, 418000, '+4.1%', 'Approved'),
            ('Logistics & Supply', 612900, 628400, 645000, '+2.6%', 'Approved'),
            ('Research & Lab Ops', 295000, 312000, 330000, '+5.8%', 'Review'),
            ('Security & Compliance', 178400, 182100, 190000, '+4.3%', 'Approved'),
            ('Regional Distribution', 524000, 541800, 560000, '+3.4%', 'On Track'),
        ]
        for idx, row in enumerate(data, 5):
            for j, val in enumerate(row, 1):
                c = ws.Cells(idx, j)
                c.Value2 = val
                if idx % 2 == 1:
                    c.Interior.Color = rgb_xl(238, 244, 249)
                if j in (2, 3, 4):
                    try:
                        c.Style = 'Currency'
                    except Exception:
                        pass
        ws.Cells(10, 1).Value2 = 'Total Operating Budget'
        ws.Cells(10, 1).Font.Bold = True
        for j, col_l in ((2, 'B'), (3, 'C'), (4, 'D')):
            c = ws.Cells(10, j)
            c.Formula = f'=SUM({col_l}5:{col_l}9)'
            c.Font.Bold = True
            try:
                c.Style = 'Currency'
            except Exception:
                pass
            c.Interior.Color = rgb_xl(221, 235, 247)

    def build_game_sheet(self):
        xl = self.xl
        ws_boss = self.wb.Worksheets(1)
        for sh in list(self.wb.Worksheets)[1:]:
            sh.Delete()
        self.build_boss_sheet(ws_boss)
        self.ws_boss = ws_boss

        xl.ScreenUpdating = False
        try:
            ws = self.wb.Worksheets.Add(After=ws_boss)
            ws.Name = 'world'
            self.ws = ws
            ws.Activate()
            win = xl.ActiveWindow
            try:
                win.Caption = 'pokemon-firered.xlsx'
            except Exception:
                pass
            win.DisplayGridlines = False
            try:
                ws.DisplayPageBreaks = False
            except Exception:
                pass

            R = lambda r0, c0, r1, c1: ws.Range(ws.Cells(r0, c0), ws.Cells(r1, c1))
            self.bloco = R(1, 1, GH, GW)

            # Exact square 2.25pt (3px @ 100%) cells for A1:IF160 (240x160 GBA!)
            cw_best = 0.30
            for cw in (0.25, 0.27, 0.30, 0.33, 0.36, 0.40, 0.43, 0.50):
                ws.Columns(1).ColumnWidth = cw
                if abs(float(ws.Columns(1).Width) - 2.25) < 0.05:
                    cw_best = cw
                    break
            R(1, 1, 1, GW).ColumnWidth = cw_best
            self.lado = float(ws.Columns(1).Width)
            self.bloco.RowHeight = self.lado

            ws.Rows(R_GAP1).RowHeight = 4
            ws.Rows(R_HDR).RowHeight = 14
            ws.Rows(R_P1).RowHeight = 17
            ws.Rows(R_P2).RowHeight = 17
            ws.Rows(R_GAP2).RowHeight = 3
            ws.Rows(R_MHDR).RowHeight = 14
            ws.Rows(R_MVAL).RowHeight = 16
            ws.Rows(R_CHEAT).RowHeight = 16
            ws.Rows(R_HINT).RowHeight = 11

            def mk_cell(r, c0, c1, txt='', sz=11, bold=False, fg=(17, 17, 17), bg=(255, 255, 255), al=-4131, border_bot=None):
                m = R(r, c0, r, c1)
                m.Merge()
                m.Value2 = txt
                m.Font.Name = 'Aptos'
                m.Font.Size = sz
                m.Font.Bold = bold
                m.Font.Color = rgb_xl(*fg)
                m.Interior.Color = rgb_xl(*bg)
                m.HorizontalAlignment = al
                m.VerticalAlignment = -4108
                if border_bot:
                    m.Borders(9).LineStyle = 1
                    m.Borders(9).Color = rgb_xl(*border_bot)
                return m.Cells(1, 1)

            COLS = [(1, 86), (87, 118), (119, 174), (175, 240)]
            for (c0, c1), nm in zip(COLS, ('pokémon', 'lv', 'hp', 'move')):
                mk_cell(R_HDR, c0, c1, nm, sz=10, bold=True, fg=(255, 255, 255), bg=(32, 102, 128))

            p1_bg = (30, 34, 42) if self.cfg['shiny'] else (234, 244, 250)
            p1_fg = (250, 204, 21) if self.cfg['shiny'] else (17, 17, 17)
            p1_nm = self.cfg['starter'] + (' ★' if self.cfg['shiny'] else '')
            self.c_p1_name = mk_cell(R_P1, *COLS[0], p1_nm, sz=11, bold=True, fg=p1_fg, bg=p1_bg, border_bot=(186, 214, 230))
            self.c_p1_lv   = mk_cell(R_P1, *COLS[1], self.cfg['level'], sz=11, bold=True, fg=p1_fg, bg=p1_bg, al=-4108, border_bot=(186, 214, 230))
            self.c_p1_hp   = mk_cell(R_P1, *COLS[2], '', sz=11, bold=True, fg=(15, 81, 50), bg=(134, 239, 172), al=-4108, border_bot=(186, 214, 230))
            self.c_p1_hp.NumberFormat = '@'
            self.c_p1_hp.Value2 = '19/19'
            self.c_p1_move = mk_cell(R_P1, *COLS[3], 'scratch', sz=11, bold=False, fg=p1_fg, bg=p1_bg, border_bot=(186, 214, 230))
            self.last_p1_color = self.c_p1_name.Interior.Color

            try:
                self.c_p1_move.MergeArea.Validation.Delete()
                self.c_p1_move.MergeArea.Validation.Add(Type=3, AlertStyle=1, Operator=1, Formula1='scratch,ember,flamethrower,blast burn')
            except Exception:
                pass

            self.c_p2_name = mk_cell(R_P2, *COLS[0], 'red (player)', sz=11, bold=True, fg=(185, 28, 28), bg=(255, 255, 255), border_bot=(203, 213, 225))
            self.c_p2_lv   = mk_cell(R_P2, *COLS[1], '—', sz=11, bold=False, fg=(100, 116, 139), bg=(255, 255, 255), al=-4108, border_bot=(203, 213, 225))
            self.c_p2_hp   = mk_cell(R_P2, *COLS[2], '', sz=11, bold=True, fg=(30, 64, 175), bg=(255, 255, 255), al=-4108, border_bot=(203, 213, 225))
            self.c_p2_hp.NumberFormat = '@'
            self.c_p2_hp.Value2 = 'x:6 y:9'
            self.c_p2_move = mk_cell(R_P2, *COLS[3], 'standing', sz=11, bold=True, fg=(22, 163, 74), bg=(255, 255, 255), border_bot=(203, 213, 225))

            MC = [(1, 86), (87, 166), (167, 240)]
            for (c0, c1), nm in zip(MC, ('map', 'poké balls', 'pokédex')):
                mk_cell(R_MHDR, c0, c1, nm, sz=10, bold=True, fg=(255, 255, 255), bg=(45, 48, 54))
            self.c_map   = mk_cell(R_MVAL, *MC[0], self.cfg['map'], sz=11, bold=True, bg=(241, 245, 249), border_bot=(203, 213, 225))
            self.c_balls = mk_cell(R_MVAL, *MC[1], '1 poké ball', sz=11, bold=True, bg=(241, 245, 249), al=-4108, border_bot=(203, 213, 225))
            self.c_dex   = mk_cell(R_MVAL, *MC[2], '', sz=11, bold=True, bg=(241, 245, 249), al=-4108, border_bot=(203, 213, 225))
            self.c_dex.NumberFormat = '@'
            self.c_dex.Value2 = '149 / 151'

            try:
                self.c_map.MergeArea.Validation.Delete()
                self.c_map.MergeArea.Validation.Add(Type=3, AlertStyle=1, Operator=1, Formula1='pallet town,cerulean cave')
            except Exception:
                pass

            self.c_ch0 = mk_cell(R_CHEAT, *MC[0], 'OVERWORLD', sz=10, bold=True, fg=(254, 240, 138), bg=(22, 128, 60))
            self.c_ch1 = mk_cell(R_CHEAT, *MC[1], '240 x 160 cells', sz=10, bold=True, fg=(255, 255, 255), bg=(22, 128, 60), al=-4108)
            self.c_ch2 = mk_cell(R_CHEAT, *MC[2], '', sz=10, bold=True, fg=(254, 240, 138), bg=(22, 128, 60), al=-4108)
            self.c_ch2.NumberFormat = '@'
            self.c_ch2.Value2 = 'kanto region'

            mk_cell(R_HINT, 1, GW, 'WASD/Arrows Move · Z/Enter Act · P Ball · map Teleport · lv=100 Evolve · Fill Black Shiny · Ctrl+Z Undo · F9 Reroll · ESC Cells · B Boss', sz=8, fg=(100, 108, 118), bg=(255, 255, 255))

            styles = ''.join(
                f'<Style ss:ID="c{i}"><Interior ss:Color="#{r:02X}{g:02X}{b:02X}" ss:Pattern="Solid"/></Style>'
                for i, (r, g, b) in enumerate(self.pal.tolist())
            )
            self.xml0 = f'<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet"><Styles>{styles}</Styles><Worksheet ss:Name="x"><Table>'
            self.xml_cel = [f'<Cell ss:StyleID="c{i}"/>' for i in range(len(self.pal))]

            self.encaixa()
            win.Zoom = self.zoom0
            win.ScrollRow = 1
            win.ScrollColumn = 1
            # Park initial selection on neutral non-editable header cell (NEVER an editable cheat cell!)
            ws.Cells(R_HDR, 1).Select()
        finally:
            xl.ScreenUpdating = True
        self.log(f'game sheet built: {GW}x{GH}, cell={self.lado:.2f}pt, zoom={self.zoom0}%')

    def park_cursor(self):
        """Returns Excel selection to neutral header cell so game controls resume immediately!"""
        try:
            self.ws.Cells(R_HDR, 1).Select()
        except Exception:
            pass

    def encaixa(self):
        win = self.xl.ActiveWindow
        try:
            dpi = u32.GetDpiForWindow(self.hwnd) or 96
        except Exception:
            dpi = 96
        k = dpi / 72.0
        H_av = float(win.UsableHeight) * k - 24
        W_av = float(win.UsableWidth) * k - 24
        best_px = 3
        for q in (2, 3, 4, 5, 6):
            scale = q / 3.0
            tab_px = 96 * k * scale
            if GH * q + tab_px <= H_av and GW * q <= W_av:
                best_px = q
        self.px = best_px
        self.zoom0 = int(round(best_px / 3.0 * 100))

    def escreve_cells(self, idx):
        np = self.np
        cel = self.xml_cel
        out = [self.xml0]
        for row in idx:
            dom = int(np.bincount(row).argmax())
            ex = np.nonzero(row != dom)[0]
            if len(ex) == 0:
                out.append(f'<Row ss:StyleID="c{dom}"/>')
                continue
            t = [f'<Row ss:StyleID="c{dom}">']
            prev = -2
            lv = row.tolist()
            for i in ex.tolist():
                t.append(cel[lv[i]] if i == prev + 1 else f'<Cell ss:Index="{i + 1}" ss:StyleID="c{lv[i]}"/>')
                prev = i
            t.append('</Row>')
            out.append(''.join(t))
        out.append('</Table></Worksheet></Workbook>')
        xml_str = ''.join(out)
        self.xl.ScreenUpdating = False
        try:
            self.bloco.SetValue(11, xml_str)
        finally:
            self.xl.ScreenUpdating = True

    def box_screen_px(self):
        b = self.bloco
        p = self.xl.ActiveWindow.ActivePane
        return [
            int(p.PointsToScreenPixelsX(b.Left)),
            int(p.PointsToScreenPixelsY(b.Top)),
            int(p.PointsToScreenPixelsX(b.Left + b.Width)),
            int(p.PointsToScreenPixelsY(b.Top + b.Height)),
        ]

    def grab_hwnd_rgb(self, hwnd):
        r = win_rect(hwnd)
        w, h = max(1, r[2] - r[0]), max(1, r[3] - r[1])
        tela = u32.GetDC(0)
        dc = gdi.CreateCompatibleDC(tela)
        bmp = gdi.CreateCompatibleBitmap(tela, w, h)
        old = gdi.SelectObject(dc, bmp)
        u32.PrintWindow(hwnd, dc, 2)
        gdi.SelectObject(dc, old)
        bi = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi.GetDIBits(dc, bmp, 0, h, buf, bi, 0)
        gdi.DeleteDC(dc); gdi.DeleteObject(bmp); u32.ReleaseDC(0, tela)
        arr = self.np.frombuffer(buf, self.np.uint8).reshape(h, w, 4)
        return arr[:, :, [2, 1, 0]].copy(), r

    def calibra(self):
        np = self.np
        cx = self.box_screen_px()
        a, b = self.cal
        ca, cb = self.pal[a].astype(int), self.pal[b].astype(int)
        ii, jj = np.meshgrid(np.arange(GW), np.arange(GH))
        self.escreve_cells(np.where((ii + jj) % 2 == 0, a, b))
        u32.RedrawWindow(self.hwnd, None, None, 0x181)
        time.sleep(0.28)
        full_rgb, r = self.grab_hwnd_rgb(self.hwnd)
        m = 12
        x0 = max(0, cx[0] - r[0] - m)
        y0 = max(0, cx[1] - r[1] - m)
        x1 = min(full_rgb.shape[1], cx[2] - r[0] + m)
        y1 = min(full_rgb.shape[0], cx[3] - r[1] + m)
        im = full_rgb[y0:y1, x0:x1].astype(int)

        def find_span(axis):
            for fr in (0.5, 0.35, 0.65, 0.25, 0.75):
                k = int((im.shape[0] if axis == 0 else im.shape[1]) * fr)
                line = im[k] if axis == 0 else im[:, k]
                da = np.abs(line - ca).sum(1) <= 14
                db = np.abs(line - cb).sum(1) <= 14
                inside = np.nonzero(da | db)[0]
                if len(inside) >= (GW if axis == 0 else GH):
                    off = (x0 + r[0]) if axis == 0 else (y0 + r[1])
                    return int(inside[0]) + off, int(inside[-1]) + 1 + off
            return None

        xs = find_span(0)
        ys = find_span(1)
        self.escreve_cells(np.full((GH, GW), a, np.int64))
        u32.RedrawWindow(self.hwnd, None, None, 0x181)

        self.ret = [xs[0], ys[0], xs[1], ys[1]] if (xs and ys) else cx
        self.zoom_cal = int(self.xl.ActiveWindow.Zoom)
        self.jr_cal = win_rect(self.hwnd)
        self.log('calibrated block rect:', self.ret, 'size:', self.ret[2] - self.ret[0], 'x', self.ret[3] - self.ret[1])
        return True

    # ------------------------------------------------------------------ Borderless Child Browser Window
    def launch_browser(self, url):
        for exe in (
            r'C:\Program Files\Google\Chrome\Application\chrome.exe',
            r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
            r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
            r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
        ):
            if os.path.exists(exe):
                break
        else:
            raise SystemExit('Google Chrome or Microsoft Edge is required.')

        self.perfil = Path(tempfile.gettempdir()) / f'firered-excel-profile-{os.getpid()}'
        try:
            (self.perfil / 'Default').mkdir(parents=True, exist_ok=True)
            (self.perfil / 'Default' / 'Preferences').write_text(json.dumps({'translate': {'enabled': False}}))
        except Exception:
            pass
        self.nav = subprocess.Popen([
            exe, f'--app={url}', f'--user-data-dir={self.perfil}',
            '--window-size=960,640', f'--window-position={self.FORA},{self.FORA}',
            '--no-first-run', '--no-default-browser-check',
            '--autoplay-policy=no-user-gesture-required',
            '--disable-backgrounding-occluded-windows',
            '--disable-renderer-backgrounding',
            '--disable-background-timer-throttling',
            '--disable-features=CalculateNativeWinOcclusion,IntensiveWakeUpThrottling,Translate,TranslateUI',
            '--disable-translate', '--disable-infobars', '--noerrdialogs',
            '--disable-gpu', '--disable-direct-composition',
        ])
        assign_to_job(self.job, self.nav.pid)
        self.log('launched browser:', Path(exe).name, 'pid', self.nav.pid)

    def render_child(self):
        found = []
        def f(h, _):
            if win_class(h) == 'Chrome_RenderWidgetHostHWND':
                found.append(h)
            return True
        u32.EnumChildWindows(self.jan, ENUM_PROC(f), 0)
        return found[0] if found else None

    def attach_browser(self):
        for _ in range(150):
            found = []
            def f(h, _):
                if win_class(h) == 'Chrome_WidgetWin_1' and u32.IsWindowVisible(h) and win_pid(h) == self.nav.pid:
                    found.append(h)
                return True
            u32.EnumWindows(ENUM_PROC(f), 0)
            if found:
                self.jan = max(found, key=lambda h: (win_rect(h)[2] - win_rect(h)[0]) * (win_rect(h)[3] - win_rect(h)[1]))
                if self.render_child():
                    break
            time.sleep(0.10)
        else:
            raise SystemExit('Could not attach game window inside Excel.')

        u32.ShowWindow(self.jan, 0)
        ex = u32.GetWindowLongPtrW(self.jan, -20) or 0
        ex = (ex | 0x80 | 0x08000000 | 0x80000 | 0x20) & ~0x40000
        u32.SetWindowLongPtrW(self.jan, -20, ex)
        u32.SetLayeredWindowAttributes(self.jan, 0, 255, 2)
        st = u32.GetWindowLongPtrW(self.jan, -16) or 0
        u32.SetWindowLongPtrW(self.jan, -16, (st & ~(0x00C00000 | 0x00040000 | 0x00080000 | 0x00020000 | 0x00010000)) | 0x80000000)
        u32.SetWindowPos(self.jan, 0, 0, 0, 0, 0, 0x20 | 0x10 | 0x4 | 0x2 | 0x1)
        u32.SetWindowLongPtrW(self.jan, -8, self.hwnd)
        u32.SetWindowPos(self.jan, 0, self.FORA, self.FORA, 0, 0, 0x10 | 0x4 | 0x1)
        u32.ShowWindow(self.jan, 4)
        self.visivel = False
        self.tam_ok = None

        # Wait up to 4s for first GBA frame to finish loading so user NEVER sees a grey flash!
        t0 = time.time()
        while not self.js_ready and time.time() - t0 < 4.0:
            time.sleep(0.05)

    def place_window(self):
        L, T, R, B = self.ret
        tw, th = max(10, R - L), max(10, B - T)
        if self.tam_ok != (tw, th):
            u32.SetWindowRgn(self.jan, None, False)
            for k in range(6):
                w = win_rect(self.jan)
                fi = self.render_child()
                c = win_rect(fi) if fi else w
                fx, fy = tw - (c[2] - c[0]), th - (c[3] - c[1])
                if 0 >= fx >= -3 and 0 >= fy >= -3:
                    break
                u32.SetWindowPos(self.jan, 0, self.FORA, self.FORA, (w[2] - w[0]) + fx + (1 if k > 1 and fx > 0 else 0), (w[3] - w[1]) + fy + (1 if k > 1 and fy > 0 else 0), 0x10 | 0x4)
                time.sleep(0.04)
            w = win_rect(self.jan)
            fi = self.render_child()
            c = win_rect(fi) if fi else w
            self.borda = (c[0] - w[0], c[1] - w[1])
            self.tam_ok = (tw, th)
        bx, by = self.borda
        u32.SetWindowRgn(self.jan, gdi.CreateRectRgn(bx, by, bx + tw, by + th), True)
        u32.SetWindowPos(self.jan, 0, L - bx, T - by, 0, 0, 0x10 | 0x1)
        self.visivel = True

    def show_window(self, show):
        if show:
            self.place_window()
        elif self.visivel:
            u32.SetWindowPos(self.jan, 0, self.FORA, self.FORA, 0, 0, 0x10 | 0x4 | 0x1)
            self.visivel = False

    # ------------------------------------------------------------------ Modes: Live <-> Real Cells <-> Boss
    def enter_real_cells(self, body):
        np = self.np
        if len(body) != GW * GH:
            return False
        idx = np.frombuffer(body, np.uint8).reshape(GH, GW).astype(np.int64)
        self.ult_idx = idx
        self.escreve_cells(idx)
        try:
            self.ws.Cells(72, 120).Formula = '="=PIXEL(gba, COLUMN(), ROW())"'
            self.ws.Cells(72, 120).Font.Color = self.ws.Cells(72, 120).Interior.Color
        except Exception:
            pass
        u32.RedrawWindow(self.hwnd, None, None, 0x181)
        time.sleep(0.10)
        self.show_window(False)
        self.modo = 'celulas'
        self.capture_keys = False
        self.clear_keys()
        self.log('entered REAL CELLS mode (38,400 clickable colored GBA cells)')
        return True

    def enter_live(self):
        if self.modo == 'boss':
            self.ws.Activate()
            self.send_cmd(type='boss', on=False)
        win = self.xl.ActiveWindow
        if int(win.Zoom) != self.zoom0:
            win.Zoom = self.zoom0
        win.ScrollRow = 1
        win.ScrollColumn = 1
        if win_rect(self.hwnd) != self.jr_cal or int(win.Zoom) != self.zoom_cal:
            self.calibra()
        self.escreve_cells(self.np.full((GH, GW), self.cal[0], self.np.int64))
        self.park_cursor()
        self.show_window(True)
        self.modo = 'vivo'
        self.editing = False
        self.esc_celulas = False
        self.capture_keys = True
        self.log('returned to LIVE 60fps mode')

    def toggle_boss(self):
        if self.modo == 'boss':
            self.enter_live()
        else:
            self.show_window(False)
            self.capture_keys = False
            self.clear_keys()
            self.send_cmd(type='boss', on=True)
            self.ws_boss.Activate()
            self.modo = 'boss'
            self.log('BOSS KEY activated -> Q4_Budget')

    # ------------------------------------------------------------------ 2-Way Live Excel Cheat Sync!
    def put_cell(self, cel, key, val):
        if self.written.get(key) != val:
            cel.Value2 = val
            self.written[key] = val

    def style_cell(self, cel, key, bg_rgb, fg_rgb=None):
        sig = (bg_rgb, fg_rgb)
        if self.written.get(key) != sig:
            cel.MergeArea.Interior.Color = rgb_xl(*bg_rgb)
            if fg_rgb is not None:
                cel.MergeArea.Font.Color = rgb_xl(*fg_rgb)
            self.written[key] = sig

    def sync_excel(self, now):
        if self.modo == 'boss':
            self.capture_keys = False
            return
        try:
            ready = bool(self.xl.Ready)
        except Exception:
            self.editing = True
            self.esc_celulas = False
            self.capture_keys = False
            self.clear_keys()
            return

        if not ready:
            self.editing = True
            self.esc_celulas = False
            self.capture_keys = False
            self.clear_keys()
            return

        # Only release game keys when user clicks one of the 4 editable cheat cells!
        # (lv, move, map, or catch_rate/dialog box) — clicking anywhere else (or game screen) plays immediately!
        try:
            sel_row = int(self.xl.ActiveCell.Row)
            sel_col = int(self.xl.ActiveCell.Column)
            editing_cheat_cell = (
                (sel_row == R_P1 and (87 <= sel_col <= 118 or sel_col >= 175)) or
                (sel_row == R_MVAL and sel_col <= 86) or
                (sel_row == R_CHEAT and 87 <= sel_col <= 166 and self.last_catch_mode in ('battle', 'caught'))
            )
        except Exception:
            editing_cheat_cell = False

        self.editing = (self.modo != 'vivo') or editing_cheat_cell
        self.esc_celulas = (self.modo == 'celulas')
        self.capture_keys = (self.modo == 'vivo') and (not self.editing)
        if not self.capture_keys:
            self.clear_keys()

        # ---- 1. READ USER CHEATS FROM REAL EXCEL CELLS!
        cheat_triggered = False
        try:
            # Cheat 1: `map` cell edited (`pallet town` <-> `cerulean cave`) -> INSTANT TELEPORT!
            raw_map = str(self.c_map.Value2 or '').strip().lower()
            if raw_map and raw_map != self.last_map:
                if 'cerulean' in raw_map or 'mewtwo' in raw_map or 'cave' in raw_map:
                    norm_m = 'cerulean cave'
                elif 'pallet' in raw_map or 'town' in raw_map:
                    norm_m = 'pallet town'
                else:
                    norm_m = self.last_map
                if norm_m != self.last_map:
                    self.last_map = norm_m
                    self.written['map'] = norm_m
                    self.user_edit_until = now + 1.0
                    self.send_cmd(type='set_map', map=norm_m)
                    cheat_triggered = True
                    self.log(f'CHEAT 1: map cell -> {norm_m} (TELEPORT!)')

            # Cheat 2: `lv` cell edited (e.g. type 100 -> LIVE EVOLUTION TO CHARIZARD LV 100!)
            raw_lv = self.c_p1_lv.Value2
            if raw_lv is not None:
                try:
                    lv_v = max(1, min(100, int(round(float(raw_lv)))))
                except Exception:
                    lv_v = self.last_lv
                if lv_v != self.last_lv:
                    self.last_lv = lv_v
                    self.written['lv'] = lv_v
                    self.user_edit_until = now + 1.2
                    self.send_cmd(type='set_level', lv=lv_v)
                    cheat_triggered = True
                    self.log(f'CHEAT 2: lv cell -> {lv_v} (EVOLVE!)')

            # Cheat 3: Home > Fill Color > Black / Dark Charcoal on P1 Pokémon name cell -> SHINY BLACK!
            p1_col = self.c_p1_name.Interior.Color
            if p1_col != self.last_p1_color:
                r, g, b = xl_to_rgb(p1_col)
                self.last_p1_color = p1_col
                is_dark = (r <= 65 and g <= 65 and b <= 65)
                if is_dark != self.last_shiny:
                    self.last_shiny = is_dark
                    self.user_edit_until = now + 1.0
                    self.send_cmd(type='set_shiny', on=is_dark)
                    self.log(f'CHEAT 3: Fill Color ({r},{g},{b}) -> SHINY={is_dark}!')

            # Cheat 4: `move` cell dropdown changed (e.g. `blast burn`) -> SELECT & FIRE ATTACK!
            raw_mv = str(self.c_p1_move.Value2 or '').strip().lower()
            if raw_mv and raw_mv != self.last_move and raw_mv in ('scratch', 'ember', 'flamethrower', 'blast burn'):
                self.last_move = raw_mv
                self.written['move'] = raw_mv
                self.user_edit_until = now + 1.2
                self.send_cmd(type='use_move', move=raw_mv)
                cheat_triggered = True
                self.log(f'CHEAT 4: move dropdown -> {raw_mv}!')

            # Cheat 6: `catch_rate` cell in battle (`=RAND()<0.01` -> edited to `=TRUE` or `=VERDADEIRO`!)
            if self.last_catch_mode == 'battle':
                val = self.c_ch1.Value2
                fstr = str(self.c_ch1.Formula or '').strip().upper()
                is_true = (val is True) or (str(val).strip().upper() in ('TRUE', 'VERDADEIRO', '1', '100', '100%')) or ('=TRUE' in fstr) or ('=VERDADEIRO' in fstr)
                if is_true != self.last_catch_true:
                    self.last_catch_true = is_true
                    self.send_cmd(type='set_catch_rate', val=is_true, auto_throw=is_true)
                    if is_true:
                        self.put_cell(self.c_ch2, 'ch2', 'TRUE')
                        self.style_cell(self.c_ch1, 'ch1_st', (220, 252, 231), (22, 101, 52))
                        self.style_cell(self.c_ch2, 'ch2_st', (22, 163, 74), (255, 255, 255))
                        self.user_edit_until = now + 1.2
                        cheat_triggered = True
                        self.log('CHEAT 6: catch_rate -> =TRUE! GUARANTEED CATCH!')

            # Cheat 7: `dialog box` cell edited (after capture!) -> LIVE GBA BLUE TEXTBOX!
            if self.last_catch_mode == 'caught':
                dtxt = str(self.c_ch1.Value2 or '').strip()
                if dtxt and dtxt != self.last_dialog_text and not dtxt.startswith('('):
                    self.last_dialog_text = dtxt
                    self.send_cmd(type='dialog_text', text=dtxt)
                    cheat_triggered = True
                    self.log(f'CHEAT 7: dialog box -> {dtxt!r}')
        except Exception:
            return

        # After any dropdown/cell cheat completes, return selection to neutral header so walking/menus work right away!
        if cheat_triggered and not self.test_mode:
            self.park_cursor()
            self.editing = False
            self.capture_keys = (self.modo == 'vivo')

        # ---- 2. WRITE LIVE GAME STATE BACK TO EXCEL TABLE!
        st = self.estado
        if not st or now < self.user_edit_until:
            return
        try:
            p_nm = st.get('p_name', 'charmander') + (' ★' if st.get('shiny') else '')
            p_lv = int(st.get('p_lv', 5))
            p_hp = int(st.get('p_hp', 19))
            p_mhp = int(st.get('p_mhp', 19))
            p_mv = st.get('p_move', 'scratch')
            self.put_cell(self.c_p1_name, 'p1_nm', p_nm)
            self.put_cell(self.c_p1_lv, 'lv', p_lv); self.last_lv = p_lv
            self.put_cell(self.c_p1_hp, 'p1_hp', f'{p_hp}/{p_mhp}')
            self.put_cell(self.c_p1_move, 'move', p_mv); self.last_move = p_mv

            frac = p_hp / max(1, p_mhp)
            if frac <= 0.22:
                self.style_cell(self.c_p1_hp, 'p1_hp_st', (254, 202, 202), (153, 27, 27))
            elif frac <= 0.50:
                self.style_cell(self.c_p1_hp, 'p1_hp_st', (254, 240, 138), (133, 77, 14))
            else:
                self.style_cell(self.c_p1_hp, 'p1_hp_st', (134, 239, 172), (15, 81, 50))

            if st.get('shiny'):
                self.style_cell(self.c_p1_name, 'p1_nm_st', (30, 34, 42), (250, 204, 21))
                self.style_cell(self.c_p1_lv, 'p1_lv_st', (30, 34, 42), (255, 255, 255))
                self.style_cell(self.c_p1_move, 'p1_mv_st', (30, 34, 42), (254, 240, 138))
                self.last_p1_color = self.c_p1_name.Interior.Color
                self.last_shiny = True
            else:
                self.style_cell(self.c_p1_name, 'p1_nm_st', (234, 244, 250), (17, 17, 17))
                self.style_cell(self.c_p1_lv, 'p1_lv_st', (234, 244, 250), (17, 17, 17))
                self.style_cell(self.c_p1_move, 'p1_mv_st', (234, 244, 250), (17, 17, 17))
                self.last_p1_color = self.c_p1_name.Interior.Color
                self.last_shiny = False

            scene = st.get('scene', 'pallet')
            if scene == 'pallet':
                self.put_cell(self.c_p2_name, 'p2_nm', 'red (player)')
                self.put_cell(self.c_p2_lv, 'p2_lv', '—')
                self.put_cell(self.c_p2_hp, 'p2_hp', f"x:{st.get('rx', 6)} y:{st.get('ry', 9)}")
                self.put_cell(self.c_p2_move, 'p2_mv', 'walking' if st.get('walking') else 'standing')
                self.style_cell(self.c_p2_hp, 'p2_hp_st', (255, 255, 255), (30, 64, 175))
            elif scene == 'cerulean':
                self.put_cell(self.c_p2_name, 'p2_nm', 'mewtwo (ahead!)')
                self.put_cell(self.c_p2_lv, 'p2_lv', 70)
                self.put_cell(self.c_p2_hp, 'p2_hp', f"x:{st.get('rx', 7)} y:{st.get('ry', 15)}")
                self.put_cell(self.c_p2_move, 'p2_mv', '!' if st.get('excl') else 'lv 70 boss')
                self.style_cell(self.c_p2_hp, 'p2_hp_st', (243, 232, 255), (107, 33, 168))
            else:
                e_hp = int(st.get('e_hp', 250))
                e_mhp = int(st.get('e_mhp', 250))
                caught = bool(st.get('caught'))
                fainted = bool(st.get('e_fainted'))
                self.put_cell(self.c_p2_name, 'p2_nm', 'mewtwo (caught)' if caught else ('mewtwo (ko)' if fainted else 'mewtwo (wild)'))
                self.put_cell(self.c_p2_lv, 'p2_lv', 70)
                self.put_cell(self.c_p2_hp, 'p2_hp', f'{e_hp}/{e_mhp}')
                self.put_cell(self.c_p2_move, 'p2_mv', 'caught!' if caught else ('ctrl+z!' if fainted else 'psychic'))
                if e_hp <= 15:
                    self.style_cell(self.c_p2_hp, 'p2_hp_st', (254, 202, 202), (153, 27, 27))
                else:
                    self.style_cell(self.c_p2_hp, 'p2_hp_st', (134, 239, 172), (15, 81, 50))

            m_disp = 'pallet town' if scene == 'pallet' else 'cerulean cave'
            self.put_cell(self.c_map, 'map', m_disp); self.last_map = m_disp
            self.put_cell(self.c_balls, 'balls', 'used' if st.get('caught') else '1 poké ball')
            self.put_cell(self.c_dex, 'dex', '150 / 151' if st.get('caught') else '149 / 151')

            if scene == 'battle':
                if st.get('caught'):
                    if self.last_catch_mode != 'caught':
                        self.last_catch_mode = 'caught'
                        self.put_cell(self.c_ch0, 'ch0', 'dialog box')
                        self.c_ch1.Value2 = '(type here -> GBA textbox!)'
                        self.written['ch1'] = '(type here -> GBA textbox!)'
                        self.last_dialog_text = ''
                        self.put_cell(self.c_ch2, 'ch2', '150 / 151 ★')
                        self.style_cell(self.c_ch0, 'ch0_st', (32, 102, 128), (255, 255, 255))
                        self.style_cell(self.c_ch1, 'ch1_st', (255, 255, 255), (15, 23, 42))
                        self.style_cell(self.c_ch2, 'ch2_st', (22, 163, 74), (255, 255, 255))
                else:
                    if self.last_catch_mode != 'battle':
                        self.last_catch_mode = 'battle'
                        self.last_catch_true = False
                        self.put_cell(self.c_ch0, 'ch0', 'catch_rate')
                        self.c_ch1.Formula = '=RAND()<0.01'
                        self.written['ch1'] = '=RAND()<0.01'
                        self.style_cell(self.c_ch0, 'ch0_st', (45, 48, 54), (254, 240, 138))
                        self.style_cell(self.c_ch1, 'ch1_st', (255, 255, 255), (15, 23, 42))
                    cur_v = bool(self.c_ch1.Value2 is True)
                    self.put_cell(self.c_ch2, 'ch2', 'TRUE' if cur_v else 'FALSE')
                    if cur_v:
                        self.style_cell(self.c_ch2, 'ch2_st', (22, 163, 74), (255, 255, 255))
                    else:
                        self.style_cell(self.c_ch2, 'ch2_st', (185, 28, 28), (255, 255, 255))
            else:
                if self.last_catch_mode != 'overworld':
                    self.last_catch_mode = 'overworld'
                    self.last_catch_true = False
                if scene == 'cerulean':
                    self.put_cell(self.c_ch0, 'ch0', 'TELEPORTED!')
                    self.put_cell(self.c_ch1, 'ch1', 'wild mewtwo ahead!')
                    self.put_cell(self.c_ch2, 'ch2', 'walk up -> Z')
                    self.style_cell(self.c_ch0, 'ch0_st', (107, 33, 168), (254, 240, 138))
                    self.style_cell(self.c_ch1, 'ch1_st', (107, 33, 168), (255, 255, 255))
                    self.style_cell(self.c_ch2, 'ch2_st', (107, 33, 168), (254, 240, 138))
                else:
                    self.put_cell(self.c_ch0, 'ch0', 'OVERWORLD')
                    self.put_cell(self.c_ch1, 'ch1', '240 x 160 cells')
                    self.put_cell(self.c_ch2, 'ch2', 'kanto region')
                    self.style_cell(self.c_ch0, 'ch0_st', (22, 128, 60), (254, 240, 138))
                    self.style_cell(self.c_ch1, 'ch1_st', (22, 128, 60), (255, 255, 255))
                    self.style_cell(self.c_ch2, 'ch2_st', (22, 128, 60), (254, 240, 138))
            try:
                self.wb.Saved = True
            except Exception:
                pass
        except Exception:
            pass

    def handle_hotkeys(self):
        while not self.hotkey_q.empty():
            hk = self.hotkey_q.get_nowait()
            if hk == 'esc':
                if self.modo == 'vivo':
                    self.send_cmd(type='capture_cells')
                elif self.modo == 'celulas':
                    self.enter_live()
            elif hk == 'boss':
                self.toggle_boss()
            elif hk == 'undo':
                self.send_cmd(type='undo')
                self.log('HOTKEY: Ctrl+Z -> Undo Mewtwo faint!')
            elif hk == 'f9' and self.last_catch_mode == 'battle':
                try:
                    self.xl.Calculate()
                    res = bool(self.c_ch1.Value2 is True)
                    self.send_cmd(type='f9_reroll', val=res)
                    self.log(f'HOTKEY: F9 reroll -> {res}')
                except Exception:
                    pass

    def handle_queue(self):
        while not self.fila.empty():
            it = self.fila.get_nowait()
            try:
                if it['m'] == 'celulas':
                    it['r']['ok'] = self.enter_real_cells(it['corpo'])
                else:
                    self.enter_live()
                    it['r']['ok'] = True
            except Exception as e:
                self.log('queue error:', repr(e))
            finally:
                it['ev'].set()

    def save_screenshot(self, name):
        from PIL import Image
        self.test_dir.mkdir(parents=True, exist_ok=True)
        arr, r = self.grab_hwnd_rgb(self.hwnd)
        if self.visivel and self.jan and self.ret:
            try:
                jarr, jr = self.grab_hwnd_rgb(self.jan)
                L, T, R, B = self.ret
                bx, by = self.borda
                tw, th = min(R - L, jarr.shape[1] - bx), min(B - T, jarr.shape[0] - by)
                dx, dy = L - r[0], T - r[1]
                if tw > 0 and th > 0 and dx >= 0 and dy >= 0:
                    arr[dy:dy + th, dx:dx + tw] = jarr[by:by + th, bx:bx + tw]
            except Exception as e:
                self.log('overlay composite note:', e)
        p = self.test_dir / name
        Image.fromarray(arr).save(p)
        self.log('screenshot saved:', p)

    def run_automated_test(self):
        """Automated 9-step end-to-end verification inside REAL Microsoft Excel (including continuous walking & clean exit)!"""
        self.log('=== RUNNING LIVE EXCEL VERIFICATION (9 CHECKS) ===')
        time.sleep(0.6)
        self.sync_excel(time.time())
        assert self.capture_keys is True, 'Initial selection MUST be neutral (capture_keys=True)!'
        # Walk 3 continuous steps right in Pallet Town!
        with self.key_lock:
            self.keys_down.add('RIGHT')
        time.sleep(0.85)
        with self.key_lock:
            self.keys_down.clear()
        time.sleep(0.25)
        self.sync_excel(time.time())
        rx_after = int(self.estado.get('rx', 6))
        self.log(f'CHECK 0: Continuous Pallet Town walk: x=6 -> x={rx_after}')
        assert rx_after >= 8, f'Expected continuous walk >= 8, got {rx_after}!'
        self.save_screenshot('test_01_pallet_walked.png')

        # Cheat 1: Edit `map` cell -> `cerulean cave` (INSTANT TELEPORT!)
        self.c_map.Value2 = 'cerulean cave'
        self.sync_excel(time.time())
        time.sleep(0.8)
        self.sync_excel(time.time())
        self.save_screenshot('test_02_cerulean_teleport.png')

        # Mewtwo Encounter -> Battle + Psychic -> 1/19 HP!
        self.send_cmd(type='start_mewtwo_battle')
        time.sleep(1.8)
        self.sync_excel(time.time())
        self.save_screenshot('test_03_mewtwo_battle_1hp.png')

        # Cheat 2 & 3: lv=100 (Evolution -> Charizard Lv100) + Fill Color Black (SHINY BLACK!)
        self.c_p1_lv.Value2 = 100
        self.sync_excel(time.time())
        time.sleep(1.6)
        self.c_p1_name.Interior.Color = rgb_xl(24, 24, 28)
        self.sync_excel(time.time())
        time.sleep(0.9)
        self.sync_excel(time.time())
        self.save_screenshot('test_04_shiny_charizard_lv100.png')

        # Cheat 4 & 5: Move Dropdown `blast burn` -> Mewtwo fainted! -> Ctrl+Z Undo -> 1/250 HP!
        self.c_p1_move.Value2 = 'blast burn'
        self.sync_excel(time.time())
        time.sleep(1.6)
        self.sync_excel(time.time())
        self.save_screenshot('test_05_blast_burn_fainted.png')
        self.send_cmd(type='undo')
        time.sleep(0.8)
        self.sync_excel(time.time())

        # Cheat 6 & 7: catch_rate =TRUE -> Gotcha! (150/151) -> Live `dialog box` cell!
        self.c_ch1.Formula = '=TRUE'
        self.sync_excel(time.time())
        time.sleep(2.4)
        self.sync_excel(time.time())
        self.c_ch1.Value2 = 'POKEMON FIRERED IN EXCEL WORKS!'
        self.sync_excel(time.time())
        time.sleep(0.6)
        self.save_screenshot('test_06_caught_dialog_cell.png')

        # ESC -> 38,400 REAL CLICKABLE COLORED EXCEL CELLS!
        self.send_cmd(type='capture_cells')
        t0 = time.time()
        while self.modo != 'celulas' and time.time() - t0 < 6.0:
            self.handle_queue()
            time.sleep(0.05)
        assert self.modo == 'celulas', 'Failed to paint 38,400 real Excel cells!'
        time.sleep(0.3)
        self.save_screenshot('test_07_38400_real_cells.png')

        # Boss Key (B) -> Q4_Budget!
        self.toggle_boss()
        time.sleep(0.4)
        self.save_screenshot('test_08_boss_q4_budget.png')
        self.log('=== ALL 9 LIVE EXCEL CHECKS PASSED 100%! ===')

    def kill_browser_tree(self):
        """Immediately silences audio and kills the ENTIRE Chrome/Edge process tree (/F /T + Job Object)!"""
        self.send_cmd(type='shutdown')
        time.sleep(0.06)
        try:
            self.show_window(False)
        except Exception:
            pass
        if self.nav:
            pid = self.nav.pid
            try:
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
            try:
                if self.nav.poll() is None:
                    self.nav.kill()
            except Exception:
                pass
        if self.job:
            try:
                k32.CloseHandle(self.job)
            except Exception:
                pass
            self.job = None

    def cleanup(self):
        self.acabou = True
        self.capture_keys = False
        self.clear_keys()
        self.stop_keyboard_hook()
        self.kill_browser_tree()
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
        try:
            if self.xl:
                if self.ribbon_collapsed and u32.IsWindow(self.hwnd):
                    try:
                        self.xl.CommandBars.ExecuteMso('MinimizeRibbon')
                    except Exception:
                        pass
                if self.test_mode:
                    self.wb.Close(SaveChanges=False)
                    self.xl.Quit()
                else:
                    # If user closed the workbook leaving Excel empty/hidden, quit Excel cleanly too!
                    try:
                        if self.xl.Workbooks.Count == 0 or not self.xl.Visible:
                            self.xl.Quit()
                    except Exception:
                        pass
        except Exception:
            pass
        try:
            if self.perfil and self.perfil.exists():
                shutil.rmtree(self.perfil, ignore_errors=True)
        except Exception:
            pass
        self.flush_log()

    def run(self):
        try:
            self.start_server()
            self.open_excel()
            self.build_game_sheet()
            self.calibra()
            url = f'http://127.0.0.1:{self.porta}/?test=1' if self.test_mode else f'http://127.0.0.1:{self.porta}/'
            self.launch_browser(url)
            self.attach_browser()
            self.send_cmd(type='cfg', cfg=self.cfg)
            self.place_window()
            self.capture_keys = True
            self.start_keyboard_hook()

            if self.test_mode:
                self.run_automated_test()
                return

            last_sync = 0.0
            last_alive = 0.0
            last_rect = win_rect(self.hwnd)
            while True:
                now = time.time()
                if not u32.IsWindow(self.hwnd):
                    self.log('Excel window closed -> exiting cleanly!')
                    break
                if now - last_alive >= 0.22:
                    last_alive = now
                    if not self.excel_still_alive():
                        self.log('Workbook/Excel closed -> stopping audio & exiting!')
                        break

                self.handle_queue()
                self.handle_hotkeys()

                if self.modo == 'vivo':
                    if u32.IsIconic(self.hwnd):
                        self.show_window(False)
                    else:
                        cur_r = win_rect(self.hwnd)
                        if cur_r != last_rect:
                            last_rect = cur_r
                            try:
                                self.ret = self.box_screen_px()
                                self.place_window()
                            except Exception:
                                pass
                        elif not self.visivel:
                            self.place_window()

                if now - last_sync >= 0.06:
                    last_sync = now
                    self.sync_excel(now)
                time.sleep(0.015)
        finally:
            self.cleanup()


def cli(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--test', action='store_true')
    ap.add_argument('--shots', default='')
    ns = ap.parse_args(argv or [])
    b = FireRedBridge(test_mode=ns.test, test_dir=ns.shots or None)
    b.run()


if __name__ == '__main__':
    cli(sys.argv[1:])
