import base64
import json
import os
import socket
import struct
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).parent
RUNTIME = ROOT / "emulator"
PORT = 28439


def launch(iso, evidence_dir, sound=True):
    iso = Path(iso).resolve()
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    with socket.socket() as check:
        check.bind(("127.0.0.1", PORT))
    config = RUNTIME / "carbon_runtime.ini"
    config.write_text(f"""[General]
FirstRun = False
SaveNewTextures = False
AutoRun = True
RemoteDebuggerOnStartup = True
RemoteDebuggerLocal = True
RemoteISOPort = {PORT}
RemoteShareOnStartup = False
PauseOnLostFocus = False
PauseWhenMinimized = False
EnableCheats = False
EnablePlugins = False
CheckForNewVersion = False
DiscordRichPresence = False
UISound = False
ReportingHost =
WindowWidth = 480
WindowHeight = 272
[Graphics]
GraphicsBackend = OPENGL
SoftwareRenderer = True
InternalResolution = 1
FrameSkip = 0
FullScreen = False
[Sound]
Enable = {'True' if sound else 'False'}
[SystemParam]
PSPModel = 0
""", encoding="utf-8")
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                                      wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    user32.CreateDesktopW.restype = wintypes.HANDLE
    desktop = "CarbonOTCVerification_20261203"
    handle = user32.CreateDesktopW(desktop, None, None, 0, 0x1ff, None)
    if not handle:
        raise OSError(ctypes.get_last_error(), "CreateDesktopW failed")
    startup = subprocess.STARTUPINFO()
    startup.lpDesktop = "winsta0\\" + desktop
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 1
    log = (evidence_dir / "blackbox-host.log").open("wb")
    return subprocess.Popen(
        [str(RUNTIME / "PPSSPPWindows64.exe"), "--windowed",
         "--appendconfig=" + str(config), "--log=" + str(evidence_dir / "ppsspp.log"), str(iso)],
        cwd=RUNTIME, startupinfo=startup, stdout=log, stderr=log)


class Debugger:
    def __init__(self, timeout=30):
        deadline = time.time() + timeout
        last_error = None
        while time.time() < deadline:
            try:
                self.stream = socket.create_connection(("127.0.0.1", PORT), timeout=4)
                self.stream.settimeout(4)
                key = base64.b64encode(os.urandom(16)).decode()
                self.stream.sendall((f"GET /debugger HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\n"
                    "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                    f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                    "Sec-WebSocket-Protocol: debugger.ppsspp.org\r\n\r\n").encode())
                header = bytearray()
                while not header.endswith(b"\r\n\r\n"):
                    header.extend(self.exact(1))
                if b" 101 " not in header:
                    raise ConnectionError(bytes(header[:200]))
                self.stream.settimeout(25)
                self.ticket = 0
                return
            except Exception as exc:
                last_error = exc
                try:
                    self.stream.close()
                except Exception:
                    pass
                time.sleep(0.8)
        raise ConnectionError(f"PPSSPP debugger connection failed: {last_error}")

    def exact(self, count):
        data = bytearray()
        while len(data) < count:
            chunk = self.stream.recv(count - len(data))
            if not chunk:
                raise ConnectionError("Debugger socket closed")
            data.extend(chunk)
        return bytes(data)

    def send(self, payload, opcode=1):
        mask = os.urandom(4)
        size = len(payload)
        header = bytes([0x80 | opcode])
        if size < 126:
            header += bytes([0x80 | size])
        elif size < 65536:
            header += b"\xfe" + struct.pack(">H", size)
        else:
            header += b"\xff" + struct.pack(">Q", size)
        self.stream.sendall(header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def receive(self):
        payload = bytearray()
        while True:
            first, second = self.exact(2)
            size = second & 127
            if size == 126:
                size = struct.unpack(">H", self.exact(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self.exact(8))[0]
            mask = self.exact(4) if second & 128 else None
            chunk = self.exact(size)
            if mask:
                chunk = bytes(b ^ mask[i % 4] for i, b in enumerate(chunk))
            if first & 15 == 9:
                self.send(chunk, 10)
                continue
            if first & 15 == 8:
                raise ConnectionError("Debugger closed connection")
            payload.extend(chunk)
            if first & 0x80:
                return json.loads(payload)

    def request(self, event, wait=True, **params):
        self.ticket += 1
        ticket = self.ticket
        self.send(json.dumps(dict(event=event, ticket=ticket, **params)).encode())
        if not wait:
            return None
        while True:
            result = self.receive()
            if result.get("ticket") == ticket:
                if result.get("event") == "error":
                    raise RuntimeError(result)
                return result

    def press(self, button, duration=3, sleep_after=0.35):
        result = self.request("input.buttons.press", button=button, duration=duration)
        if sleep_after:
            time.sleep(sleep_after)
        return result

    def read_mem(self, address, size):
        result = self.request("memory.read", address=address, size=size)
        return base64.b64decode(result["base64"], validate=True)

    def close(self):
        self.stream.close()
