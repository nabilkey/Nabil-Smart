# Neba Remote Control — Work From Anywhere in the World (Internet Guide)

Right now `ws://127.0.0.1:8000` only works on the same PC/Wi-Fi.
To support customers in **any country over the internet**, pick either free option below:

## Option 1: Free Instant Public URL (Cloudflare Tunnel — $0, No VPS Needed)
Runs directly on your PC with automatic **HTTPS / WSS** encryption and no router port-forwarding.

1. Keep `NebaRemoteServer_branded.exe` running on port `8000`.
2. Download `cloudflared.exe` (free from Cloudflare) and run:
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:8000
   ```
3. Cloudflare prints a public URL like `https://random-words.trycloudflare.com`.
4. Share that URL:
   - **Your Support Dashboard:** Open `https://random-words.trycloudflare.com` in your browser (or phone!)
   - **Customer Agent (`NebaRemoteAgent_GUI.exe`):** Paste `wss://random-words.trycloudflare.com` into **Support Server URL** and click **Connect**.

## Option 2: Always-On Cloud Server (Best for Commercial / 24-7 Use)
Host `server.py`, `templates/`, `assets/`, and `requirements.txt` on a cloud provider (e.g. **Render.com**, **Railway.app**, or a small Linux VPS with Nginx/Caddy HTTPS).

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn server:app --host 0.0.0.0 --port $PORT`
- Once deployed, you get a permanent domain like `wss://neba-remote.onrender.com` — bake that directly into `DEFAULT_SERVER` in `agent_gui.py` so customers never have to type a URL!

## Packaging as Next→Next→Finish Windows Setup Installers
Install free **Inno Setup 6** (https://jrsoftware.org/isinfo.php), then double-click and compile:
- `installer.iss` → creates `dist\NebaRemoteAgent_Setup.exe`
- `installer_server.iss` → creates `dist\NebaRemoteServer_Setup.exe`
