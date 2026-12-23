# Neba Remote Control — Flutter Mobile App Setup

This starter connects directly to `server.py` (login, session list, live screen viewing, tap = left click, long press = right click, pinch-to-zoom, and on-screen keyboard).

## 1. Check Your Flutter Environment
```powershell
flutter --version
flutter doctor
```
Make sure Android Studio / Android SDK is installed if building for Android.

## 2. Create Platform Folders & Install Packages
Inside `mobile_flutter`:
```powershell
cd C:\Users\hp\.gemini\antigravity\scratch\neba-remote-control\mobile_flutter
flutter create . --platforms=android,ios
flutter pub get
```
*(Note: keep the existing `lib/main.dart` and `pubspec.yaml` when prompted or back them up first.)*

## 3. Run on Your Android Phone / Emulator
1. Start `python server.py` on your PC.
2. Connect your Android phone via USB (with USB Debugging enabled) or start an emulator.
3. Run:
   ```powershell
   flutter run
   ```
4. In the app, set **Server URL** to your PC's Wi-Fi IP (e.g. `http://192.168.1.10:8000`).

## 4. Build a Release APK (or Play Store Bundle)
```powershell
flutter build apk --release
# For Google Play Store:
flutter build appbundle --release
```
Output APK: `build\app\outputs\flutter-apk\app-release.apk`
