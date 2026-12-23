"""Neba Remote Control - Branded Desktop Server App with Internet Tunnel & Tray."""

from __future__ import annotations

import io
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox
import urllib.request
import webbrowser
from pathlib import Path

# PyInstaller --noconsole sets stdout/stderr to None, which breaks uvicorn logging
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

from PIL import Image, ImageTk
import uvicorn

try:
    import pystray
except Exception:
    pystray = None

import server as neba_server

if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    DATA_DIR = Path(sys.executable).resolve().parent
else:
    RESOURCE_DIR = Path(__file__).resolve().parent
    DATA_DIR = RESOURCE_DIR

LOGO_PATH = RESOURCE_DIR / "assets" / "logo.png"
ICON_PATH = RESOURCE_DIR / "assets" / "neba.ico"
CLOUDFLARED_PATH = DATA_DIR / "cloudflared.exe"
CLOUDFLARED_URL = (
    "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
)
PORT = int(os.environ.get("PORT", "8000"))
URL_REGEX = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")


class NebaServerDesktopApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Neba Remote Server")
        self.root.geometry("560x520")
        self.root.resizable(False, False)
        self.root.configure(bg="#0f172a")

        if ICON_PATH.exists():
            try:
                self.root.iconbitmap(str(ICON_PATH))
            except Exception:
                pass

        self.uvicorn_server: uvicorn.Server | None = None
        self.server_thread: threading.Thread | None = None
        self.tunnel_proc: subprocess.Popen | None = None
        self.tray_icon = None
        self.exiting = False

        self.status_var = tk.StringVar(value="Starting local server...")
        self.local_url_var = tk.StringVar(value=f"http://127.0.0.1:{PORT}")
        self.public_https_var = tk.StringVar(value="Not started — click Go Online")
        self.public_wss_var = tk.StringVar(value="—")
        self.clients_var = tk.StringVar(value="Connected Customers: 0")

        self._build_ui()
        self._start_tray()
        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

        # Auto-start server immediately
        self.root.after(200, self.start_server)
        self.root.after(1500, self._poll_clients)

    def _build_ui(self) -> None:
        bg = "#0f172a"
        card = "#1e293b"
        text = "#f8fafc"
        muted = "#94a3b8"
        accent = "#38bdf8"

        header = tk.Frame(self.root, bg=bg)
        header.pack(fill="x", padx=24, pady=(20, 10))

        if LOGO_PATH.exists():
            try:
                img = Image.open(LOGO_PATH).resize((64, 64), Image.Resampling.LANCZOS)
                self._logo_img = ImageTk.PhotoImage(img)
                tk.Label(header, image=self._logo_img, bg=bg).pack(side="left", padx=(0, 14))
            except Exception:
                pass

        title_box = tk.Frame(header, bg=bg)
        title_box.pack(side="left", fill="x", expand=True)
        tk.Label(title_box, text="Neba Remote Server", font=("Segoe UI", 17, "bold"), fg=accent, bg=bg).pack(anchor="w")
        tk.Label(title_box, text="Eng Nabil - Support Tech • +2519 21 65 18 27", font=("Segoe UI", 9), fg=muted, bg=bg).pack(anchor="w")

        # Status bar
        status_card = tk.Frame(self.root, bg=card, highlightthickness=1, highlightbackground="#334155")
        status_card.pack(fill="x", padx=24, pady=8)

        status_row = tk.Frame(status_card, bg=card)
        status_row.pack(fill="x", padx=16, pady=12)

        self.dot_canvas = tk.Canvas(status_row, width=16, height=16, bg=card, highlightthickness=0)
        self.dot_canvas.pack(side="left", padx=(0, 8))
        self.dot_id = self.dot_canvas.create_oval(2, 2, 14, 14, fill="#f59e0b", outline="")

        tk.Label(status_row, textvariable=self.status_var, font=("Segoe UI", 10, "bold"), fg=text, bg=card).pack(side="left")
        tk.Label(status_row, textvariable=self.clients_var, font=("Segoe UI", 9, "bold"), fg="#22c55e", bg=card).pack(side="right")

        # URLs card
        urls_card = tk.Frame(self.root, bg=card, highlightthickness=1, highlightbackground="#334155")
        urls_card.pack(fill="x", padx=24, pady=8)

        self._url_row(urls_card, "Local Dashboard:", self.local_url_var, "#f8fafc", lambda: self._copy(self.local_url_var.get()))
        self._url_row(urls_card, "Internet Dashboard (HTTPS):", self.public_https_var, "#38bdf8", lambda: self._copy(self.public_https_var.get()))
        self._url_row(urls_card, "Customer Agent URL (WSS):", self.public_wss_var, "#fbbf24", lambda: self._copy(self.public_wss_var.get()))

        # Buttons
        btn_row1 = tk.Frame(self.root, bg=bg)
        btn_row1.pack(fill="x", padx=24, pady=(14, 6))

        self.online_btn = tk.Button(
            btn_row1,
            text="Go Online (Internet Tunnel)",
            command=self.toggle_tunnel,
            bg="#22c55e",
            fg="#0f172a",
            activebackground="#16a34a",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            pady=10,
            cursor="hand2",
        )
        self.online_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))

        tk.Button(
            btn_row1,
            text="Open Dashboard",
            command=self.open_dashboard,
            bg=accent,
            fg="#0f172a",
            activebackground="#0ea5e9",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            pady=10,
            cursor="hand2",
        ).pack(side="right", expand=True, fill="x", padx=(6, 0))

        btn_row2 = tk.Frame(self.root, bg=bg)
        btn_row2.pack(fill="x", padx=24, pady=6)

        tk.Button(
            btn_row2,
            text="Minimize to Tray",
            command=self.hide_to_tray,
            bg="#334155",
            fg=text,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=8,
            cursor="hand2",
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))

        tk.Button(
            btn_row2,
            text="Quit Server",
            command=self.quit_app,
            bg="#ef4444",
            fg="#ffffff",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=8,
            cursor="hand2",
        ).pack(side="right", expand=True, fill="x", padx=(6, 0))

        tk.Label(
            self.root,
            text="Tip: Click 'Go Online' for a FREE encrypted internet link that works worldwide.",
            font=("Segoe UI", 8),
            fg=muted,
            bg=bg,
        ).pack(pady=(12, 6))

    def _url_row(self, parent, label: str, var: tk.StringVar, color: str, copy_cmd) -> None:
        frame = tk.Frame(parent, bg="#1e293b")
        frame.pack(fill="x", padx=16, pady=7)
        tk.Label(frame, text=label, font=("Segoe UI", 8, "bold"), fg="#94a3b8", bg="#1e293b").pack(anchor="w")
        inner = tk.Frame(frame, bg="#1e293b")
        inner.pack(fill="x", pady=(2, 0))
        tk.Label(inner, textvariable=var, font=("Consolas", 9, "bold"), fg=color, bg="#1e293b", anchor="w").pack(side="left", fill="x", expand=True)
        tk.Button(
            inner,
            text="Copy",
            command=copy_cmd,
            bg="#334155",
            fg="#f8fafc",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=2,
            cursor="hand2",
        ).pack(side="right")

    def _copy(self, value: str) -> None:
        if not value or value.startswith("—") or value.startswith("Not started"):
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.root.update()
        self.status_var.set("Copied to clipboard!")

    def _set_status(self, text: str, color: str = "#22c55e") -> None:
        self.root.after(0, lambda: (self.status_var.set(text), self.dot_canvas.itemconfig(self.dot_id, fill=color)))

    def _poll_clients(self) -> None:
        if self.exiting:
            return
        count = len(neba_server.agent_connections)
        self.clients_var.set(f"Connected Customers: {count}")
        self.root.after(2000, self._poll_clients)

    def start_server(self) -> None:
        if self.server_thread and self.server_thread.is_alive():
            return
        config = uvicorn.Config(
            neba_server.app,
            host="0.0.0.0",
            port=PORT,
            log_config=None,
            access_log=False,
        )
        self.uvicorn_server = uvicorn.Server(config)
        # Uvicorn signal handlers fail outside the main thread on Windows
        self.uvicorn_server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

        def run() -> None:
            try:
                self.uvicorn_server.run()
            except Exception as exc:
                self._set_status(f"Server Error: {str(exc)[:45]}", "#ef4444")

        self.server_thread = threading.Thread(target=run, daemon=True)
        self.server_thread.start()
        self.root.after(400, self._check_server_started)

    def _check_server_started(self) -> None:
        if self.exiting:
            return
        if self.uvicorn_server and getattr(self.uvicorn_server, "started", False):
            self._set_status(f"Local Server Online (port {PORT})", "#22c55e")
        elif self.server_thread and self.server_thread.is_alive():
            self.root.after(400, self._check_server_started)

    def open_dashboard(self) -> None:
        pub = self.public_https_var.get()
        if pub.startswith("https://"):
            webbrowser.open(pub)
        else:
            webbrowser.open(f"http://127.0.0.1:{PORT}")

    def toggle_tunnel(self) -> None:
        if self.tunnel_proc and self.tunnel_proc.poll() is None:
            self.stop_tunnel()
            return
        self.online_btn.config(state="disabled", text="Connecting...")
        threading.Thread(target=self._start_tunnel_thread, daemon=True).start()

    def _start_tunnel_thread(self) -> None:
        try:
            if not CLOUDFLARED_PATH.exists():
                self._set_status("Downloading Cloudflare Tunnel...", "#f59e0b")
                urllib.request.urlretrieve(CLOUDFLARED_URL, str(CLOUDFLARED_PATH))

            self._set_status("Opening global HTTPS / WSS tunnel...", "#f59e0b")
            creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
            self.tunnel_proc = subprocess.Popen(
                [str(CLOUDFLARED_PATH), "tunnel", "--url", f"http://127.0.0.1:{PORT}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                creationflags=creationflags,
            )

            found_url = None
            assert self.tunnel_proc.stdout is not None
            for line in self.tunnel_proc.stdout:
                if self.exiting:
                    break
                match = URL_REGEX.search(line)
                if match and not found_url:
                    found_url = match.group(0)
                    wss_url = found_url.replace("https://", "wss://")
                    self.root.after(0, lambda u=found_url, w=wss_url: (
                        self.public_https_var.set(u),
                        self.public_wss_var.set(w),
                        self.online_btn.config(state="normal", text="Stop Internet Tunnel", bg="#ef4444", fg="#ffffff"),
                    ))
                    self._set_status("ONLINE WORLDWIDE (HTTPS / WSS)", "#22c55e")
        except Exception as exc:
            self._set_status(f"Tunnel Error: {str(exc)[:40]}", "#ef4444")
            self.root.after(0, lambda: self.online_btn.config(state="normal", text="Go Online (Internet Tunnel)", bg="#22c55e", fg="#0f172a"))

    def stop_tunnel(self) -> None:
        if self.tunnel_proc and self.tunnel_proc.poll() is None:
            try:
                self.tunnel_proc.terminate()
            except Exception:
                pass
        self.tunnel_proc = None
        self.public_https_var.set("Not started — click Go Online")
        self.public_wss_var.set("—")
        self.online_btn.config(state="normal", text="Go Online (Internet Tunnel)", bg="#22c55e", fg="#0f172a")
        self._set_status(f"Local Server Online (port {PORT})", "#22c55e")

    def _start_tray(self) -> None:
        if pystray is None or not LOGO_PATH.exists():
            return
        try:
            image = Image.open(LOGO_PATH).resize((64, 64), Image.Resampling.LANCZOS)
            menu = pystray.Menu(
                pystray.MenuItem("Open Neba Server", lambda: self.root.after(0, self.show_from_tray), default=True),
                pystray.MenuItem("Open Dashboard", lambda: self.root.after(0, self.open_dashboard)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit Server", lambda: self.root.after(0, self.quit_app)),
            )
            self.tray_icon = pystray.Icon("NebaRemoteServer", image, "Neba Remote Server", menu)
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
        self.exiting = True
        self.stop_tunnel()
        if self.uvicorn_server is not None:
            self.uvicorn_server.should_exit = True
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    NebaServerDesktopApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
