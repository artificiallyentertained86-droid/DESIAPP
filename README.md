# DesiPlate

A meal-photo nutrition guide for people with diabetes in Pakistan. A person photographs a meal; the app names the foods, looks up nutrition in its own Pakistani food table, and gives a green, yellow or red verdict against that person's daily targets.

The vision model only names foods and estimates portions. Nutrition numbers come from the food table, and the verdict comes from plain rules code that a clinician can review. The app gives no insulin doses, medication advice or diagnosis.

**Status: milestones M0 to M9 are built (M9: the redesign). M8's tools are ready (accuracy benchmark, "wrong result" reports, pilot measures, pilot hosting); the benchmark itself needs 100 weighed meal photos, a dietitian and an Anthropic API key, and the pilot needs a server (see the M8 section).**

- The database has every table from section 4 of the spec.
- The food table holds 202 Pakistani foods with Urdu and Roman Urdu names and local portions. **All values are draft estimates, marked unverified, waiting for dietitian review** (see `data/README.md`).
- `GET /v1/foods/search` finds foods in English, Urdu or Roman Urdu, and copes with spelling variants and typos.
- Sign-in uses a 6-digit code sent by email. Access tokens last 15 minutes; refresh tokens last 30 days and change on every use.
- `PUT /v1/me/profile` saves the profile and calculates daily targets and meal budgets from `config/rules.yaml` (draft numbers until a clinician approves them). Values from the user's clinician can replace any single target.
- Under-18 and pregnant users can save a profile but get no targets, with a message to ask their doctor.
- `POST /v1/meals/manual` logs a meal and gives a green, yellow or red verdict with up to two reasons in numbers, one swap, the insulin note and the safety footer, in English, Urdu or Roman Urdu. The rules are plain code driven by `config/rules.yaml`, `config/swaps.yaml` and `config/messages.yaml`.
- The diary (`GET /v1/meals`, `DELETE /v1/meals/{id}`) and daily and weekly summaries (`/v1/summary/day`, `/v1/summary/week`) are ready for the app screens.
- `POST /v1/scans` takes a meal photo, removes its metadata, asks the vision model to name the foods (from the food table only), and returns a draft with portions and "check this" flags. `POST /v1/scans/{id}/confirm` logs the checked meal and gives the verdict. Out of the box the model is a **fake** that gives the same answer for every photo; set `VISION_PROVIDER=anthropic` to use Claude.
- The Android app (Flutter) has the seven screens from section 9: welcome and email sign-in, profile setup, home, camera, confirm with portion steppers, result, and diary. **It was written without running Flutter** (the build workspace could not reach the Flutter SDK); its first real run is GitHub CI and your phone. Report any error and it will be fixed.

- **Local fit (M6):** every screen in English, Urdu (right to left) and Roman Urdu, switchable in settings. Ramadan mode (offered once when Ramadan starts, by the Umm al-Qura calendar) turns meals into suhoor, iftar and night snack, with iftar swaps and a fixed note to talk to a doctor before fasting on insulin or tablets. Without internet the app still opens, searches its saved copy of the food table, and keeps photos and meals on the phone until it can send them. **The Urdu and Roman Urdu wording is a draft for a native speaker to review.**
- **Hardening and admin (M7):** users can download all their data and delete their account from the app's settings. Photos are encrypted before they are stored (on disk or in a private S3 bucket) and deleted after 30 days. Production answers only over HTTPS, with security headers and per-IP limits on sign-in. A password-protected page at `/admin` lets the dietitian edit, add and verify foods; changes reach the app at once. `SECURITY.md` is the penetration checklist: most of it is checked by tests on every push, the rest are steps for the launch server.
- **Benchmark and pilot (M8):** `benchmark/` holds the section 12 accuracy test: weighed meals, the dietitian's verdicts and a runner that scores the app against the five targets and names the weakest foods. The result screen has a **Wrong result?** button (with consent) feeding a review queue on the admin page, which also shows the pilot's weekly measures. `DEPLOY.md` puts the server online with HTTPS for the pilot and builds the app the pilot users install.
- **Redesign (M9):** a new look with a bottom bar (Home, Diary, Scan, Progress, Me). Home has a **Daily / Weekly** switch for calories (weekly: Monday to Sunday, what is left shared over the remaining days; carbs stay daily), the next meal's budget, today's meals and the week's bars. After a scan, every food shows its calories, carbs, protein and fat, and the result screen adds a food-by-food table. A food the app does not recognise can be **typed in with its own values** and is kept in **My foods**; the user can send it to the dietitian's new **Users' foods** admin page. A **Progress** screen shows the week or the last four weeks.

See `DECISIONS.md` for assumptions and open questions.

## Quick start (one command)

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine with Compose).

```bash
cp .env.example .env        # optional for local use; needed before any real deploy
docker compose up --build
```

This starts PostgreSQL 16, applies migrations, imports the food table if it is empty, and starts the API on port 8000.

- Health check: http://localhost:8000/v1/health returns `{"status":"ok","database":"ok",...}`
- API docs: http://localhost:8000/docs

Run the backend tests inside Docker:

```bash
docker compose --profile test run --rm tests
```

## Local development without Docker

You need Python 3.12 or newer and PostgreSQL 16.

```bash
# 1. Databases (once)
createuser -P desiplate          # password: desiplate (or match your .env)
createdb -O desiplate desiplate
createdb -O desiplate desiplate_test

# 2. Python packages
cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cd ..

# 3. Run
cp .env.example .env
make dev        # applies migrations, imports foods if empty, serves on http://localhost:8000
make test       # lint, OpenAPI check and tests
```

Without `make`, run the commands listed in the `Makefile`.

## Phone app (Flutter)

You need the [Flutter SDK](https://docs.flutter.dev/get-started/install) and Android Studio (for the Android SDK and an emulator), or an Android phone with USB debugging on.

```bash
make mobile-init    # once: flutter create + tool/patch_android.dart (internet permission,
                    # no Android backup of tokens, Android 8.0+, plain HTTP in debug only)
make mobile-test    # analyze and tests
make mobile-run     # runs on the emulator, talking to http://10.0.2.2:8000
```

Without `make`: `cd mobile`, `flutter create --platforms=android --org pk.desiplate --project-name desiplate .`, then `dart run tool/patch_android.dart`, then `flutter run`.

On a real phone on the same Wi-Fi, use your computer's network address, for example:

```bash
cd mobile && flutter run --dart-define=API_BASE_URL=http://192.168.1.20:8000
```

With `OTP_DELIVERY=console` the sign-in code appears in the API log: `docker compose logs api | grep "sign-in code"`.

### How the app is tested

- `test/models_test.dart` reads **real API responses** saved in `test/fixtures/`. `backend/tests/test_app_contract.py` fails when the API's responses no longer match those files, and checks that every field the app reads exists. After a deliberate API change, refresh them with `cd backend && EXPORT_APP_FIXTURES=1 python -m pytest tests/test_app_contract.py`.
- `test/api_client_test.dart`: tokens, refresh on expiry, sign-out when refresh fails, errors, the 202 upload and polling.
- `test/screens_test.dart`: consent before sign-in, home numbers, steppers on the confirm screen, the result screen's badge, range, notes and save, and removing a meal from the diary.
- `test/flow_test.dart`: first launch to a saved meal, through all screens, against a fake backend.
- `test/i18n_test.dart`: every text key in all three languages with its placeholders, English fallback, Urdu right to left and Roman Urdu left to right.
- `test/normalize_test.dart`: the phone's search normalisation gives the server's answers (`test/fixtures/normalize_cases.json`).
- `test/offline_test.dart`: the offline queue (send later with the right day, waiting longer after each failure, refused meals, photos still analysing, surviving a restart) and the food cache (ETag, offline search in three scripts).
- `test/m6_screens_test.dart`: Ramadan mode and its once-a-year offer, changing language, queuing a photo and a manual meal without internet, the "ready to check" notice, opening offline, and signing out with meals not sent.
- `test/m7_screens_test.dart`: downloading your data through the share sheet, deleting the account (asks first, clears the server and the phone), and both buttons off without internet.
- `test/m9_test.dart`: the weekly budget sums, the Daily / Weekly switch, the bottom bar, nutrition on the check and result screens, typing in a food that was not recognised, numbers that do not add up, Progress and My foods.
- `test/m8_report_test.dart`: the **Wrong result?** sheet needs a reason and consent, sends once and thanks; a report from a scan carries the scan and the checked items.

UI text lives in `mobile/assets/i18n/{en,ur,ur_roman}.json`. To add a text: add the key to all three files, then run `python3 tool/gen_strings.py` in `mobile/` to regenerate the getters in `lib/strings.dart`. The backend suite checks the files match.

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request once the code is on GitHub:

1. **Backend:** ruff lint and format checks, an `openapi.yaml` freshness check, and pytest against PostgreSQL 16.
2. **Mobile:** `flutter analyze` and `flutter test`.
3. **Compose:** `docker compose up --build`, the health check, and the tests inside Docker.

To turn it on, create an empty GitHub repository and push this folder:

```bash
git init && git add . && git commit -m "M0: project setup"
git branch -M main
git remote add origin https://github.com/<you>/desiplate.git
git push -u origin main
```

## Project layout

```text
backend/            FastAPI app, Alembic migrations, tests, Dockerfile
  app/core/         settings, fixed value sets and the shared error format
  app/db/           database base classes and sessions
  app/models/       database tables (section 4)
  app/auth/         email codes, tokens and the signed-in user check
  app/targets/      daily target calculator, eligibility, profile service
  app/rules/        config loading and the verdict engine (engine.py)
  app/meals/        meal logging, diary and daily summaries
  app/vision/       photo checks, the vision model clients, turning answers into drafts
  app/scans/        scan upload, polling and confirm
  app/foods/        food importer, text normalisation and search
  app/admin/        the dietitian's food-table page at /admin (templates, sign-in)
  app/account/      data export and account deletion
  app/jobs/         purge.py: deletes old photos, codes and tokens
  app/benchmark/    the accuracy benchmark: dataset checks, runner, scoring, report
  app/reports/      "wrong result" reports
  app/foods/mine.py My foods: foods a user types in with their own values (M9)
  app/schemas/      API response shapes
  app/api/v1/       routes under /v1
  alembic/          database migrations
  db-init/          creates the test database inside Docker
  scripts/          export_openapi.py, scan_folder.py (run a folder of photos), admin_password.py, new_secrets.py
  tests/            pytest suite
mobile/             Flutter app (Android first)
  lib/api/          API client, data models, secure token storage
  lib/screens/      the seven screens of section 9, plus settings
  lib/offline/      offline queue and the food table kept on the phone
  lib/search/       the server's search normalisation, ported to Dart
  lib/storage/      files in the app's private storage
  lib/strings.dart  UI text lookups; the text itself is in assets/i18n/*.json
  lib/theme.dart    the look: colours, fonts, cards (M9)
  lib/budget.dart   the weekly calorie budget, Monday to Sunday (M9)
  assets/fonts/     Plus Jakarta Sans and its licence (OFL)
  assets/i18n/      UI text in English, Urdu and Roman Urdu
  test/fixtures/    real API responses the app tests read
  tool/             patch_android.dart (run once after flutter create), gen_strings.py
config/             rules.yaml (clinical numbers), swaps.yaml, messages.yaml (verdict wording in 3 languages); draft until reviewed
prompts/            vision_system.txt: the vision model's instructions (section 6)
schemas/            vision_response.json: the shape the model's answer must have
data/               food table CSV and portion unit labels (see data/README.md)
openapi.yaml        generated API description; regenerate with `make openapi`
DECISIONS.md        assumptions and open questions, per milestone
SECURITY.md         penetration checklist: automated tests and launch steps
DEPLOY.md           putting the pilot online (VPS, HTTPS, release app)
benchmark/          the section 12 accuracy benchmark: data templates, food codes, results
deploy/Caddyfile    HTTPS for the pilot server
```

## Environment variables

All settings come from environment variables or a `.env` file at the repository root. `.env.example` lists every one. Never commit `.env`.

| Variable | Used from | Meaning |
| --- | --- | --- |
| `APP_ENV` | M0 | `development`, `test` or `production`. Production refuses to start with the default `JWT_SECRET` |
| `DATABASE_URL` | M0 | PostgreSQL connection for the app |
| `TEST_DATABASE_URL` | M0 | PostgreSQL connection for tests (a separate database) |
| `POSTGRES_PASSWORD` | M0 | Database password used by Docker Compose |
| `JWT_SECRET` | M2 | Signing key for sign-in tokens. Production needs 32+ characters |
| `OTP_DELIVERY` | M2 | `console` prints sign-in codes to the API log (development only); `smtp` emails them. Production refuses `console` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | M2 | Email server for sign-in codes when `OTP_DELIVERY=smtp` |
| `VISION_PROVIDER` | M4 | `fake` (same answer for every photo; development only) or `anthropic`. Production refuses `fake` |
| `VISION_MODEL`, `ANTHROPIC_API_KEY` | M4 | Claude model name (for example `claude-sonnet-5-5`; check docs.claude.com) and API key. Backend only, never in the app |
| `VISION_EFFORT` | M8 | How hard the model thinks before naming the foods: `low` (default, quick and cheap), `medium` or `high` |
| `SCAN_SYNC_WAIT_SECONDS` | M4 | How long an upload waits for the model before answering `202` (default 12) |
| `SCANS_PER_DAY` | M4 | Scans allowed per user per day (default 30) |
| `IMAGE_DIR` | M4 | Folder for meal photos (default `var/images`; `/srv/var/images` in Docker) |
| `IMAGE_ENCRYPTION_KEY` | M7 | 32-byte key (base64) that encrypts photos. Production refuses the development key. Make one with `python -m scripts.new_secrets`; losing it makes stored photos unreadable |
| `IMAGE_STORE` | M7 | `local` (the folder above) or `s3` (a private bucket) |
| `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_REGION` | M7 | The bucket when `IMAGE_STORE=s3` (AWS, Cloudflare R2, DigitalOcean Spaces, MinIO) |
| `IMAGE_RETENTION_DAYS` | M7 | Photos are deleted this many days after the scan (default 30) |
| `PURGE_INTERVAL_HOURS` | M7 | How often the API deletes old photos, codes and tokens (default 6; 0 = only `python -m app.jobs.purge`) |
| `ADMIN_USERS` | M7 | Accounts for `/admin`: `name:hash`, comma-separated, made with `python -m scripts.admin_password NAME`. Empty: the page is off |
| `FORWARDED_ALLOW_IPS` | M7 | Address of the reverse proxy whose `X-Forwarded-Proto` the API trusts (default `127.0.0.1`) |
| `SIGNUP_ALLOWLIST` | M8 | Pilot invite list: emails or `@domain`, comma-separated. Only they can create an account; empty means anyone |
| `DOMAIN` | M8 | The pilot server's address for `docker-compose.prod.yml` (see `DEPLOY.md`) |
| `IP_CODE_REQUESTS_PER_HOUR`, `IP_CODE_CHECKS_PER_10_MIN`, `IP_REFRESHES_PER_10_MIN`, `ADMIN_SIGN_INS_PER_15_MIN` | M7 | Per-IP limits (defaults 20, 30, 60, 10) |

## M8: real photo recognition, the benchmark and the pilot

**1. Use the real vision model on your computer.** In the `desiplate` folder, make your settings file once (Command Prompt): `copy .env.example .env`. Open `.env` in Notepad and set:

```
VISION_PROVIDER=anthropic
VISION_MODEL=claude-sonnet-5-5
ANTHROPIC_API_KEY=sk-ant-...your key...
```

(Create the key at console.anthropic.com → API keys; check docs.claude.com for current model names.) Restart the server: stop it with Ctrl+C, then `docker compose up --build`. Scans on the phone now recognise the real food. Each scan costs a little; the key stays on the server, never in the app.

**2. The accuracy benchmark.** Follow `benchmark/README.md`: photograph and weigh at least 100 meals, fill `benchmark/meals.csv` and `benchmark/components.csv`, have the dietitian add the expected verdicts, then `docker compose --profile tools run --rm benchmark --check` and, when it is clean, `docker compose --profile tools run --rm benchmark`. The report in `benchmark/results/…/summary.md` shows each section 12 target as met or not, the weakest foods and the worst meals. Fix the food table on the admin page, re-score free with `--reuse-answers`, and write a plan for each target still missed (section 13, M8).

**3. "Wrong result" reports.** On the result screen, **Wrong result?** asks what looks wrong, an optional comment and consent, then sends the meal (and photo) for review. On the admin page, **Reports** lists them for the weekly review with the dietitian; **Pilot** shows the section 12 pilot measures per week.

**4. The pilot.** `DEPLOY.md` puts the server online with HTTPS and an invite list, and builds the app file for the 20 to 30 pilot users.

## Security and deployment (M7)

Read `SECURITY.md` first: its manual list is what must be done on the real server. In short:

1. **Secrets.** In `backend/`, run `python -m scripts.new_secrets` and put the two lines in the server's `.env` (never in git). Keep a safe offline copy of `IMAGE_ENCRYPTION_KEY`.
2. **Admin accounts.** `docker compose run --rm api python -m scripts.admin_password dietitian` asks for a password (12+ characters) and prints `ADMIN_USERS=dietitian:…`. Add it to `.env` and restart: `docker compose up -d`.
3. **HTTPS.** Put a reverse proxy in front of the API. With [Caddy](https://caddyserver.com), which gets certificates by itself, the whole `Caddyfile` is:

   ```
   api.example.pk {
       reverse_proxy 127.0.0.1:8000
   }
   ```

   Set `APP_ENV=production` and `FORWARDED_ALLOW_IPS` to the proxy's address, and keep port 8000 closed to the internet.
4. **Database.** Use a managed PostgreSQL with encryption at rest and encrypted backups, or an encrypted disk.
5. **Clean-up.** Old photos, codes and tokens are deleted every 6 hours by the API itself. `docker compose exec api python -m app.jobs.purge` runs it now.

## M7 demo script (admin page and your data)

1. **Admin account.** `docker compose run --rm api python -m scripts.admin_password dietitian`, put the printed line in `.env`, then `docker compose up -d`.
2. **Edit a food.** Open http://localhost:8000/admin and sign in. Search **chawal**, open *Plain white rice*, change carbs from 28 to 26, tick **Verified by a dietitian**, add `bhaat` under other Roman Urdu names, and save. Try a wrong value too (sugar 40): nothing is saved and the problem is listed.
3. **See it in the app.** In the app, add a meal without a photo and search **bhaat**: plain rice appears with 26 g carbs and no "estimate" tag. The food's admin page shows the change in its history.
4. **Your data.** In the app, **Menu → Settings → Download my data** opens the share sheet with `desiplate-my-data.json`. **Delete my account** asks first, then signs out; signing in again with the same email starts a new, empty account.
5. **Security checks.** `make test` runs the automated half of `SECURITY.md` (`tests/test_security.py`, `tests/test_admin.py`).

## M6 tester script (Urdu, Ramadan, offline)

Run the backend and the app as for M5, signed in with a profile.

1. **Urdu:** on the welcome screen (or **Menu → Settings → Language**) choose اردو. Every screen should read right to left: the back arrow on the right, text right-aligned. Note any word that reads wrong; that goes to the reviewer (Q13). Try Roman Urdu too.
2. **Ramadan:** **Menu → Settings → Ramadan mode** on. Home shows the note about fasting; the camera offers Sehri, Iftar and Raat ka snack. Log a normal iftar (3 dates, a plate of pakoras, a glass of Rooh Afza): for an average adult it is green, because iftar gets 45% of the day, and it carries the fasting note. Then log a heavy one (about 12 dates, 300 g pakoras, two glasses of Rooh Afza): it turns red and suggests "Open your fast with 2 or 3 dates, not more, and a glass of water." To see the once-a-year offer, set the phone's server date into Ramadan, or ask for a test build.
3. **Offline:** with the app open, switch on airplane mode. Scan a meal: "No internet. Saved on this phone…" appears and the meal shows under **Saved on phone** with a clock. Add a meal without a photo: search still finds foods (a cloud icon says it is the phone's copy). Close and reopen the app: it opens with an offline banner. Switch airplane mode off and bring the app to the front: manual meals go to the diary; the photo is analysed and a **Ready to check** notice appears. Tap **Open**, check, save.
4. **Sign out** from settings while a meal waits: it warns that the meal will be deleted.

## M5 tester script (first launch to saved meal in under 3 minutes)

Run the backend (`docker compose up --build`) and the app on a phone (`make mobile-run`, or the real-phone command above). Give the phone to someone who has not seen the app, start a timer, and ask them to:

1. Choose a language, read the notice, tick the box, enter an email, and type the code (read it from the API log for them).
2. Fill in the four profile steps and tap **Start** on the targets page.
3. Tap **Scan meal**, take a photo of any plate, check the foods (try the + and − buttons), tap **Get result**, then **Save to diary**.

Stop the timer when "Saved to your diary" appears. The M5 target is under 3 minutes. Note where they hesitated; those notes shape M6.

## M4 demo script

With the reference profile saved (M2 demo), in http://localhost:8000/docs:

1. `POST /v1/scans` with any photo and `meal_type=lunch`. With the fake model the draft is always 2 roti and a katori of chicken karahi, the karahi flagged `size_uncertain`.
2. `POST /v1/scans/{id}/confirm` with the draft items unchanged (each with its `scan_item_id`): the verdict says it is an **estimate** and gives a calorie range, because a flagged item was left unchanged.
3. Upload again, change the karahi grams in the confirm body: no longer an estimate.
4. Confirm the same scan twice: the second answers `already_confirmed`.

### Trying real photos with Claude

1. Put your Anthropic API key in `.env`: `VISION_PROVIDER=anthropic`, `VISION_MODEL=claude-sonnet-5-5` (check docs.claude.com for current names), `ANTHROPIC_API_KEY=...`.
2. Put 20 or more meal photos in a folder and run, from `backend/`:
   `python -m scripts.scan_folder ~/meal-photos --out results.csv`
3. `results.csv` has one row per photo: the foods and grams found, flagged items, calories, carbs, sugar and the verdict for the reference user. Nothing is added to anyone's diary. Compare it with what was really on the plate; this is the start of the section 12 benchmark (M8).

Each scan sends the photo and the food list (about 200 lines, cached) to Claude. Check current prices on docs.claude.com before running large batches.

## M3 demo script

Sign in and save the reference profile as in the M2 demo, then in http://localhost:8000/docs:

1. `POST /v1/meals/manual` with `{"meal_type":"lunch","items":[{"food_code":"roti_wheat","portion_unit":"roti","portion_count":2},{"food_code":"chicken_karahi","portion_unit":"katori"}]}`: **green**, "44 g carbs of your 89 g lunch target".
2. The same with `{"food_code":"biryani_chicken","portion_unit":"plate_large"}`: **yellow**, "99 g carbs, 10 g over your lunch target", swap "Halve the rice and add daal or a vegetable curry."
3. A snack of `{"food_code":"lassi_sweet","portion_unit":"glass"}`: **red** on the sugar rule, swap "Switch to chai or lassi without sugar." A katori of `fruit_chaat` is green: fruit is not held to the sugar rule.
4. Add `"save": false` to any of these to see the verdict without logging it.
5. Change the profile language to `ur` and run `GET /v1/meals`: the same meals come back worded in Urdu.
6. `GET /v1/summary/day` and `GET /v1/summary/week`: totals, what is left of the day, and green, yellow and red counts.
7. In `config/rules.yaml` change `meal_red_above_pct` from 130 to 110 and restart the API: the large biryani turns red, with no code change.

## M2 demo script

With `docker compose up --build` running (`OTP_DELIVERY=console`, so codes appear in the API log):

1. Ask for a code:
   `curl -X POST localhost:8000/v1/auth/otp/request -H 'content-type: application/json' -d '{"email":"you@example.com"}'`
2. Find the code in the log: `docker compose logs api | grep "sign-in code"`.
3. Sign in (a new user must accept the privacy notice):
   `curl -X POST localhost:8000/v1/auth/otp/verify -H 'content-type: application/json' -d '{"email":"you@example.com","code":"123456","consent":true}'`
   Copy `access_token` from the answer.
4. Save a profile: open http://localhost:8000/docs, press **Authorize**, paste the token, then run `PUT /v1/me/profile` with birth year 40 years ago, male, 175 cm, 80 kg, moderate, type2, maintain. You get 2633 kcal, 296 g carbs and a lunch budget of 790 kcal and 89 g carbs (the section 12 example).
5. Run `PUT /v1/me/targets` with `{"carbs_g_day": 150}`: carbs become 150 g; everything else stays calculated.
6. Change the birth year to 16 years ago: `eligibility.eligible` turns `false` and the targets disappear.
7. Call food search without the token: you get `401`.

## M1 demo script

Food search needs a signed-in user since M2: use the **Authorize** button at http://localhost:8000/docs (see the M2 demo above).

1. `docker compose up --build`. The log shows `Imported 202 foods`.
2. Search for `chawal`: the first result is `rice_plain`, with portions (small, medium and large plate, katori, serving spoon).
3. Try `q=چاول` and `q=rice`: the same food comes first.
4. Add `&lang=ur` to any search: names and portion labels come back in Urdu.
5. Try a typo, `q=biryni`: chicken biryani comes first.
6. Try `q=chai`: chai with sugar comes first, because an ambiguous word points to the stricter choice.
7. Edit a value in `data/foods_seed.csv`, then run `docker compose exec api python -m app.foods.seed`: the change shows up in the next search.

## M0 demo script

1. `docker compose up --build` and wait for `Uvicorn running on http://0.0.0.0:8000`.
2. Open http://localhost:8000/v1/health: you see `"status":"ok"` and `"database":"ok"`.
3. Open http://localhost:8000/v1/anything: you see `{"error":{"code":"not_found","message":"Not Found"}}`, the one error format every route uses.
4. Stop the database (`docker compose stop db`) and reload the health page: you see `"status":"degraded"` with HTTP 503. Start it again with `docker compose start db`.
5. `docker compose --profile test run --rm tests`: all tests pass.

## Seed scripts

| Command | What it does |
| --- | --- |
| `make seed-check` | Checks `data/foods_seed.csv` and lists every problem by row; imports nothing |
| `make seed` | Imports or updates the food table. Foods removed from the CSV become inactive |
| `docker compose exec api python -m app.foods.seed` | The same, inside Docker |

| `python -m app.foods.seed --overwrite-admin-edits` | Also replaces foods changed in the admin page (normally they are kept) |

The API container imports the food table on start only when the table is empty, so a dietitian's later edits are never overwritten by a restart. `make seed` also leaves foods changed in the admin page alone. To keep the reviewed values in the repository, use **Download CSV** on the admin page and save it as `data/foods_seed.csv`.

## Medical safety

DesiPlate is a nutrition guide and food diary, not a medical device. It must never suggest insulin doses, change medicines, diagnose, or tell anyone to skip a meal or medicine. Clinical thresholds live in `config/` and must be signed off by a clinician before launch.
