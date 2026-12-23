"""Neba Remote Control - AnyDesk-Style Windows GUI Agent with System Tray."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import io
import json
import os
import platform
import random
import socket
import sys
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
import urllib.parse
import webbrowser
from pathlib import Path

import mss
import numpy as np
from PIL import Image, ImageTk
from pynput.keyboard import Controller as KeyboardController
from pynput.keyboard import Key
from pynput.mouse import Button
from pynput.mouse import Controller as MouseController
import websockets

try:
    import sounddevice as sd
except Exception:
    sd = None

try:
    import pystray
except Exception:
    pystray = None

if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    RESOURCE_DIR = Path(__file__).resolve().parent

APP_DATA = Path(os.environ.get("APPDATA", Path.home())) / "NebaRemoteControl"
APP_DATA.mkdir(parents=True, exist_ok=True)
DEVICE_ID_FILE = APP_DATA / "device_id.txt"
RECENT_FILE = APP_DATA / "recent.json"
SETTINGS_FILE = APP_DATA / "settings.json"

LOGO_PATH = RESOURCE_DIR / "assets" / "logo.png"
ICON_PATH = RESOURCE_DIR / "assets" / "neba.ico"
DEFAULT_SERVER = os.environ.get(
    "NEBA_SERVER_URL",
    "wss://remote.smarttechcoop.com",
)
# Salted PBKDF2-SHA256 hash of Admin Settings Unlock PIN (no plaintext stored)
ADMIN_PIN_SALT = "ba222fb17f1c5752ba326a0d0653409e"
ADMIN_PIN_HASH = "cd7d6e67c4a8f5d70bd3872fa65e39623d7371b8775ea604f837d2783fa453df"


def verify_admin_pin(pin: str) -> bool:
    derived = hashlib.pbkdf2_hmac(
        "sha256", pin.encode("utf-8"), ADMIN_PIN_SALT.encode("utf-8"), 100_000
    ).hex()
    return hmac.compare_digest(derived, ADMIN_PIN_HASH)


def load_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            url = str(data.get("server_url", "")).strip()
            # Ignore stale localhost URLs from old tests
            if url and "127.0.0.1" not in url and "localhost" not in url:
                return data
        except Exception:
            pass
    return {"server_url": DEFAULT_SERVER, "voice": True}
SUPPORT_NAME = "Eng Nabil - Support Tech"
SUPPORT_ORG = "Smart Tech Cooperative"
SUPPORT_WEBSITE = "https://smarttechcoop.com"
SUPPORT_PHONE = "+2519 21 65 18 27"

AUDIO_SAMPLE_RATE = 16000
AUDIO_CHANNELS = 1
AUDIO_BLOCKSIZE = 1024

SPECIAL_KEYS = {
    "Enter": Key.enter,
    "Backspace": Key.backspace,
    "Tab": Key.tab,
    "Escape": Key.esc,
    " ": Key.space,
    "ArrowUp": Key.up,
    "ArrowDown": Key.down,
    "ArrowLeft": Key.left,
    "ArrowRight": Key.right,
    "Delete": Key.delete,
    "Home": Key.home,
    "End": Key.end,
    "PageUp": Key.page_up,
    "PageDown": Key.page_down,
    "Shift": Key.shift,
    "Control": Key.ctrl,
    "Alt": Key.alt,
    "Meta": Key.cmd,
}

BUTTON_MAP = {0: Button.left, 1: Button.middle, 2: Button.right}


def load_or_create_device_id() -> str:
    if DEVICE_ID_FILE.exists():
        raw = "".join(ch for ch in DEVICE_ID_FILE.read_text(encoding="utf-8") if ch.isdigit())
        if len(raw) == 9:
            return raw
    new_id = f"{random.randint(100, 999)}{random.randint(100, 999)}{random.randint(100, 999)}"
    DEVICE_ID_FILE.write_text(new_id, encoding="utf-8")
    return new_id


def format_id(raw_id: str) -> str:
    digits = "".join(ch for ch in raw_id if ch.isdigit())
    if len(digits) == 9:
        return f"{digits[:3]} {digits[3:6]} {digits[6:]}"
    return raw_id


def save_settings(data: dict) -> None:
    SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_recent() -> list[str]:
    if RECENT_FILE.exists():
        try:
            return json.loads(RECENT_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def save_recent(items: list[str]) -> None:
    RECENT_FILE.write_text(json.dumps(items[:10], indent=2), encoding="utf-8")


class NebaRemoteProApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Neba Remote Control")
        self.root.geometry("760x500")
        self.root.minsize(680, 440)
        self.root.configure(bg="#f8fafc")

        if ICON_PATH.exists():
            try:
                self.root.iconbitmap(str(ICON_PATH))
            except Exception:
                pass

        self.device_id = load_or_create_device_id()
        self.settings = load_settings()
        self.recent = load_recent()

        self.server_var = tk.StringVar(value=self.settings.get("server_url", DEFAULT_SERVER))
        self.voice_var = tk.BooleanVar(value=bool(self.settings.get("voice", True)))
        self.remote_addr_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready • Auto-connecting...")
        self.voice_status_var = tk.StringVar(value="Voice: Standby")

        self.stop_event = threading.Event()
        self.exit_event = threading.Event()
        self.worker_thread: threading.Thread | None = None
        self.tray_icon = None

        self._build_ui()
        self._start_tray()
        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

        # Auto-start agent connection with auto-reconnect
        self.root.after(300, self.start_agent)

    def _build_ui(self) -> None:
        # Top AnyDesk-style address bar
        topbar = tk.Frame(self.root, bg="#ffffff", height=54, highlightthickness=1, highlightbackground="#e2e8f0")
        topbar.pack(fill="x", side="top")

        self.dot_canvas = tk.Canvas(topbar, width=18, height=18, bg="#ffffff", highlightthickness=0)
        self.dot_canvas.pack(side="left", padx=(14, 6), pady=14)
        self.dot_id = self.dot_canvas.create_oval(3, 3, 15, 15, fill="#f59e0b", outline="")

        tk.Label(topbar, text="Neba", font=("Segoe UI", 12, "bold"), fg="#0284c7", bg="#ffffff").pack(side="left", padx=(0, 12))

        self.addr_entry = tk.Entry(
            topbar,
            textvariable=self.remote_addr_var,
            font=("Segoe UI", 11),
            bg="#f1f5f9",
            fg="#0f172a",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#cbd5e1",
        )
        self.addr_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8), pady=10)
        self.addr_entry.insert(0, "Enter Remote Address (e.g. 123 456 789)")
        self.addr_entry.bind("<FocusIn>", self._clear_placeholder)
        self.addr_entry.bind("<Return>", lambda _: self.connect_remote())

        tk.Button(
            topbar,
            text="Connect",
            command=self.connect_remote,
            bg="#0284c7",
            fg="#ffffff",
            activebackground="#0369a1",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=16,
            pady=6,
            cursor="hand2",
        ).pack(side="right", padx=(0, 14), pady=10)

        # Main "Your Address" hero section (AnyDesk style)
        hero = tk.Frame(self.root, bg="#ffffff", highlightthickness=1, highlightbackground="#e2e8f0")
        hero.pack(fill="x", padx=20, pady=(16, 10))

        left = tk.Frame(hero, bg="#ffffff")
        left.pack(side="left", padx=20, pady=18)

        if LOGO_PATH.exists():
            try:
                img = Image.open(LOGO_PATH).resize((76, 76), Image.Resampling.LANCZOS)
                self._logo_img = ImageTk.PhotoImage(img)
                tk.Label(left, image=self._logo_img, bg="#ffffff").pack(side="left", padx=(0, 16))
            except Exception:
                pass

        info = tk.Frame(left, bg="#ffffff")
        info.pack(side="left")
        tk.Label(info, text="Your Address", font=("Segoe UI", 11), fg="#475569", bg="#ffffff").pack(anchor="w")
        tk.Label(
            info,
            text=format_id(self.device_id),
            font=("Segoe UI", 28, "bold"),
            fg="#dc2626",
            bg="#ffffff",
        ).pack(anchor="w")
        tk.Label(
            info,
            text=f"{socket.gethostname()} • {SUPPORT_NAME}",
            font=("Segoe UI", 9),
            fg="#0284c7",
            bg="#ffffff",
        ).pack(anchor="w")

        right = tk.Frame(hero, bg="#ffffff")
        right.pack(side="right", padx=20, pady=18)

        tk.Button(
            right,
            text="Copy Address",
            command=self.copy_address,
            bg="#f1f5f9",
            fg="#0f172a",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=7,
            cursor="hand2",
        ).pack(fill="x", pady=(0, 6))

        tk.Button(
            right,
            text="Invite / Share",
            command=self.copy_invite,
            bg="#fef2f2",
            fg="#dc2626",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=7,
            highlightthickness=1,
            highlightbackground="#fecaca",
            cursor="hand2",
        ).pack(fill="x")

        # Tabs area
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background="#f8fafc", borderwidth=0)
        style.configure("TNotebook.Tab", font=("Segoe UI", 10, "bold"), padding=(16, 8))

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=20, pady=(4, 8))

        # Tab 1: Recent Sessions
        recent_tab = tk.Frame(notebook, bg="#ffffff")
        notebook.add(recent_tab, text="Recent Sessions")
        self.recent_listbox = tk.Listbox(
            recent_tab,
            font=("Consolas", 11),
            bd=0,
            highlightthickness=0,
            selectbackground="#e0f2fe",
            selectforeground="#0369a1",
        )
        self.recent_listbox.pack(fill="both", expand=True, padx=14, pady=14)
        self.recent_listbox.bind("<Double-Button-1>", self._connect_selected_recent)
        self._refresh_recent_ui()

        # Tab 2: Settings (Server URL hidden behind Admin PIN)
        settings_tab = tk.Frame(notebook, bg="#ffffff")
        notebook.add(settings_tab, text="Settings")
        s_inner = tk.Frame(settings_tab, bg="#ffffff")
        s_inner.pack(fill="x", padx=20, pady=20)
        tk.Label(
            s_inner,
            text="🔒 Encrypted Connection Active (TLS / WSS)",
            font=("Segoe UI", 10, "bold"),
            fg="#15803d",
            bg="#ffffff",
        ).pack(anchor="w", pady=(0, 10))
        tk.Checkbutton(
            s_inner,
            text="Enable Two-Way Voice Chat",
            variable=self.voice_var,
            bg="#ffffff",
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(0, 12))

        self.admin_frame = tk.Frame(s_inner, bg="#f8fafc", highlightthickness=1, highlightbackground="#e2e8f0")
        tk.Label(
            self.admin_frame,
            text="Admin Only — Support Server URL (Encrypted WSS)",
            font=("Segoe UI", 9, "bold"),
            fg="#334155",
            bg="#f8fafc",
        ).pack(anchor="w", padx=12, pady=(10, 0))
        tk.Entry(
            self.admin_frame,
            textvariable=self.server_var,
            font=("Segoe UI", 10),
            bg="#ffffff",
            relief="flat",
            show="*",
            highlightthickness=1,
            highlightbackground="#cbd5e1",
        ).pack(fill="x", ipady=6, padx=12, pady=(4, 10))
        tk.Button(
            self.admin_frame,
            text="Save & Reconnect",
            command=self.save_and_reconnect,
            bg="#0284c7",
            fg="#ffffff",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=16,
            pady=6,
            cursor="hand2",
        ).pack(anchor="w", padx=12, pady=(0, 10))

        self.admin_unlock_btn = tk.Button(
            s_inner,
            text="Admin Unlock Settings",
            command=self._unlock_admin_settings,
            bg="#f1f5f9",
            fg="#334155",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=6,
            cursor="hand2",
        )
        self.admin_unlock_btn.pack(anchor="w")

        # Tab 3: Support Contact
        support_tab = tk.Frame(notebook, bg="#ffffff")
        notebook.add(support_tab, text="Support Contact")
        sup_inner = tk.Frame(support_tab, bg="#ffffff")
        sup_inner.pack(expand=True)
        tk.Label(sup_inner, text="Need Remote Help?", font=("Segoe UI", 14, "bold"), fg="#0f172a", bg="#ffffff").pack(pady=(0, 4))
        tk.Label(sup_inner, text=SUPPORT_ORG, font=("Segoe UI", 11, "bold"), fg="#0f172a", bg="#ffffff").pack()
        tk.Label(sup_inner, text=SUPPORT_NAME, font=("Segoe UI", 12, "bold"), fg="#0284c7", bg="#ffffff").pack()
        tk.Label(sup_inner, text=f"Call: {SUPPORT_PHONE}", font=("Segoe UI", 15, "bold"), fg="#dc2626", bg="#ffffff").pack(pady=(4, 4))
        site_btn = tk.Label(sup_inner, text=SUPPORT_WEBSITE, font=("Segoe UI", 9, "underline"), fg="#0284c7", bg="#ffffff", cursor="hand2")
        site_btn.pack(pady=(0, 8))
        site_btn.bind("<Button-1>", lambda _e: webbrowser.open(SUPPORT_WEBSITE))
        tk.Label(sup_inner, text="Share your 9-digit Address above to start a support session.", font=("Segoe UI", 9), fg="#64748b", bg="#ffffff").pack()

        # Footer status bar
        footer = tk.Frame(self.root, bg="#e2e8f0", height=28)
        footer.pack(fill="x", side="bottom")
        tk.Label(footer, textvariable=self.status_var, font=("Segoe UI", 8, "bold"), fg="#1e293b", bg="#e2e8f0").pack(side="left", padx=12, pady=4)
        tk.Label(footer, textvariable=self.voice_status_var, font=("Segoe UI", 8), fg="#475569", bg="#e2e8f0").pack(side="right", padx=12, pady=4)

    def _clear_placeholder(self, _event) -> None:
        if "Enter Remote Address" in self.remote_addr_var.get():
            self.remote_addr_var.set("")

    def _refresh_recent_ui(self) -> None:
        self.recent_listbox.delete(0, tk.END)
        if not self.recent:
            self.recent_listbox.insert(tk.END, "  No recent sessions yet.")
            return
        for item in self.recent:
            self.recent_listbox.insert(tk.END, f"  {format_id(item)}")

    def _connect_selected_recent(self, _event) -> None:
        sel = self.recent_listbox.curselection()
        if not sel or not self.recent:
            return
        self.remote_addr_var.set(self.recent[sel[0]])
        self.connect_remote()

    def connect_remote(self) -> None:
        raw = self.remote_addr_var.get().strip()
        if not raw or "Enter Remote Address" in raw:
            return
        digits = "".join(ch for ch in raw if ch.isdigit())
        if not digits:
            messagebox.showwarning("Invalid Address", "Please enter a valid remote address number.")
            return
        if digits in self.recent:
            self.recent.remove(digits)
        self.recent.insert(0, digits)
        save_recent(self.recent)
        self._refresh_recent_ui()

        http_base = self.server_var.get().strip().rstrip("/")
        http_base = http_base.replace("wss://", "https://").replace("ws://", "http://")
        webbrowser.open(http_base)

    def copy_address(self) -> None:
        formatted = format_id(self.device_id)
        self.root.clipboard_clear()
        self.root.clipboard_append(formatted)
        self.root.update()
        self.status_var.set(f"Copied: {formatted}")

    def copy_invite(self) -> None:
        msg = f"Connect to my PC on Neba Remote Control\nAddress: {format_id(self.device_id)}\nSupport: {SUPPORT_NAME} ({SUPPORT_PHONE})"
        self.root.clipboard_clear()
        self.root.clipboard_append(msg)
        self.root.update()
        self.status_var.set("Invitation copied to clipboard!")

    def _unlock_admin_settings(self) -> None:
        pin = simpledialog.askstring("Admin Access", "Enter Admin PIN:", show="*", parent=self.root)
        if not pin:
            return
        if not verify_admin_pin(pin):
            messagebox.showerror("Access Denied", "Incorrect Admin PIN.")
            return
        self.admin_unlock_btn.pack_forget()
        self.admin_frame.pack(fill="x", pady=(6, 0))

    def save_and_reconnect(self) -> None:
        url = self.server_var.get().strip().rstrip("/")
        if url.startswith("https://"):
            url = "wss://" + url[len("https://"):]
        elif url.startswith("http://"):
            url = "ws://" + url[len("http://"):]
        if not (url.startswith("ws://") or url.startswith("wss://")):
            messagebox.showerror(
                "Invalid URL",
                "Paste your server URL (e.g. https://xxxx.trycloudflare.com or wss://xxxx.trycloudflare.com)",
            )
            return
        self.server_var.set(url)
        self.settings = {"server_url": url, "voice": bool(self.voice_var.get())}
        save_settings(self.settings)
        self._set_status("Reconnecting with new server URL...", "#f59e0b")
        self.stop_event.set()
        self.root.after(200, self._wait_and_restart)

    def _wait_and_restart(self) -> None:
        if self.worker_thread and self.worker_thread.is_alive():
            self.root.after(200, self._wait_and_restart)
            return
        self.start_agent()

    def _set_status(self, text: str, dot_color: str) -> None:
        self.root.after(0, lambda: (self.status_var.set(text), self.dot_canvas.itemconfig(self.dot_id, fill=dot_color)))

    def _set_voice_status(self, text: str) -> None:
        self.root.after(0, lambda: self.voice_status_var.set(text))

    # System tray integration
    def _start_tray(self) -> None:
        if pystray is None or not LOGO_PATH.exists():
            return
        try:
            image = Image.open(LOGO_PATH).resize((64, 64), Image.Resampling.LANCZOS)
            menu = pystray.Menu(
                pystray.MenuItem("Open Neba Remote", lambda: self.root.after(0, self.show_from_tray), default=True),
                pystray.MenuItem("Copy My Address", lambda: self.root.after(0, self.copy_address)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Exit", lambda: self.root.after(0, self.quit_app)),
            )
            self.tray_icon = pystray.Icon("NebaRemoteControl", image, f"Neba Remote ({format_id(self.device_id)})", menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception:
            self.tray_icon = None

    def hide_to_tray(self) -> None:
        if self.tray_icon is not None:
            self.root.withdraw()
        else:
            self.quit_app()

    def show_from_tray(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def quit_app(self) -> None:
        self.exit_event.set()
        self.stop_event.set()
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.root.destroy()

    def start_agent(self) -> None:
        if self.worker_thread and self.worker_thread.is_alive():
            return
        self.stop_event.clear()
        self.worker_thread = threading.Thread(target=self._run_loop, daemon=True)
        self.worker_thread.start()

    def _run_loop(self) -> None:
        while not self.exit_event.is_set() and not self.stop_event.is_set():
            server_url = self.server_var.get().strip().rstrip("/")
            if server_url.startswith("https://"):
                server_url = "wss://" + server_url[len("https://"):]
            elif server_url.startswith("http://"):
                server_url = "ws://" + server_url[len("http://"):]
            enable_voice = bool(self.voice_var.get())
            try:
                asyncio.run(self._async_agent(server_url, self.device_id, enable_voice))
            except Exception as exc:
                self._set_status(f"Offline — Reconnecting... ({str(exc)[:45]})", "#ef4444")
            if self.stop_event.is_set() or self.exit_event.is_set():
                break
            self.stop_event.wait(3)

    async def _async_agent(self, server_url: str, session_code: str, enable_voice: bool) -> None:
        mouse = MouseController()
        keyboard = KeyboardController()
        hostname = socket.gethostname() or platform.node() or "Windows-PC"

        with mss.MSS() as sct:
            monitor = sct.monitors[1]
            screen_w = monitor["width"]
            screen_h = monitor["height"]

        query = urllib.parse.urlencode({"hostname": hostname, "width": screen_w, "height": screen_h})
        ws_url = f"{server_url}/ws/agent/{session_code}?{query}"

        async def voice_loop() -> None:
            if not enable_voice or sd is None:
                self._set_voice_status("Voice: Off")
                return
            audio_ws_url = f"{server_url}/ws/audio/agent/{session_code}"
            loop = asyncio.get_running_loop()
            send_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=20)

            def mic_callback(indata, frames, time_info, status) -> None:
                try:
                    loop.call_soon_threadsafe(send_queue.put_nowait, indata.copy().tobytes())
                except Exception:
                    pass

            while not self.stop_event.is_set() and not self.exit_event.is_set():
                try:
                    async with websockets.connect(audio_ws_url, max_size=2**20) as aws:
                        self._set_voice_status("Voice: Ready (Two-Way)")
                        with sd.InputStream(
                            samplerate=AUDIO_SAMPLE_RATE,
                            channels=AUDIO_CHANNELS,
                            dtype="int16",
                            blocksize=AUDIO_BLOCKSIZE,
                            callback=mic_callback,
                        ), sd.OutputStream(
                            samplerate=AUDIO_SAMPLE_RATE,
                            channels=AUDIO_CHANNELS,
                            dtype="int16",
                            blocksize=AUDIO_BLOCKSIZE,
                        ) as out_stream:
                            async def sender() -> None:
                                while not self.stop_event.is_set() and not self.exit_event.is_set():
                                    chunk = await send_queue.get()
                                    await aws.send(chunk)

                            async def receiver() -> None:
                                async for raw in aws:
                                    if self.stop_event.is_set() or self.exit_event.is_set():
                                        break
                                    if isinstance(raw, (bytes, bytearray)):
                                        out_stream.write(np.frombuffer(raw, dtype=np.int16))

                            await asyncio.gather(sender(), receiver())
                except Exception:
                    self._set_voice_status("Voice: Reconnecting...")
                    await asyncio.sleep(3)

        self._set_status("Connecting to server...", "#f59e0b")
        async with websockets.connect(ws_url, max_size=2**23) as ws:
            self._set_status("Ready • Online (Share your address)", "#22c55e")

            async def send_frames() -> None:
                with mss.MSS() as sct:
                    monitor = sct.monitors[1]
                    while not self.stop_event.is_set() and not self.exit_event.is_set():
                        shot = sct.grab(monitor)
                        img = Image.frombytes("RGB", shot.size, shot.rgb)
                        if img.width > 1280:
                            ratio = 1280 / img.width
                            img = img.resize((1280, int(img.height * ratio)), Image.Resampling.LANCZOS)
                        buf = io.BytesIO()
                        img.save(buf, format="JPEG", quality=65, optimize=True)
                        await ws.send(buf.getvalue())
                        await asyncio.sleep(1.0 / 8)

            async def receive_events() -> None:
                async for raw in ws:
                    if self.stop_event.is_set() or self.exit_event.is_set():
                        break
                    if not isinstance(raw, str):
                        continue
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    etype = event.get("type")
                    if etype == "mouse_move":
                        mouse.position = (
                            int(float(event.get("x", 0)) * screen_w),
                            int(float(event.get("y", 0)) * screen_h),
                        )
                    elif etype == "mouse_down":
                        mouse.press(BUTTON_MAP.get(event.get("button", 0), Button.left))
                    elif etype == "mouse_up":
                        mouse.release(BUTTON_MAP.get(event.get("button", 0), Button.left))
                    elif etype == "wheel":
                        mouse.scroll(int(event.get("dx", 0)), int(event.get("dy", 0)))
                    elif etype == "key_down":
                        kn = event.get("key", "")
                        key = SPECIAL_KEYS.get(kn)
                        if key is not None:
                            keyboard.press(key)
                        elif len(kn) == 1:
                            keyboard.press(kn)
                    elif etype == "key_up":
                        kn = event.get("key", "")
                        key = SPECIAL_KEYS.get(kn)
                        if key is not None:
                            keyboard.release(key)
                        elif len(kn) == 1:
                            keyboard.release(kn)

            await asyncio.gather(send_frames(), receive_events(), voice_loop())


def main() -> None:
    root = tk.Tk()
    NebaRemoteProApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
