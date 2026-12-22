<p align="center">
  <img src="apps/mobile/assets/icon.png" width="96" alt="Health Companion logo" />
</p>

<h1 align="center">Health Companion</h1>

<p align="center">
  Your glucose on your wrist, your phone, your car and the web.<br/>
  A diabetes companion for Android, Wear OS and Android Auto.
</p>

<p align="center">
  <a href="#join-the-test"><b>Join the test</b></a> ·
  <a href="https://github.com/saffist3r/HealthCompanion/releases/tag/v1.15.1">Latest: v1.15.1</a> ·
  <a href="https://healthcompanion.saffist3r.xyz/privacy">Privacy</a> ·
  <a href="docs/setup.md">Run it yourself</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![The three watch faces: HUD, Classic and Minimal](assets/watch-faces.png)

> A personal project built for one person's daily care. It is not a medical device. Always confirm readings and alerts with your CGM and pump.

---

## What it does

- **Glucose everywhere.** Readings from CamAPS FX reach your watch face, a home screen widget, Android Auto and a live page for family.
- **Trends and alerts.** Arrows, a 30-minute forecast, and a warning *before* a low or a high.
- **Meal photos.** Snap your plate, get an estimate of carbs, protein and fat.
- **Reports that explain why.** Every hypo and high comes with its likely causes: sport, a late bolus, a meal.
- **Care team link.** A read-only page for your nurse or doctor. Links expire and can be turned off.
- **Activity.** Steps, workouts and heart rate from Health Connect and Samsung Health.
- **Your data stays yours.** Delete your account and everything in it from the app at any time.

---

## Join the test

The Android app is in a closed test on Google Play.

1. **Ask to join:** [open a request](https://github.com/saffist3r/HealthCompanion/issues/new?title=Tester%20access%20request&body=Google%20account%20email%20(the%20one%20on%20your%20phone)%3A%20) with the Google account you use on your phone.
2. **Once added, accept the invite:** [play.google.com/apps/internaltest/4699890211189132032](https://play.google.com/apps/internaltest/4699890211189132032)
3. **Install** Health Companion from the Play Store link on that page.
4. On first launch, allow **Notification access** so the app can read CamAPS FX readings.

You need an Android phone with CamAPS FX. A Wear OS watch and Android Auto are optional.

---

## How it works

```mermaid
flowchart LR
    CamAPS[CamAPS FX] -->|notification| Phone[Phone app]
    Phone -->|reading + history| Watch[Watch face]
    Phone --> Car[Android Auto]
    Phone --> Widget[Home widget]
    Phone <-->|HTTPS| API[Your server]
    Web[Web dashboard] <--> API
    API --> Share[Care team and family links]
```

The phone reads each CamAPS notification, sends it to the watch, and syncs it to your own FastAPI + PostgreSQL server. The watch works out trends and alerts on its own, so it keeps working if the phone loses the internet.

| Part | Folder | Stack |
|------|--------|-------|
| Phone app | `apps/mobile` | Expo, React Native, Kotlin for Auto and the widget |
| Watch face and app | `apps/watch` | Kotlin, Wear OS |
| API | `backend` | FastAPI, PostgreSQL, Gemini |
| Web dashboard | `frontend` | React, Vite |
| Shared code | `packages/shared` | TypeScript trend engine and parsers |

---

## More

- [Setup and development](docs/setup.md): run the API, web, phone and watch yourself, deploy, troubleshoot
- [Security](SECURITY.md) · [Releases](RELEASES.md) · [Changelog](CHANGELOG.md)

## License

MIT, see [LICENSE](LICENSE). Issues and pull requests are welcome.
