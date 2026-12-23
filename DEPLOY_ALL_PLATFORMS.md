# Neba Remote Control — Cross-Platform Deployment Guide
*(Smart Tech Cooperative • Eng Nabil - Support Tech • +2519 21 65 18 27)*

One single **24/7 WebSocket Relay Server** powers **all three platforms**:
- **Windows** (`NebaRemoteAgent_Secure.exe` + browser dashboard)
- **Android** (`mobile_flutter` APK)
- **iOS / Apple** (`mobile_flutter` IPA)

---

## 1. Deploy the 24/7 WebSocket Relay Server

### Option A: Render.com (Fastest, Free Tier)
1. Push `neba-remote-control/` (containing `server.py`, `templates/`, `assets/`, `requirements.txt`, `Dockerfile`, `render.yaml`) to GitHub.
2. Go to [render.com](https://render.com) → **New → Blueprint** (select the repo).
3. Render builds from `Dockerfile` and monitors `GET /health` automatically.
4. In Render → **Settings → Custom Domains**, add `remote.smarttechcoop.com` and point the `CNAME` record in your DNS panel.

### Option B: Any Linux VPS (Docker Compose — 1 Command)
```bash
docker compose up -d --build
```
Verify: `curl http://localhost:8000/health` → `{"status":"ok","online_agents":0}`.
Put **Caddy** or **Nginx** in front for automatic HTTPS / WSS SSL on `remote.smarttechcoop.com`.

---

## 2. Windows Customer App (READY & LIVE)
- Already built and hosted at: **`https://remote.smarttechcoop.com/NebaRemoteAgent_Secure.exe`**
- Admin Settings Unlock PIN: **`2519`** (hashed with PBKDF2-SHA256)

---

## 3. Android App (Flutter)
```powershell
cd mobile_flutter
flutter create . --platforms=android
flutter pub get
flutter build apk --release
```
Output APK: `mobile_flutter\build\app\outputs\flutter-apk\app-release.apk`
Already pre-configured to connect to **`https://remote.smarttechcoop.com`**.

---

## 4. iOS / Apple App (Flutter)
Apple requires **macOS + Xcode** to compile `.ipa` files:
- **On a Mac:**
  ```bash
  cd mobile_flutter
  flutter create . --platforms=ios
  flutter pub get
  flutter build ios --release
  ```
- **On Windows (no Mac needed):** Push `mobile_flutter/` to GitHub and build for free on **Codemagic** or **GitHub Actions (`macos-latest`)**.
