"""Neba Remote Control - Windows Customer Support Agent.

Run on the customer's Windows PC (with their explicit consent).
Press Ctrl+C in the terminal to immediately stop sharing.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import platform
import random
import socket
import sys
import urllib.parse

import mss
import numpy as np
from PIL import Image
from pynput.keyboard import Controller as KeyboardController
from pynput.keyboard import Key
from pynput.mouse import Button
from pynput.mouse import Controller as MouseController
import websockets

try:
    import sounddevice as sd
except Exception:
    sd = None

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

BUTTON_MAP = {
    0: Button.left,
    1: Button.middle,
    2: Button.right,
}


def generate_code() -> str:
    return f"{random.randint(100000, 999999)}"


async def run_audio(server_url: str, session_code: str) -> None:
    """Two-way 16kHz 16-bit mono PCM voice chat over WebSocket."""
    if sd is None:
        print("[VOICE] Audio module unavailable; continuing without voice.")
        return

    audio_ws_url = f"{server_url.rstrip('/')}/ws/audio/agent/{session_code}"
    loop = asyncio.get_running_loop()
    send_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=20)

    def mic_callback(indata, frames, time_info, status) -> None:
        pcm_bytes = indata.copy().tobytes()
        try:
            loop.call_soon_threadsafe(send_queue.put_nowait, pcm_bytes)
        except Exception:
            pass

    while True:
        try:
            async with websockets.connect(audio_ws_url, max_size=2**20) as ws:
                print("[VOICE] Two-way voice channel ready.")
                in_stream = sd.InputStream(
                    samplerate=AUDIO_SAMPLE_RATE,
                    channels=AUDIO_CHANNELS,
                    dtype="int16",
                    blocksize=AUDIO_BLOCKSIZE,
                    callback=mic_callback,
                )
                out_stream = sd.OutputStream(
                    samplerate=AUDIO_SAMPLE_RATE,
                    channels=AUDIO_CHANNELS,
                    dtype="int16",
                    blocksize=AUDIO_BLOCKSIZE,
                )
                with in_stream, out_stream:
                    async def sender() -> None:
                        while True:
                            chunk = await send_queue.get()
                            await ws.send(chunk)

                    async def receiver() -> None:
                        async for raw in ws:
                            if isinstance(raw, (bytes, bytearray)):
                                audio_np = np.frombuffer(raw, dtype=np.int16)
                                out_stream.write(audio_np)

                    await asyncio.gather(sender(), receiver())
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[VOICE] Reconnecting voice ({exc})...")
            await asyncio.sleep(2)


async def run_agent(
    server_url: str,
    session_code: str,
    fps: int,
    quality: int,
    enable_voice: bool = True,
) -> None:
    mouse = MouseController()
    keyboard = KeyboardController()
    hostname = socket.gethostname() or platform.node() or "Windows-PC"

    with mss.MSS() as sct:
        monitor = sct.monitors[1]  # Primary display
        screen_w = monitor["width"]
        screen_h = monitor["height"]

    query = urllib.parse.urlencode(
        {"hostname": hostname, "width": screen_w, "height": screen_h}
    )
    ws_url = f"{server_url.rstrip('/')}/ws/agent/{session_code}?{query}"

    print("=" * 56)
    print("  NEBA REMOTE CONTROL - CUSTOMER AGENT")
    print("=" * 56)
    print(f"  Device Name  : {hostname}")
    print(f"  Resolution   : {screen_w} x {screen_h}")
    print(f"  Session Code : {session_code}")
    print(f"  Server       : {server_url}")
    print("-" * 56)
    print("  Share the 6-digit Session Code with support.")
    print("  Press Ctrl+C anytime to stop remote control.")
    print("=" * 56)

    async with websockets.connect(ws_url, max_size=2**23) as ws:
        print("[CONNECTED] Waiting for support technician...")

        async def send_frames() -> None:
            interval = 1.0 / max(1, fps)
            with mss.MSS() as sct:
                monitor = sct.monitors[1]
                while True:
                    shot = sct.grab(monitor)
                    img = Image.frombytes("RGB", shot.size, shot.rgb)
                    # Scale down slightly if huge to keep latency low
                    if img.width > 1280:
                        ratio = 1280 / img.width
                        img = img.resize(
                            (1280, int(img.height * ratio)),
                            Image.Resampling.LANCZOS,
                        )
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=quality, optimize=True)
                    await ws.send(buf.getvalue())
                    await asyncio.sleep(interval)

        async def receive_events() -> None:
            async for raw in ws:
                if not isinstance(raw, str):
                    continue
                try:
                    event = json.loads(raw)
                except json.JSONDecodeError:
                    continue

                etype = event.get("type")
                if etype == "mouse_move":
                    nx = float(event.get("x", 0))
                    ny = float(event.get("y", 0))
                    mouse.position = (int(nx * screen_w), int(ny * screen_h))
                elif etype == "mouse_down":
                    btn = BUTTON_MAP.get(event.get("button", 0), Button.left)
                    mouse.press(btn)
                elif etype == "mouse_up":
                    btn = BUTTON_MAP.get(event.get("button", 0), Button.left)
                    mouse.release(btn)
                elif etype == "wheel":
                    dx = int(event.get("dx", 0))
                    dy = int(event.get("dy", 0))
                    mouse.scroll(dx, dy)
                elif etype == "key_down":
                    key_name = event.get("key", "")
                    key = SPECIAL_KEYS.get(key_name)
                    if key is not None:
                        keyboard.press(key)
                    elif len(key_name) == 1:
                        keyboard.press(key_name)
                elif etype == "key_up":
                    key_name = event.get("key", "")
                    key = SPECIAL_KEYS.get(key_name)
                    if key is not None:
                        keyboard.release(key)
                    elif len(key_name) == 1:
                        keyboard.release(key_name)

        tasks = [send_frames(), receive_events()]
        if enable_voice:
            tasks.append(run_audio(server_url, session_code))
        await asyncio.gather(*tasks)


def main() -> None:
    parser = argparse.ArgumentParser(description="Neba Remote Control Agent")
    parser.add_argument(
        "--server",
        default="ws://127.0.0.1:8000",
        help="Server WebSocket URL (e.g. ws://192.168.1.10:8000)",
    )
    parser.add_argument("--code", default=None, help="Optional 6-digit session code")
    parser.add_argument("--fps", type=int, default=8, help="Frames per second (default 8)")
    parser.add_argument("--quality", type=int, default=65, help="JPEG quality 1-95")
    parser.add_argument("--no-voice", action="store_true", help="Disable two-way voice chat")
    args = parser.parse_args()

    session_code = args.code or generate_code()
    try:
        asyncio.run(
            run_agent(
                args.server,
                session_code,
                args.fps,
                args.quality,
                enable_voice=not args.no_voice,
            )
        )
    except KeyboardInterrupt:
        print("\n[STOPPED] Remote support session ended by user.")
        sys.exit(0)


if __name__ == "__main__":
    main()
