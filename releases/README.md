# ABHYAS Android APK Releases (Hosted via PythonAnywhere)

How to publish a new app update to all users:

1. Bump `version:` in `app/pubspec.yaml` (e.g. `1.0.0+1` -> `1.0.1+2`) and `AppConfig.appVersion` in `app/lib/core/config/app_config.dart` (`'1.0.1'`).
2. Build the signed release APK:
   ```bash
   cd app
   flutter build apk --release --dart-define=API_ENV=production
   ```
3. Copy `app/build/app/outputs/flutter-apk/app-release.apk` to `backend/releases/abhyas-latest.apk`.
4. Update `backend/releases/version.json` (`"version": "1.0.1"`).
5. Commit & push `backend/` to GitHub, then run `git pull` on PythonAnywhere and click **Reload**.

Any user opening an older version of ABHYAS automatically gets the **New Version Available** popup pointing to `https://abhyasapp.pythonanywhere.com/api/v1/app/latest.apk`.

