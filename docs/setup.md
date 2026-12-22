# Setup and development

Everything you need to run Health Companion yourself: API, web, phone and watch, plus deploy, permissions and troubleshooting. For an overview, see the [README](../README.md).

---

## Getting started

**Prerequisites:**

- Node.js 18 or later and npm 9 or later
- JDK 17 and the Android SDK (Android Studio)
- Python 3.11 and Docker
- an Android phone running CamAPS FX
- a Wear OS watch (tested on Galaxy Watch)

### 1. Install

```bash
git clone https://github.com/saffist3r/HealthCompanion.git
cd HealthCompanion
npm install          # also builds packages/shared and applies patches
```

### 2. API and web dashboard

```bash
cp backend/.env.example backend/.env
# set GEMINI_API_KEY and JWT_SECRET=$(openssl rand -hex 32), see SECURITY.md

docker compose up -d db
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000   # applies migrations on start
```

```bash
cd frontend && npm install && npm run dev
```

The API runs at http://localhost:8000/docs and the web app at http://localhost:5173. More in [backend/README.md](../backend/README.md) and [frontend/README.md](../frontend/README.md).

### 3. Phone app

```bash
cd apps/mobile && npx expo run:android
```

Then on the phone:

1. Grant **Notification access**: Settings → Apps → Special app access → Notification access → Health Companion. Without it, no reading reaches the watch.
2. Sign in. On a physical phone, set the server to `http://<your-lan-ip>:8000` or your HTTPS origin.

After changing the app icon, splash, dark mode or native modules, rebuild the native project with `npx expo prebuild` before building.

### 4. Watch app

```bash
cd apps/watch/android && ./gradlew assembleDebug
```

Install it over Wi-Fi. Wear OS 4 and later use wireless debugging:

1. On the watch, open **Settings → Developer options → Wireless debugging → Pair new device**.
2. Pair, connect and install:

```bash
adb pair <watch-ip>:<pairing-port> <code>
```

```bash
adb connect <watch-ip>:<connection-port>
```

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

`adb mdns services` lists the watch's pairing and connection ports, so you don't have to read them off the screen. [`scripts/install-watch-wifi.sh`](../scripts/install-watch-wifi.sh) runs all three steps.

Then open **Health Companion** on the watch once and accept **Body sensors** (heart rate) and **Physical activity** (steps). Long-press the current watch face and select **Health Companion**.

---

## Android Auto

The phone app adds a **HealthCompanion** screen to Android Auto: the current reading with its trend arrow, how old it is, the 30-minute forecast, time in range over 3 hours and a 3-hour chart. It updates on every CamAPS reading. While the car is connected you also get car alerts for a low, a low forecast within 20 minutes, and a reading above 250 mg/dL (repeated at most every 20 minutes). Android Auto keeps its split screen (navigation + music) for its own apps, so on top of that you get silent updates when your range or trend changes, shown over Waze without opening the app. **Me → Android Auto** on the phone previews the car screen with your own readings.

The Play Store build (see [Join the test](../README.md#join-the-test)) shows up in Android Auto on its own. A build you install yourself only appears once you allow unknown sources:

1. Open **Android Auto** settings on the phone, tap **Version** about 10 times and accept developer mode.
2. In the ⋮ menu, open **Developer settings** and tick **Unknown sources**.
3. Unplug and reconnect the phone. **HealthCompanion** appears in the car's app launcher.

The screen code lives in [`apps/mobile/plugins/health-companion-car`](../apps/mobile/plugins/health-companion-car) and reuses the watch's `GlucoseTrendEngine.kt` at prebuild.

---

## Deploying

Kubernetes manifests and the deploy script are in [`k8s/`](../k8s/README.md):

```bash
./k8s/setup-secrets.sh    # creates the gitignored k8s/secrets.yaml
./k8s/deploy.sh
```

Set your hostnames in `k8s/ingress.yaml` and `k8s/configmap.yaml`. Read [SECURITY.md](../SECURITY.md) first: never commit `.env`, `k8s/secrets.yaml`, meal photos or database dumps.

---

## Development

```
apps/
  mobile/        Expo app. src/screens, src/components, wearSync.ts (phone → watch),
                 plugins/ (native Wear OS, Samsung Health and Health Connect bridges)
  watch/android/ Wear OS app. HudFaceDrawer.kt and FaceStyles.kt (faces and animations),
                 GlucoseTrendEngine.kt, GlycemiaDataListenerService.kt (Data Layer),
                 SettingsScreen.kt (watch settings)
backend/         FastAPI app, Alembic migrations, pytest suite
frontend/        React + Vite web dashboard
packages/shared/ Shared TypeScript (glucoseTrend.ts, background.ts, sparkline*.ts)
k8s/             Manifests and deploy script
scripts/         Version sync, release build, watch Wi-Fi install
```

| Command | What it does |
|---------|--------------|
| `npm run mobile` / `npm run web` / `npm run api` | Start the phone, web or API dev server |
| `npm test -w @health-companion/shared` | Trend engine tests (TypeScript) |
| `cd apps/watch/android && ./gradlew testDebugUnitTest` | Trend engine tests (Kotlin) |
| `cd backend && pytest -q && ruff check .` | API tests and lint |
| `npx tsc --noEmit -p apps/mobile` | Type-check the phone app |
| `node scripts/sync-version.mjs --check` | Check every version matches `VERSION` |
| `npm run build:release` | Release builds |

CI runs the tests, lint, type-check and version check on every push to `main` and every pull request. It also builds the web app, the watch APK and the Docker images.

---

## Permissions

**Phone:**

- **Notification access** (granted by hand) to read CamAPS readings
- `POST_NOTIFICATIONS` for reminders and nudges
- `RECORD_AUDIO` for voice briefings and live chat
- Health Connect read access for steps, calories, distance, exercise and heart rate
- `ACTIVITY_RECOGNITION`

**Watch:**

- `BODY_SENSORS` for heart rate
- `ACTIVITY_RECOGNITION` for steps

Both are requested when you open the watch app. The face retries sensor registration every 30 seconds, so permissions granted later are picked up.

---

## CamAPS FX compatibility

The phone listens to `com.camdiab.fx_alert.mmoll`, `com.camdiab.fx_alert.mgdl`, `com.camdiab.fx_alert` and `com.camdiab`. A reading must carry an explicit unit (`mmol/L`, `mmol` or `mg/dL`). Implausible values are dropped.

---

## Troubleshooting

**No reading on the watch.**

1. Check that the phone app has Notification access.
2. Check that CamAPS has posted at least one reading.
3. Check that the phone and watch are connected.
4. Open the phone app, which syncs on launch, or tap **Sync to watch** on the glucose card.
5. Opening the watch app also pulls the latest reading.

**"SIGNAL LOST" on the face.** The last reading is more than 15 minutes old, so the trend and forecast are hidden on purpose. Check CamAPS and the phone connection.

**Heart rate or steps show "--".** Open the watch app and accept both permissions, then wait up to 30 seconds. Some devices only update steps while the screen is on.

**The face changed back.** The newest pick wins. If you changed the face on the phone after changing it on the watch, the phone's pick applies.

---

