# Connector Android APK

Android app for ChatGPT ↔ Cloudflare Worker ↔ Termux relay. Configure the HTTPS Worker URL and bearer token, check relay health, view agent status, and submit coding tasks. The app does not run arbitrary shell commands; Termux agent must validate patches and require local approval before changes.

## Build
GitHub Actions workflow: `.github/workflows/build-apk.yml`. Open Actions → Build Connector APK → Run workflow. Download `Connector-debug-apk` artifact and extract the APK.

## Security
Use HTTPS only. Keep the bearer token private. Do not paste tokens into issues or chat. This initial APK submits tasks and checks relay; it does not itself apply patches. Patch application remains in the Termux agent with approval gates.


Build workflow: `.github/workflows/connector-apk.yml` (Actions tab).
