# Play Console "App content" answers (draft, not submitted)

Based on a read of the code on 22 Dec 2026. Items marked **DECIDE** need the owner's choice.

| # | Declaration | Proposed answer |
|---|---|---|
| 1 | Privacy policy | URL `https://healthcompanion.saffist3r.xyz/privacy` (page to create, FR + EN). **DECIDE**: OK to add and deploy it? |
| 2 | Ads | No ads. |
| 3 | Sign-in details | Sign-in required (email + password, accounts created by the admin). Give Google a **demo account** with fake data. **DECIDE**: OK to create `demo@…` on prod with fake readings? |
| 4 | Content rating | Category: Health/utility app. No violence, sex, drugs, gambling, user-generated public content, or location sharing. Users can share a live link (glucose only) with people they choose: answer "users can share information with others" = yes. Expected rating: PEGI 3 / Everyone. |
| 5 | Target audience | 18+ only. Not designed for children. |
| 6 | Data safety | See below. |
| 7 | Advertising ID | Not used (no ads or analytics SDK). |
| 8 | Government apps | No. |
| 9 | Financial features | None. |
| 10 | Health apps | Categories: "Disease and condition management" (diabetes) + "Activity and fitness". Not a medical device; not regulated software. Uses Health Connect (read only): steps, calories, distance, exercise, heart rate. |
| 11 | Foreground service | `microphone` + `mediaPlayback` (from expo-audio): used only during the Reb3i voice chat, started by the user, to keep the conversation running when the screen turns off. May need a short screen video. |

## Data safety

- Data encrypted in transit: **yes** (HTTPS to the owner's server). Note: `usesCleartextTraffic: true` is set in app.json; worth turning off before this goes public.
- Users can request deletion: **DECIDE**. No self-service delete exists today. Options: (a) a "Delete my account" request by email described on the privacy page, (b) build a delete button. Play requires a web link for this.
- Shared with third parties: **yes**, meal photos and voice clips (with a health summary) are sent to Google Gemini for processing. Declared as "shared" for processing, not sold.

| Data type (Play) | Collected | Why | Optional |
|---|---|---|---|
| Name, email, user IDs | Yes | Account | No |
| Health info (glucose, insulin, carbs, weight, injuries, pain) | Yes | App functionality | No (glucose) / Yes (rest) |
| Fitness info (steps, calories, exercise, heart rate) | Yes | App functionality | Yes |
| Mental health (stress, mood logs) | Yes | App functionality | Yes |
| Photos (meal photos) | Yes, shared with Gemini | App functionality | Yes |
| Voice or sound recordings (Reb3i chat) | Yes, shared with Gemini, not stored | App functionality | Yes |
| Device or other IDs (random device id) | Yes | App functionality | No |
| Location, contacts, messages, files, calendar, web history, financial | No | | |
| Crash logs, diagnostics, analytics | No | | |

Notification content: only CamAPS FX notifications are read, to extract glucose and pump values; others are ignored and never leave the phone.

## To fix before going public (not needed for internal testing)

- Turn off cleartext traffic.
- Self-service account deletion (or the email path above).
- `allowBackup` true means the login token can land in the Android Google Drive backup.
