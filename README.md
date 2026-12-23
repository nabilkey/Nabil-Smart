# Neba Remote Control (Python MVP)

Your own 100% free, self-hosted remote desktop customer support system for Windows.

## What's Included
- `server.py` — FastAPI backend with email login/registration, SQLite user store, session list, and WebSocket relay.
- `templates/index.html` — Web dashboard to log in with your email and view/control customer desktops.
- `agent.py` — Lightweight Windows customer agent (screen capture via `mss` + mouse/keyboard control via `pynput`).

## Quick Start (Windows PowerShell)

### 1. Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Start the Support Server
```powershell
python server.py
```
Open `http://127.0.0.1:8000` in your browser, create an account with your email, and sign in.

### 3. Run the Customer Agent
On the same PC (to test) or on a customer's Windows PC on the same LAN/Wi-Fi:
```powershell
python agent.py --server ws://<SERVER_IP>:8000
```
Share the 6-digit Session Code shown in the terminal (or click **Refresh List** on the dashboard and click **Control**).

## Build a Single `.exe` for Customers (Optional)
```powershell
pip install pyinstaller
pyinstaller --onefile --name NebaRemoteAgent agent.py
```
The standalone executable will be generated at `dist\NebaRemoteAgent.exe`.

## Next Upgrades
1. **Internet Access:** Host `server.py` on a VPS with HTTPS/WSS (or upgrade streaming to WebRTC with `aiortc`).
2. **UAC / Admin Support:** Run the agent as a Windows Service with SYSTEM privileges.
3. **File Transfer & Chat:** Add file upload/download messages over the same WebSocket.
