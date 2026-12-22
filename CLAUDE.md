# HealthCompanion — rules for agents

The owner's personal diabetes companion (https://healthcompanion.saffist3r.xyz): FastAPI + Postgres backend, React web, an Android phone app (Expo) with a Wear OS watch app and Android Auto display, Gemini meal-photo AI, care-team share pages and a live glucose page for family. Real personal health data. Repo `saffist3r/HealthCompanion` (public; this is the project shown to recruiters), `main`, tags `vX.Y.Z`.

## Deploy (in this order, without asking per step)

1. Back up: `kubectl exec postgres-0 -- pg_dump` to `~/backups/healthcompanion/` on the VPS.
2. Bump the version: `node scripts/sync-version.mjs` (image tags come from `VERSION`; an unchanged tag overwrites the registry's image).
3. `./k8s/deploy.sh` from the Mac (SSH alias `infra-vps`). It tars the **local tree**, so prod can run uncommitted work: compare branch vs running image tag first.
4. Verify on https://healthcompanion.saffist3r.xyz, then create an annotated tag `vX.Y.Z` (author Saffist3r) on the deployed commit and push it.
- Never change `JWT_SECRET`. `k8s/secrets.yaml` exists only in the owner's folder.

## Phone and watch

- Install builds over wireless adb (skill `android-device-install`); ask for IP:port + pairing code in one message.
- `apps/mobile/android` is generated and gitignored. Before `expo prebuild --clean`, back up `android/app/debug.keystore` (it signs phone **and** watch builds) and `android/local.properties`, and restore them after.
- Watch install helper: `scripts/install-watch-wifi.sh`.

## Commits

- Cloud-session branches arrive authored by Claude with co-author/session trailers on `claude/...` branches. Before merging one, rewrite authors to the owner and strip the trailers; branch names follow `feature/`, `bug/`, `chore/`.
- Only the owner (Saffist3r) may appear as author or committer on `main`, so no bot or AI ever shows up in GitHub contributors.
- Dependabot PRs: never merge them on GitHub. Apply the change as the owner's own commit (copy the version bumps, refresh lockfiles, run the tests), push to `main`, then close the PR with a comment pointing at that commit and delete its branch.
- No `Co-Authored-By`, `Signed-off-by: dependabot` or session trailers in commit messages.

## Product notes

- Care-team reports should explain *why*: correlate hypos with sport, late boluses, meals.
- Keep the futuristic visual identity across phone, watch faces and web.
