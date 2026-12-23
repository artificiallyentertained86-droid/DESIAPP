# Decisions and assumptions

This file records choices made where the build spec is silent, plus open questions for the product owner. Newest milestone at the top.

## M9: Redesign, weekly calories and My foods

Asked for by the product owner after M8 (23 December 2026): a more attractive, easier layout; a switch between daily and weekly calorie budgets; calories, carbs, protein and fat for every scanned meal; and a way to type in a food the app does not recognise. The design was agreed on a design canvas first. The owner's answers: carbs stay daily in weekly mode, the week runs Monday to Sunday, typed foods are saved for reuse.

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D9.1 | **My foods.** A food the user types in is stored as a row in `foods` with `owner_id` set: name (same text in all three name fields), food group, one portion (the user's serving word and its weight), and values per 100 g worked out from what they typed for that serving. Only its owner can search, cache, log or remove it; another user gets `unknown_food` or 404. The vision model, the seed importer, the benchmark and the admin food table use shared foods only. Removing one hides it; meals already saved keep it | Reusing the food table means search, the phone's offline copy, scans, reports and the diary work unchanged |
| D9.2 | The server refuses typed values that cannot be right: more than 950 kcal per 100 g, carbs + protein + fat + fibre heavier than the food, sugar above carbs, or calories more than half (and 60 kcal) away from carbs × 4 + protein × 4 + fat × 9 + fibre × 2. The app shows a gentler check (15% or 25 kcal, as the importer) and still lets the user save. 30 new foods a day, 300 kept | Packet labels round their numbers; typing mistakes like 1500 for 150 should not reach a verdict |
| D9.3 | Typed foods are the user's values, not estimates of ours: no "estimated" tag, `has_estimated_foods` ignores them, and the result screen marks them "your food". With the user's tick (on by default), the food goes to a new admin page, **Users' foods**, with a short user code and never the email; the dietitian adds it to the shared table by hand if it belongs there and marks it reviewed | The dietitian decides what enters the shared table |
| D9.4 | **Daily or weekly.** A per-user setting (`calorie_period`, "day" or "week") switches the home dashboard. Weekly: the target is 7 × the daily calories, the week runs Monday to Sunday, and what was not eaten by the end of yesterday is shared evenly over the days left, today included ("today's share"). Carbs, sugar and every meal's verdict stay daily and per meal in both views. `/summary/week` accepts an end date up to 7 days ahead so the app can ask for the week ending this Sunday | Owner's choice; blood sugar responds to each meal, not to a weekly average |
| D9.5 | Every meal item now returns protein, fat and fibre besides calories, carbs and sugar (the food table always held them). The check screen works out each food's calories, carbs, protein and fat on the phone as the amount changes, with the same oil rule (D3.6); the result screen shows the server's own numbers. The next-meal card also says roughly how many roti the carbs equal, from the roti row of the food table | Asked for: total calories, fat, carbs and protein for the serving |
| D9.6 | The look: deep green, saffron for Scan, a warm off-white background, large rounded cards, Plus Jakarta Sans for English and Roman Urdu (four weights bundled, SIL Open Font License in `assets/fonts/OFL.txt`); Urdu keeps the phone's Naskh font. A bottom bar holds Home, Diary, Scan, Progress and Me | Agreed design; bundled fonts work offline |
| D9.7 | The Progress screen (this week Monday to Sunday, or the last four weeks) is worked out on the phone from the diary (`GET /meals` with dates): days within the carb target, days in a row, carbs per day against the daily target, the green/yellow/red mix, daily averages, carbs by food group and the newest red (else yellow) meal with its swap | No new server work; the diary already has every number |
| D9.8 | The daily tip on home rotates six short tips. They are **draft wording** for the clinician to approve (Q23); the card says "Tip of the day", not "from your dietitian", until then | Health advice needs a clinician's sign-off |
| D9.9 | **The app half of M9 was also written without running Flutter** (as D5.1). Its first real run is GitHub CI and the phone | Network limits of the build workspace |

### Open questions

| # | Question | Needed by |
| --- | --- | --- |
| Q23 | Does the clinician approve the six daily tips (`tip1` to `tip6` in `mobile/assets/i18n/*.json`), and should the dietitian write more? | Before the pilot |
| Q24 | Should a typed food the dietitian adds to the shared table replace the user's own copy in their search? | After the pilot |

## M8: Benchmark and pilot

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D8.1 | The benchmark kit lives in `benchmark/`: `meals.csv` (one row per meal: id, photo, meal type, home or restaurant, the dietitian's expected verdict), `components.csv` (one row per weighed food: meal id, food code, grams, oil level) and `profile.yaml` (the reference person the dietitian judges for). Plain CSV, so Excel or Google Sheets can fill it | Section 12: weigh every component; a dietitian records the expected verdict for a reference profile |
| D8.2 | The reference profile defaults to the spec's first test case (man, 40, 80 kg, 175 cm, moderate activity, type 2, maintain, no insulin). Each meal is judged as if it were the only meal that day. The clinician may change `profile.yaml` before the run | Section 12: "the clinician confirms or changes these targets" |
| D8.3 | The runner sends each photo through the same code the app uses (photo preparation, model call with one retry, food mapping, portion conversion, flags, the ×1.25 uncertainty, the rules engine) and confirms the draft **unchanged**. Nothing goes into any diary | Section 12, step 3: "without edits" |
| D8.4 | The truth for each meal is the rules engine applied to the **weighed** components. The report shows two agreements: app versus dietitian (the target), and truth versus dietitian. When the second is low, the rules or targets need the clinician, not the photo model | Separates "the model misjudged the plate" from "the rules disagree with the dietitian" |
| D8.5 | Food identified correctly = share of weighed components whose food code the model found (each found food can match one component). A near miss in the same category (for example chicken karahi for chicken qorma) is reported separately but does not count | Section 12, measure 1; near misses matter less for nutrition but are still wrong foods |
| D8.6 | Calorie error per meal = \|app kcal − weighed kcal\| ÷ weighed kcal. The report gives the median and the 90th percentile | Section 12, measures 2 and 3 |
| D8.7 | "Red meals shown as green" is counted among the meals the dietitian marked red (the stricter reading). The share among all meals is shown too | Section 12, measure 5: the harmful mistake; the stricter reading is safer |
| D8.8 | Every share is shown with a 95% range (Wilson interval), and a target counts as met only when the measured value meets it; the range shows how much 100 meals can tell | With 100 meals, one meal is one percentage point; small groups (red meals) are uncertain |
| D8.9 | Each run saves the model's raw answers. `--reuse-answers` scores again without calling the model (free): use it after changing the food table or rules. A new prompt or model needs a fresh run | Section 12, step 4: keep the dataset to re-run; the API costs money |
| D8.10 | The report lists the weakest foods (most often missed, largest portion error) so the dietitian and the prompt can be fixed where it matters | Section 13, M8: fix the weakest foods and prompts |
| D8.11 | "Wrong result" reports: the result screen has a **Wrong result?** button. The user picks what looks wrong (food, amount, verdict, other), may add a comment, and must tick consent to share the photo and meal with the review team. The server stores a snapshot it recomputes itself (items, totals, verdict, rules version); it never trusts numbers sent by the phone | Section 12, pilot: "with the user's consent" |
| D8.12 | A reported photo is kept past the 30-day deletion until the report is reviewed, and at most 90 days. Deleting the account deletes the reports and photos too | Reviewers need the photo; retention stays bounded |
| D8.13 | The admin page gets **Reports** (open first, photo, items, verdict, the user's words, a review note, mark reviewed) and **Pilot** (the section 12 measures per week, CSV download). Reports show no email, only a short user code | The weekly review needs no identity |
| D8.14 | Pilot measures: active users and scans per week; share of scanned items the user changed (food or grams) before saving; time from upload to saved meal (median); share of users who scan in their fourth week. Computed from data already stored, no tracking added to the app | Section 12, pilot tracking |
| D8.15 | An optional invite list (`SIGNUP_ALLOWLIST`: emails or `@clinic-domain.pk`, comma-separated) limits who can create an account. Existing accounts always sign in. Empty means open | A closed pilot of 20 to 30 people from named clinics |
| D8.16 | Pilot hosting: `docker-compose.prod.yml` adds Caddy (automatic HTTPS) in front of the API, keeps the database private, and reads secrets from `.env`. The pilot app is a release APK built with the server's https address and shared directly with the pilot users (no Play Store yet) | Section 11 HTTPS; the quickest safe way to reach 20 to 30 phones |
| D8.17 | `tool/patch_android.dart` also removes the sample `test/widget_test.dart` that `flutter create` adds, because it refers to a class our app does not have | Found during the phone test |
| D8.18 | The Claude call asks for JSON output that follows `schemas/vision_response.json` (`output_config.format`), not a forced tool: Claude Sonnet 5.5 refuses forced tool use with a 400 error, found in the first real scan. The schema sent to the model drops keywords it does not accept (minimum, maximum, maxItems, lengths) and asks for every field, using null where one does not apply; a choice that may be empty is sent as "one of these words, or null" (anyOf), because the API refuses an enum beside a type list (found on the second real scan); the backend still checks every answer against the full schema. Effort is `VISION_EFFORT` (default low) and max_tokens is 8000, since the model thinks before answering | Anthropic docs: forced tool use is not supported on Sonnet 5.5; structured JSON output is the supported way to get a fixed JSON shape |

### Open questions

| # | Question | Needed by |
| --- | --- | --- |
| Q19 | Does the clinician accept the five targets in section 12 and the reference profile in `benchmark/profile.yaml`? | **Answered 2026-12-22: accepted as written.** |
| Q20 | Which server will host the pilot (a VPS in Pakistan or nearby, for example), and which domain name? | Before the pilot |
| Q21 | Which clinic(s) and how are pilot users invited (email list for `SIGNUP_ALLOWLIST`)? | Before the pilot |
| Q22 | Budget for the vision model: about 100 benchmark photos plus pilot use (roughly 25 people × 3 scans a day × 28 days ≈ 2,100 scans) | Before the benchmark run |

## M7: Hardening and admin

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D7.1 | `DELETE /v1/me` deletes the user row (profile, targets, meals, scans, tokens and summaries go with it through the database's cascade rules), that email's sign-in codes, and every stored photo. Older audit events stay with the user link removed. It needs no extra confirmation from the API; the app asks first | Section 11, item 6. The access token lives only 15 minutes |
| D7.2 | `GET /v1/me/export` returns one JSON file: account, profile, targets, settings, every meal with items and verdicts, and scans with their food lists. It holds no photos (they are deleted after 30 days anyway) and no sign-in codes or tokens | Section 11, item 6; a readable file is enough for a user to keep or move their data |
| D7.3 | Audit events now: `sign_in`, `refresh_token_reuse`, `clinician_targets_changed` (which targets, never the values), and new in M7 `data_exported`, `account_deleted` (counts only), `admin_sign_in`, `admin_sign_in_failed`, `food_created`, `food_edited` (field, old and new value; foods are not personal data) | Section 11, item 7; the audit log must not become a second copy of health data |
| D7.4 | Photos are encrypted before they are stored (AES-256-GCM, key in `IMAGE_ENCRYPTION_KEY`). Production refuses to start with the development key. Photos saved before M7 (unencrypted) can still be read | Section 11, item 1: storage encrypted at rest whatever the host offers |
| D7.5 | `IMAGE_STORE=s3` keeps photos in a private S3-compatible bucket (AWS, Cloudflare R2, MinIO, DigitalOcean Spaces), still encrypted by the app first; `local` (the default) keeps the Docker volume | Closes D4.7; any provider works |
| D7.6 | Photos are deleted 30 days after the scan (`IMAGE_RETENTION_DAYS`). The scan row and the model's food list stay for audits; they hold no photo and no personal details. Used sign-in codes older than a day and refresh tokens expired more than 30 days ago are deleted too. The API runs this every 6 hours (`PURGE_INTERVAL_HOURS`, 0 = off) and `python -m app.jobs.purge` runs it once | Section 4 retention; data kept only as long as needed |
| D7.7 | In production, a request that did not arrive over HTTPS gets `400 https_required` (except `/v1/health`), and every answer carries HSTS. TLS ends at a reverse proxy (Caddy or nginx); uvicorn trusts its `X-Forwarded-Proto` only from `FORWARDED_ALLOW_IPS` | Section 11, item 1; the API never sends health data in clear text |
| D7.8 | Every answer carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and `Cache-Control: no-store` (personal data must not sit in shared caches). Admin pages add a strict Content-Security-Policy (no inline scripts, no outside sources). No CORS headers are sent: only the phone app and the admin page (same site) call the API | Standard web hardening |
| D7.9 | Per-IP limits, kept in memory per server process: code requests 20 per hour, code checks 30 per 10 minutes, token refresh 60 per 10 minutes, admin sign-in 10 per 15 minutes; an admin name is locked for 15 minutes after 5 wrong passwords. Answers `429 rate_limited` | Section 11, item 2. Per-email limits (D2.x) stop one inbox being flooded; per-IP limits stop one machine trying many inboxes. With several servers, a shared store is needed (Q17) |
| D7.10 | `POST /v1/meals/manual` accepts an optional `client_ref`. The same `client_ref` from the same user returns the meal already saved instead of saving it twice. The app's offline queue sends its own entry id | Closes Q12 |
| D7.11 | The dietitian's admin page is at `/admin`. Accounts come from `ADMIN_USERS` (`name:hash`, made by `python -m scripts.admin_password`; passwords of 12+ characters); without any, `/admin` answers 404. Sign-in sets an 8-hour session cookie (HttpOnly, SameSite=Strict, Secure in production, path `/admin`); every form carries a CSRF token | Section 13, M7: a simple password-protected page; no separate admin system to run |
| D7.12 | The page lists foods (search, filter by verified, category), edits and adds foods: names in three languages, aliases, category, nutrition per 100 g, GI, flags, portions, active, verified, notes. It runs the CSV import's own checks, so a saved food can always be exported and re-imported: calories must match the macros within 15% (or 25 kcal), sugar at most carbs, names unique across foods, one fallback per category. Marking a food verified records who and when. Saving updates the food's timestamp, so the app's food table, search and the vision model's food list all see the change at once | Section 13, M7: "a food edited in the admin page appears in the app" |
| D7.13 | The CSV import no longer overwrites a food edited in the admin page (unless `--overwrite-admin-edits`). The page offers the whole table as a CSV in the seed format, so reviewed values can be saved back to `data/foods_seed.csv` | Re-seeding must not undo the dietitian's work |
| D7.14 | `SECURITY.md` holds the penetration checklist (OWASP API Security Top 10 and the spec's section 11). Each line names the automated test that checks it, or the manual step before launch | Section 13, M7: "penetration checklist passes" |
| D7.15 | Production also refuses to start without `IMAGE_ENCRYPTION_KEY` and with an `ADMIN_USERS` entry that is not a proper hash | Unsafe settings fail loudly, as in M2 |
| D7.16 | The app's settings get **Download my data** (the export as a file through the phone's share sheet) and **Delete my account** (asks first, then clears the phone too) | Section 11, item 6: "from settings" |

### Open questions

| # | Question | Needed by |
| --- | --- | --- |
| Q15 | Section 4 says photos are deleted after 30 days "unless the user chooses to keep it". Is a "keep this photo" option wanted, or is automatic deletion enough for the pilot? | Pilot |
| Q16 | Who gets admin accounts (the dietitian, a clinician, you), and should edits need a second person's approval? | M8 |
| Q17 | With more than one API server, rate limits need a shared store (Redis). Is one server enough for the pilot? | Launch |
| Q18 | Pakistan's data-protection rules and DRAP guidance on health software must be checked by someone qualified before launch (section 11, item 8). Who will do it? | Launch |

## M6: Local fit

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D6.1 | **The app half of M6 was also written without running Flutter** (see D5.1). Backend changes are fully tested | Network limits of the build workspace |
| D6.2 | UI text lives in `mobile/assets/i18n/en.json`, `ur.json` and `ur_roman.json`, bundled with the app (so they work offline). A missing key falls back to English. A test checks every key exists in all three | Section 10; section 12 asks for the key test |
| D6.3 | Urdu switches the whole app to right-to-left through Flutter's own localizations (`flutter_localizations`, locale `ur`). Roman Urdu is left-to-right | Section 10 |
| D6.4 | Urdu uses the phone's built-in Arabic-script font (Noto Naskh on Android), with taller line spacing; no font is bundled | Naskh is the clear option section 10 allows; bundling a Nastaliq font would add several MB toward the 40 MB limit |
| D6.5 | Changing the language rebuilds the app from its first screen | Language is chosen on the welcome screen or in settings, so nothing is lost; simpler than rebuilding every screen in place |
| D6.6 | Ramadan mode is a per-user setting stored on the server (`PUT /v1/me/settings`). The server tells the app when Ramadan has started (Umm al-Qura calendar, `hijridate` package) and the user has not been asked this year; the app then offers to turn it on once. The user can switch it on or off any time | Section 10. Moon sighting in Pakistan can differ by a day from Umm al-Qura, hence the manual switch |
| D6.7 | In Ramadan mode the meal slots are suhoor, iftar and night snack, with the 30/45/25 shares already in `config/rules.yaml`. Iftar swaps (dates, fried snacks, sweet drinks) are added to `config/swaps.yaml`; swap triggers gain `meal_type` and `food` keys | Section 10 |
| D6.8 | Every suhoor, iftar or night-snack verdict carries the fixed note "If you take insulin or diabetes tablets and plan to fast, talk to your doctor first." The home screen shows it too while Ramadan mode is on | Section 10 |
| D6.9 | `GET /v1/foods` returns the whole active food table with an `ETag`; the app keeps it in a file and only downloads it again when it changed. Offline search runs on the phone with the same normalisation as the server | Section 10: cached food table, low data |
| D6.10 | Offline queue: a photo or a manual meal that cannot be sent is saved on the phone (photo, meal type, time). The app retries when it starts, when it comes back to the foreground, and every minute while open, waiting longer after each failure (up to 15 minutes). Queued items show in the diary with a clock icon | Section 10 |
| D6.11 | When a queued photo has been analysed, the app shows an in-app notice ("ready to check"), not a phone notification; a background upload while the app is closed is not built | System notifications and background jobs need extra Android setup and packages; noted for a later release |
| D6.12 | A queued photo is sent with the time it was taken (`taken_at`, at most 7 days old), so the meal counts for that day. A queued manual meal is sent with its `logged_on` day and saved straight to the diary; its verdict appears there once it is sent | A meal belongs to the day it was eaten |
| D6.13 | A settings screen holds language, Ramadan mode, the full disclaimer and sign out | Section 11 asks for the disclaimer in settings |
| D6.14 | The phone keeps the last `/me` answer, so the app opens without internet (home shows an offline banner; meals can still be queued). Sign out deletes everything kept on the phone (food table, profile copy, queued meals) after warning how many meals have not been sent | Shared phones are common; a person who signs out expects their data gone |
| D6.15 | When the session ends on its own (refresh refused), queued meals stay. If a different account then signs in on the phone, they are deleted before anything is sent | The same person loses nothing by signing in again; one person's meals never reach another's diary |
| D6.16 | The food table is checked at most every 6 hours (or when the language or the table is missing); an unchanged table costs one small 304 answer | Section 10: low data use |
| D6.17 | Offline search ranks exact name, then name starts with, word starts with, contains, all words present. It has no spelling-mistake matching, so the app asks the server first and uses the phone's copy only when the server can't be reached | Fuzzy trigram search lives in PostgreSQL; a port would add code and size for a rare case |
| D6.18 | The phone's text normalisation is a Dart port of the server's. Unicode decompositions (accents, hamza, madda, Arabic presentation forms, full-width letters) come from a generated table (`lib/search/normalize_table.dart`); a shared fixture checks both sides agree, and a 2,918-string comparison was run during the build | Dart has no built-in Unicode decomposition |
| D6.19 | Urdu and Roman Urdu UI text are **draft translations** written during the build | A native speaker must review them (Q13) |
| D6.20 | A photo whose upload fails for lack of internet is queued; if the network drops **after** the upload succeeded, it is not queued again (that would make a second scan) | Avoid duplicate scans |

### Open questions

| # | Question | Needed by |
| --- | --- | --- |
| Q12 | A queued manual meal whose request reached the server but whose answer was lost (connection dropped) is sent again and appears twice; the user can delete the copy. Should the API accept a client-made meal ID so repeats are ignored? **Answered in M7 (D7.10): yes.** | M7 |
| Q13 | Who reviews the Urdu and Roman Urdu wording (`mobile/assets/i18n/ur.json`, `ur_roman.json`, and `config/messages.yaml`)? | Before the pilot (M8) |
| Q14 | Should a queued photo upload while the app is closed, with a phone notification when it is ready? It needs background-work and notification packages and extra Android permissions | After the pilot |

## M5: Phone app core

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D5.1 | **The app was written without running Flutter.** The build workspace could not reach the Flutter SDK or pub.dev. GitHub CI (`flutter analyze`, `flutter test`) and the owner's phone are the first real run | Network limits of the build workspace |
| D5.2 | Few packages: `http`, `image_picker` (camera and gallery), `flutter_secure_storage` (tokens). State is plain `ChangeNotifier`; navigation is the built-in `Navigator` | Fewer moving parts to debug without a local run; good on low-end phones |
| D5.3 | The camera screen (screen 4) shows the plate guide, tips and meal type chips, then opens the phone's own camera through `image_picker`, which also shrinks the photo to 1024 px at JPEG quality 80 | A live in-app camera preview needs the `camera` package and much more device-specific code; the phone camera app is reliable on low-end Android |
| D5.4 | All English UI text is in `lib/strings.dart`. M6 moves it to `en.json`, `ur.json` and `ur_roman.json`. Until then the UI is English; verdict reasons already follow the user's language because the backend words them | Section 10 work is M6 |
| D5.5 | The result screen first asks for the verdict with `save: false`, and "Save to diary" sends the same meal with `save: true` | Section 9 shows the verdict before saving (D3.11, D4.12) |
| D5.6 | Portion stepper: the food's own units plus "grams". Units step by 0.5, grams by 10 | Section 9: stepper in local units with a grams option |
| D5.7 | Default meal type follows the time of day: breakfast before 11:00, lunch to 16:00, snack to 19:00, then dinner | One less tap for most scans |
| D5.8 | `make mobile-init` runs `flutter create` and then `tool/patch_android.dart`, which adds the INTERNET permission, turns off Android backup (tokens must not be copied off the phone), sets the minimum Android version to 8.0 (API 26), and allows plain HTTP **only in debug builds** (for a local backend) | Section 10 (Android 8+), section 11 (HTTPS only) |
| D5.9 | Sign-out is in the home screen menu; the full settings screen (Ramadan mode, disclaimer, data export) comes in M6 and M7 | Spec places those in later milestones |

## M4: Vision pipeline

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D4.1 | `VISION_PROVIDER` picks the model: `fake` (default in development: a fixed plausible answer, no key needed) or `anthropic` (Claude, with `VISION_MODEL` and `ANTHROPIC_API_KEY`). Production refuses `fake` | `docker compose up` works without a key; production can never ship the fake |
| D4.2 | *(Replaced by D8.18.)* The Claude call forces a tool (`report_foods`) whose input schema is `schemas/vision_response.json`, so the answer arrives as JSON. The backend still validates it against the same file, retries once, then sets `needs_manual_entry` | Section 6 steps 1 and 8; a forced tool is the most reliable way to get JSON |
| D4.3 | The food list sent to the model (code, English and Roman Urdu names, units) goes in a cached part of the system prompt | It is about 200 lines and the same for every scan; caching cuts cost and time |
| D4.4 | One field is added to the section 6 schema: `category`, the model's guess for an `unknown` food. The fallback row of that category is used (section 6, step 5). Without a guess, `generic_curry` is used, and the item is flagged | An unknown food needs a category to pick its fallback |
| D4.5 | *(Replaced by D8.18: rule 8 now says "Reply with JSON only".)* Rule 8 of the prompt reads "Reply only by calling the report_foods tool", instead of "Reply with JSON only" | Same intent, fits the forced tool |
| D4.6 | Photos are checked (JPEG, PNG or WebP, at most 10 MB, at most 40 million pixels), turned upright, shrunk to 1024 px on the long side, and saved as JPEG at quality 80 **with all metadata removed** (including GPS location) | Section 8 (1024 px); section 11 (no precise location) |
| D4.7 | Photos are stored on local disk (`IMAGE_DIR`) behind an `ImageStore` interface. The private S3-compatible store and the 30-day deletion come in M7 | Spec puts retention and hardening in M7 |
| D4.8 | `POST /v1/scans` waits up to 12 seconds (`SCAN_SYNC_WAIT_SECONDS`) for the model. If it is not done, it answers `202` with the scan id; the analysis continues in the background and the app polls `GET /v1/scans/{id}` | Section 8: answer within 15 seconds |
| D4.9 | The model's own words (`detected_name`, `description`, `notes`) are stored for audits but never sent to the app. The app gets food codes and the food table's names | Section 11, model safety |
| D4.10 | An item is flagged with reasons: `low_confidence` (below 0.6, from `config/rules.yaml`), `size_uncertain`, `unusual_amount` (under 5 g or over 1500 g) and `not_recognised` (mapped to a fallback) | Section 6, steps 4 and 5 |
| D4.11 | At confirm, an item stays "uncertain" (judged at 1.25×) only if it came from a flagged scan item **and** the user left its food and amount unchanged. Edited or added items count as checked by the user | Section 7 uncertainty rule; a user's correction removes the doubt |
| D4.12 | A scan can be confirmed once (a second confirm answers `already_confirmed`). Confirm accepts `"save": false` like manual logging | Prevents double logging from double taps |
| D4.13 | A failed model call (network, timeout) sets the scan to `failed`; the app opens the confirm screen empty with search, as for "not food" | Section 9, flow step 3 |
| D4.14 | 30 scans per user per day (`SCANS_PER_DAY`); the 31st answers `429 scan_limit_reached` | Section 8 example |
| D4.15 | `python -m scripts.scan_folder <folder>` runs a folder of photos through the full pipeline (scan, unchanged confirm, verdict) and writes a CSV | The M4 "20 photos" check, and the start of the M8 benchmark |

## M3: Rules engine

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D3.1 | "Above 100%" and "above 130%" mean strictly above: a meal at exactly 100% of its budget is green | Section 12 expects 100% → green and 130% → yellow |
| D3.2 | Day limits: **red** when the meal would take the day's carbs or calories above 110% of the daily target; **yellow** when the meal's carbs are equal to or more than the carbs left for the day | Section 7 wording ("over target by more than 10%", "use all of the day's remaining carbs") |
| D3.3 | Sugar rule: sugar from `sweets` and `drinks` items only, against 10% of the meal's calorie budget ÷ 4. It "fails by more than 50%" when that sugar is above 150% of the limit | Section 7 |
| D3.4 | Uncertainty: when any item is uncertain, the whole meal's calories and carbs are multiplied by 1.25 for the verdict and the reasons. Sugar, fat and fibre are not scaled. The response gives the range (best estimate to high end) | Section 7 names calories and carbs; section 9 shows a range like "about 520 to 650 kcal" (520 × 1.25 = 650) |
| D3.5 | Fibre credit: with at least 7 g fibre in the meal, the **meal-level** carb thresholds rise by 10% (100% → 110%, 130% → 143%). Day-level limits do not change | Section 7 |
| D3.6 | Oil level: for `fat_adjustable` foods, stored values are medium oil; low takes 4 g fat per 100 g off, high adds 5 g (9 kcal per gram). The numbers are in `config/rules.yaml` for the clinician | Section 5, rule 4; no figures given |
| D3.7 | Reasons and swaps are stored as codes and numbers; their text comes from templates in `config/messages.yaml` and `config/swaps.yaml` in English, Urdu and Roman Urdu, in the user's language | Section 10: every language shows the same facts. **The Urdu text needs a native speaker's review** |
| D3.8 | A green meal gets one reason ("45 g carbs of your 89 g lunch target") and no swap. Yellow and red get up to two reasons, most serious first, and one swap | Section 7 |
| D3.9 | The section 11 help card about low blood sugar is shown when a user who uses insulin logs a meal with under 15 g carbs (config `hypo_help_carbs_below_g`) | Section 11 says "a very low-carb meal" without a number |
| D3.10 | Manual logging, the diary (`GET /v1/meals`, `DELETE /v1/meals/{id}`) and the summaries (`/v1/summary/day`, `/v1/summary/week`) are built in M3, not M4/M5 | They need only the rules engine, and the app screens in M5 need them |
| D3.11 | `POST /v1/meals/manual` accepts `"save": false` to get the verdict without logging the meal | The result screen (section 9) shows the verdict before "Save to diary" |
| D3.12 | Items are given by food `code` with either grams or a portion unit and count (for example `roti` × 2). Each item's nutrients are copied into a new `meal_log_items` table, so the diary does not change when the food table is edited later | Section 4 has no table for logged items (DECISIONS D1.16) |
| D3.13 | The day a meal counts for is `logged_on`, sent by the app; if missing, today in `APP_TIMEZONE` (default `Asia/Karachi`) | Pakistan is the first market |
| D3.14 | Under-18 and pregnant users can still log meals in the diary, but get verdict `none`, no reasons and no swap. A user without a profile gets `profile_required` | Section 11: "do not give verdicts" |

## M2: Accounts and targets

The product owner said "continue" to the suggestion of **email codes for the MVP, with SMS addable later** (answer to Q6).

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D2.1 | Sign-in codes go by email. Codes are sent through one `CodeSender` interface, so an SMS sender can be added without touching the routes. A phone number is accepted by the API but answered with `sms_not_enabled` until then | Q6; SMS needs a paid provider account in Pakistan |
| D2.2 | Delivery is set by `OTP_DELIVERY`: `console` (prints the code to the server log, for development) or `smtp`. Production refuses to start with `console` | A code printed to a production log would be a security hole |
| D2.3 | Codes are 6 digits, valid 10 minutes, at most 5 wrong tries, stored only as an HMAC hash. A contact can request a new code once a minute and 5 times an hour | Section 11, item 2 (rate-limit code requests) |
| D2.4 | Access tokens are signed JWTs valid 15 minutes. Refresh tokens are random, stored hashed, valid 30 days, and replaced on every use. Using an already-replaced refresh token revokes all of that user's refresh tokens | Section 11, item 2; reuse of an old token suggests it was stolen |
| D2.5 | Two routes are added to section 8: `POST /v1/auth/refresh` and `POST /v1/auth/logout` | Refresh tokens need a way to be used and revoked |
| D2.6 | A new user must send `consent: true` with their first code; `consent_at` is stored then | Section 11, item 4 |
| D2.7 | An `audit_events` table records sign-ins, clinician target changes and (from M7) account deletion | Section 11, item 7; sign-in is built now, so logging starts now |
| D2.8 | Food search now needs a signed-in user, as section 8 says for every route except sign-in and health | DECISIONS D1.14 |
| D2.9 | Age is the current year minus `birth_year`. For the under-18 block the app takes the **youngest possible** age (one year less), so someone born in 2008 is blocked until 2027 | Section 4 stores only the birth year; erring toward blocking is safer |
| D2.10 | Under-18 and pregnant users (including `diabetes_type = gestational`) can save a profile, but get no targets and no verdicts. The API returns `eligible: false` with the reason, and the message from section 11 | Section 11, medical safety |
| D2.11 | A man cannot be marked pregnant (the request is rejected) | Prevents a data entry mistake |
| D2.12 | Fat target: 30% of daily calories, divided by 9. Section 7 gives no fat rule | A common default; in `config/rules.yaml` for the clinician to change |
| D2.13 | Targets are rounded to whole numbers (half rounds up) after the full calculation | Section 12 test values are whole numbers |
| D2.14 | "Clinician targets" are values the user types in from their clinician's plan; there is no clinician account in the MVP. Each field is overridden on its own; the rest stay calculated. Clinician values skip the calorie floor but must be within safe ranges (for example 800 to 5000 kcal) | Section 7; a supervised plan may go below the floor |
| D2.15 | Clinical numbers live in `config/rules.yaml` with a `version` and a `status: draft`. The version is stored with every meal log from M3 | Section 1, rule 3; section 11 |
| D2.16 | `DELETE /v1/me` waits for M7, as the build order says | Spec section 13 |

### New open questions

| # | Question | Needed by |
| --- | --- | --- |
| Q10 | Which email service sends the codes (for example Gmail SMTP for the pilot, or a transactional service)? | Pilot |
| Q11 | Should the app also ask about kidney disease at setup (section 11 says those users need different targets)? | M5 |

## M1: Food data

The product owner chose **option A**: the build tool drafts the food table with estimated values, every row marked unverified, for a dietitian to check (answer to Q3).

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D1.1 | All tables from section 4 are created now, in migration `0002`. Columns for users, profiles, targets, scans and meals may be refined by later migrations in M2 to M4 | Spec M1 says "schema from section 4"; their behaviour is built later |
| D1.2 | `foods` has a text `code` (for example `roti_wheat`) besides its UUID. The vision model, the CSV and the API refer to foods by code | Section 6 uses ids like `roti_wheat`; UUIDs are not readable in a spreadsheet or a prompt |
| D1.3 | `carbs_100g` is **available carbohydrate, excluding fibre**. Energy is checked as 4 × carbs + 4 × protein + 9 × fat + 2 × fibre | Matches carb counting for diabetes and the composition tables the dietitian is likely to use. A dietitian should confirm (Q8) |
| D1.4 | Seed data is two CSV files: `foods_seed.csv` (one row per food), and `portion_units.csv` (the label of each portion unit in three languages). Portions and aliases sit in columns of the food row, for example `roti:40*` | One sheet to edit in Excel or Google Sheets; `*` marks the default portion |
| D1.5 | The importer checks every row (numbers in range, sugar not above carbs, energy within 15% or 25 kcal of the macros, known units, one default portion, no name or alias used by two foods) and writes nothing if any row fails | A half-imported food table is worse than none; errors list row numbers for the dietitian |
| D1.6 | Re-importing updates foods by `code`. A food missing from the CSV is marked `active = false`, never deleted | Old meal logs keep pointing at it |
| D1.7 | One category is added to the ten in section 5: `extras` (butter, ghee, oil, sauces, chutney, pickle). Sugar, honey and jam go in `sweets` | These items did not fit the ten categories; keeping sugary items in `sweets` means the sugar rule (section 7) checks them |
| D1.8 | **Zarda and sweet biscuits are in `sweets`, not `rice_dishes` or `snacks`** | Section 7 checks sugar only for `sweets` and `drinks`; zarda has about 22 g sugar per 100 g and would otherwise escape the sugar rule |
| D1.9 | Mixed dishes have home and restaurant versions where oil differs a lot (biryani, karahi, nihari). Halwa puri has one combined plate row | Section 5, data rule 3 |
| D1.10 | `fat_adjustable = yes` marks curries and fried dishes whose oil the user can set (low, medium, high). Stored values are for **medium** oil. How much low and high change the fat is a rule for M3 (`config/rules.yaml`) | Section 5, data rule 4 |
| D1.11 | Each category has one fallback row (`is_fallback = yes`, for example `generic_curry`). Search ranks fallbacks below real foods | Section 5, data rule 5 |
| D1.12 | Search normalises text before matching: lower case, punctuation removed, repeated Latin letters collapsed (`daal` = `dal`, `channa` = `chana`), Urdu letter variants unified (Arabic ی ک ہ forms, diacritics removed). It ranks exact name match, then prefix, then substring, then fuzzy (trigram) match | Roman Urdu spelling varies a lot, and Urdu keyboards type different letter forms |
| D1.13 | The "grams" option on every food is handled by the app, not stored as a portion row | Section 5 says always keep grams; storing it per food adds nothing |
| D1.14 | `GET /v1/foods/search` has no sign-in yet. M2 adds the bearer token to it | Sign-in is built in M2 |
| D1.15 | On start, the API container imports the seed CSV only if the `foods` table is empty | `docker compose up` gives a working search on a fresh clone, without overwriting a dietitian's later edits |
| D1.16 | A table for the items of a meal logged without a photo is not in section 4. It will be added in M3, when manual logging is built | Avoids guessing its shape now |
| D1.17 | `profiles` has `is_pregnant`, and `meal_logs` has `rules_version` and `is_estimate` | Section 11 asks about pregnancy at setup and wants the rules version on every meal log; section 7 shows "estimate" |

### Data caveats

- Every value in `data/foods_seed.csv` is an **estimate** drafted from typical home recipes and general knowledge of published composition tables. No row is verified. A dietitian must review each row and set `verified` to `yes`.
- Oil, sugar and portion sizes vary widely between homes and restaurants. Portion grams are typical, not measured.
- Glycaemic index is left blank where the dish has little carbohydrate (most meat dishes) or no reliable figure.

### New open questions

| # | Question | Needed by |
| --- | --- | --- |
| Q8 | Should carbohydrate be counted as available carbohydrate (excluding fibre, current choice) or total carbohydrate? | M3 |
| Q9 | Who is the dietitian reviewing `foods_seed.csv`, and by when? | Before the pilot (M8) |

## M0: Setup

### Assumptions

| # | Decision | Why |
| --- | --- | --- |
| D0.1 | Monorepo with `backend/`, `mobile/`, `config/`, `prompts/`, `data/` and `schemas/` at the top level | One place for code, clinical config and food data; the spec names `config/`, `prompts/`, `schemas/` and `data/` as top-level paths |
| D0.2 | Backend targets Python 3.12 (Docker image `python:3.12-slim`); code also runs on 3.13 | Spec says 3.12; the build workspace had 3.13, so both are tested |
| D0.3 | SQLAlchemy 2 (typed ORM) with Alembic for migrations, `psycopg` 3 driver | Standard, well-supported stack for FastAPI and PostgreSQL |
| D0.4 | Settings come only from environment variables (`pydantic-settings`), with a checked-in `.env.example` and no real secrets in the repo | Section 11, item 3 |
| D0.5 | The API refuses to start in `production` if `JWT_SECRET` is the development default | Stops an unsafe deploy early |
| D0.6 | All errors, including 404 and request validation errors, use `{"error": {"code", "message"}}` from M0 | Section 8 behaviour rules; easier to build in now than retrofit |
| D0.7 | `GET /v1/health` reports API and database status and is the only route in M0 | Gives Docker and CI something real to check |
| D0.8 | `openapi.yaml` is generated by `backend/scripts/export_openapi.py`, and a test fails if the committed file is out of date | Section 8 asks for it to stay current |
| D0.9 | One command to run: `docker compose up --build` starts PostgreSQL 16, runs migrations, then starts the API on port 8000 | M0 "done when" |
| D0.10 | Tests run against a real PostgreSQL database (`desiplate_test`), not SQLite | Later milestones use PostgreSQL-only features (JSON fields, text search) |
| D0.11 | Image storage (S3-compatible) and the vision model are not wired in M0; their environment variables are reserved in `.env.example` | They belong to M4; adding them now would be untested code |
| D0.12 | Flutter app uses `--dart-define=API_BASE_URL=...`; default is `http://10.0.2.2:8000`, the Android emulator's address for the host machine | No hard-coded server address in code |
| D0.13 | Android platform folders are generated by `flutter create` on the developer's machine (`make mobile-init`), not committed by hand | Hand-written Gradle files go stale quickly; `flutter create` writes the current versions |
| D0.14 | Package id `pk.desiplate.app`, app name "DesiPlate" | Placeholder until the product owner picks a name (open question Q1) |
| D0.15 | CI is GitHub Actions: backend lint, migrations and tests against a PostgreSQL 16 service; Flutter analyze and test | The spec asks for CI; GitHub Actions is free for small repos |
| D0.16 | No code is committed to git by the build tool; the owner creates the repository and pushes | The owner controls the repository and its history |

### Open questions for the product owner (from section 13 of the spec)

| # | Question | Needed by |
| --- | --- | --- |
| Q1 | Final app name and logo (DesiPlate is a working name) | M5 |
| Q2 | Which clinician signs off the rules in `config/rules.yaml` | M3 |
| Q3 | Which data sources feed the food table, and are their licences cleared for commercial use? | M1 |
| Q4 | Will users pay? If so, how (app store, JazzCash, Easypaisa, clinic bundles)? | M7 |
| Q5 | Which clinics join the pilot? | M8 |
| Q6 | SMS provider for one-time codes in Pakistan (or email only for the MVP)? | M2 |
| Q7 | Where will it be hosted (country and provider)? This matters for health-data rules | M7 |
