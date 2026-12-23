"""Neba Remote Control - Signaling, Auth & Web Dashboard Server."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import sys
from pathlib import Path
from typing import Dict, Set

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel

if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    DATA_DIR = Path(sys.executable).resolve().parent
else:
    RESOURCE_DIR = Path(__file__).resolve().parent
    DATA_DIR = RESOURCE_DIR

DB_PATH = Path(os.environ.get("NEBA_DB_PATH", str(DATA_DIR / "neba_users.db")))
INDEX_HTML = RESOURCE_DIR / "templates" / "index.html"
LOGO_PATH = RESOURCE_DIR / "assets" / "logo.png"
FAVICON_PATH = RESOURCE_DIR / "assets" / "neba.ico"

app = FastAPI(title="Neba Remote Control")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Active WebSocket connections indexed by 6-digit session code
agent_connections: Dict[str, WebSocket] = {}
agent_metadata: Dict[str, dict] = {}
viewer_connections: Dict[str, Set[WebSocket]] = {}

# Two-way audio relay connections indexed by 6-digit session code
agent_audio_connections: Dict[str, WebSocket] = {}
viewer_audio_connections: Dict[str, Set[WebSocket]] = {}

# In-memory auth tokens (replace with persistent JWT/sessions for production)
active_tokens: Dict[str, str] = {}


def init_db() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            email TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()


class AuthRequest(BaseModel):
    email: str
    password: str


init_db()


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse(
        {
            "status": "ok",
            "online_agents": len(agent_connections),
        }
    )


@app.get("/", response_class=HTMLResponse)
async def home() -> HTMLResponse:
    return HTMLResponse(INDEX_HTML.read_text(encoding="utf-8"))


@app.get("/assets/logo.png")
async def get_logo() -> FileResponse:
    return FileResponse(LOGO_PATH, media_type="image/png")


@app.get("/favicon.ico")
async def get_favicon() -> FileResponse:
    return FileResponse(FAVICON_PATH, media_type="image/x-icon")


@app.post("/api/register")
async def register(payload: AuthRequest) -> JSONResponse:
    email = payload.email.strip().lower()
    if "@" not in email or len(payload.password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Use a valid email and a password of at least 6 characters.",
        )

    salt = secrets.token_hex(16)
    pw_hash = hash_password(payload.password, salt)

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            "INSERT INTO users (email, password_hash, salt) VALUES (?, ?, ?)",
            (email, pw_hash, salt),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=409, detail="Email is already registered.")
    conn.close()

    token = secrets.token_urlsafe(32)
    active_tokens[token] = email
    return JSONResponse({"token": token, "email": email})


@app.post("/api/login")
async def login(payload: AuthRequest) -> JSONResponse:
    email = payload.email.strip().lower()
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT password_hash, salt FROM users WHERE email = ?", (email,)
    ).fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    stored_hash, salt = row
    if not hmac.compare_digest(hash_password(payload.password, salt), stored_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = secrets.token_urlsafe(32)
    active_tokens[token] = email
    return JSONResponse({"token": token, "email": email})


@app.get("/api/sessions")
async def list_sessions(token: str) -> JSONResponse:
    if token not in active_tokens:
        raise HTTPException(status_code=401, detail="Unauthorized.")
    sessions = [
        {"session_id": sid, **agent_metadata.get(sid, {})}
        for sid in sorted(agent_connections.keys())
    ]
    return JSONResponse({"sessions": sessions})


@app.websocket("/ws/agent/{session_id}")
async def agent_ws(websocket: WebSocket, session_id: str) -> None:
    await websocket.accept()
    agent_connections[session_id] = websocket
    agent_metadata[session_id] = {
        "hostname": websocket.query_params.get("hostname", "Windows PC"),
        "width": int(websocket.query_params.get("width", "1280")),
        "height": int(websocket.query_params.get("height", "720")),
    }
    viewer_connections.setdefault(session_id, set())

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break

            viewers = list(viewer_connections.get(session_id, ()))
            if not viewers:
                continue

            if message.get("bytes") is not None:
                data = message["bytes"]
                for viewer in viewers:
                    try:
                        await viewer.send_bytes(data)
                    except Exception:
                        viewer_connections[session_id].discard(viewer)
            elif message.get("text") is not None:
                text = message["text"]
                for viewer in viewers:
                    try:
                        await viewer.send_text(text)
                    except Exception:
                        viewer_connections[session_id].discard(viewer)
    except WebSocketDisconnect:
        pass
    finally:
        if agent_connections.get(session_id) is websocket:
            agent_connections.pop(session_id, None)
            agent_metadata.pop(session_id, None)
        for viewer in list(viewer_connections.get(session_id, ())):
            try:
                await viewer.send_text(json.dumps({"type": "agent_disconnected"}))
            except Exception:
                pass


@app.websocket("/ws/viewer/{session_id}")
async def viewer_ws(websocket: WebSocket, session_id: str) -> None:
    token = websocket.query_params.get("token", "")
    if token not in active_tokens:
        await websocket.close(code=4001)
        return

    await websocket.accept()
    if session_id not in agent_connections:
        await websocket.send_text(
            json.dumps({"type": "error", "message": "Session not connected."})
        )
        await websocket.close(code=4004)
        return

    viewer_connections.setdefault(session_id, set()).add(websocket)
    meta = agent_metadata.get(session_id, {})
    await websocket.send_text(json.dumps({"type": "meta", **meta}))

    try:
        while True:
            text = await websocket.receive_text()
            agent = agent_connections.get(session_id)
            if agent is not None:
                await agent.send_text(text)
    except WebSocketDisconnect:
        pass
    finally:
        viewer_connections.get(session_id, set()).discard(websocket)


@app.websocket("/ws/audio/agent/{session_id}")
async def agent_audio_ws(websocket: WebSocket, session_id: str) -> None:
    """Relay 16kHz 16-bit mono PCM audio from customer mic to viewers."""
    await websocket.accept()
    agent_audio_connections[session_id] = websocket
    viewer_audio_connections.setdefault(session_id, set())

    try:
        while True:
            data = await websocket.receive_bytes()
            for viewer in list(viewer_audio_connections.get(session_id, ())):
                try:
                    await viewer.send_bytes(data)
                except Exception:
                    viewer_audio_connections[session_id].discard(viewer)
    except WebSocketDisconnect:
        pass
    finally:
        if agent_audio_connections.get(session_id) is websocket:
            agent_audio_connections.pop(session_id, None)


@app.websocket("/ws/audio/viewer/{session_id}")
async def viewer_audio_ws(websocket: WebSocket, session_id: str) -> None:
    """Relay 16kHz 16-bit mono PCM audio from support technician mic to customer."""
    token = websocket.query_params.get("token", "")
    if token not in active_tokens:
        await websocket.close(code=4001)
        return

    await websocket.accept()
    viewer_audio_connections.setdefault(session_id, set()).add(websocket)

    try:
        while True:
            data = await websocket.receive_bytes()
            agent_audio = agent_audio_connections.get(session_id)
            if agent_audio is not None:
                try:
                    await agent_audio.send_bytes(data)
                except Exception:
                    pass
    except WebSocketDisconnect:
        pass
    finally:
        viewer_audio_connections.get(session_id, set()).discard(websocket)


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    print(f"Neba Remote Control Server running at http://127.0.0.1:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port, reload=False)
