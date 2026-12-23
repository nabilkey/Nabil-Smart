# Setting Up `remote.smarttechcoop.com` (Permanent URL)

Your customer app (**`NebaRemoteAgent_STC.exe`**) is permanently pre-configured to connect to:
- **Customer Agent (WSS):** `wss://remote.smarttechcoop.com`
- **Support Dashboard (HTTPS):** `https://remote.smarttechcoop.com`

Choose **Option A** (always-on 24/7 cloud server, recommended) or **Option B** (free tunnel from your own PC).

---

## Option A: Deploy 24/7 on Render.com (Free Tier, Recommended)
1. Upload this folder (`server.py`, `templates/`, `assets/`, `requirements.txt`, `Dockerfile`, `render.yaml`) to a GitHub repository.
2. Go to [https://render.com](https://render.com) → **New → Web Service** → connect your GitHub repo.
   - Render detects `Dockerfile` / `render.yaml` automatically.
3. After it deploys, you'll get a URL like `neba-remote-control.onrender.com`.
4. In Render → **Settings → Custom Domains**, add: `remote.smarttechcoop.com`.
5. In your **smarttechcoop.com DNS** (Cloudflare / cPanel / Namecheap), add this record:
   | Type | Name | Value / Target |
   |---|---|---|
   | `CNAME` | `remote` | `neba-remote-control.onrender.com` |
6. Render automatically issues free **HTTPS / WSS** SSL!

---

## Option B: Permanent Cloudflare Named Tunnel (Free, Runs on Your PC)
If `smarttechcoop.com` DNS is managed on Cloudflare:
1. Run `cloudflared.exe tunnel login` (select `smarttechcoop.com`).
2. Create a named tunnel:
   ```powershell
   cloudflared.exe tunnel create neba-remote
   cloudflared.exe tunnel route dns neba-remote remote.smarttechcoop.com
   ```
3. Run the tunnel pointing to your local server:
   ```powershell
   cloudflared.exe tunnel run --url http://127.0.0.1:8000 neba-remote
   ```
Now `https://remote.smarttechcoop.com` and `wss://remote.smarttechcoop.com` work permanently **without ever changing**!

---

## Download Button Snippet for `smarttechcoop.com`
Paste this anywhere on your website after uploading `NebaRemoteAgent_STC.exe`:
```html
<a href="/downloads/NebaRemoteAgent_STC.exe"
   style="display:inline-block;padding:12px 24px;background:#0284c7;color:#fff;
          border-radius:8px;font-weight:bold;text-decoration:none;">
  Download Remote Support (Neba Remote Agent)
</a>
```
