# Security and privacy checklist (penetration checklist, M7)

DesiPlate keeps health data and meal photos, so every line below must pass before real users join. Most lines are checked by automated tests on every push (GitHub Actions); the rest are manual steps for the launch server. Spec references: section 11 (security, privacy, safety) and the OWASP API Security Top 10 (2023).

**How to read it.** *Test* names a test in `backend/tests/` or `mobile/test/`. *Manual* is a step a person does on the real server before launch, and records the date it was done.

## Automated (checked on every push)

| # | Area | Check | Test |
| --- | --- | --- | --- |
| API1 | Object-level access | A user cannot read, confirm or delete another user's scans or meals (answers 404, as if it did not exist) | `test_scans_api::test_other_users_cannot_see_or_confirm_a_scan`, `test_meals_api::test_users_cannot_see_or_delete_each_others_meals` |
| API2 | Authentication | Every `/v1` route except health and sign-in needs a valid token | `test_security::test_every_api_route_needs_sign_in` |
| API2 | Authentication | Forged, unsigned (`alg: none`), wrong-key, expired and wrong-type tokens are refused | `test_security::test_forged_and_expired_tokens_are_refused` |
| API2 | Authentication | Access tokens last 15 minutes; refresh tokens rotate, and reuse of an old one revokes them all | `test_config::test_access_tokens_are_short_lived_by_default`, `test_auth` |
| API2 | Authentication | Sign-in codes: 6 digits, 10 minutes, 5 tries, stored only as an HMAC | `test_auth` |
| API3 | Property-level access | Clients cannot set fields they do not own (email, ids, verdicts) | `test_security::test_clients_cannot_set_fields_they_do_not_own` |
| API4 | Resource use | Per email: 1 code a minute, 5 an hour. Per IP: 20 code requests an hour, 30 code checks and 60 refreshes per 10 minutes | `test_auth`, `test_security::test_per_ip_limit_*` |
| API4 | Resource use | Photos: 10 MB, 40 megapixels, JPEG/PNG/WebP only; 30 scans a day; diary range at most 93 days; at most 20 items a meal | `test_scans_api::test_bad_uploads`, `test_too_large_upload`, `test_daily_scan_limit`, `test_meals_api` |
| API5 | Function-level access | Admin pages need an admin session; app tokens and admin sessions cannot be swapped; removing an admin ends their session | `test_admin::test_pages_need_a_session`, `test_app_tokens_and_admin_sessions_cannot_be_swapped`, `test_removing_an_admin_ends_their_session` |
| API5 | Admin sign-in | Wrong name and wrong password look the same; 5 wrong passwords lock the name for 15 minutes; 10 tries per IP per 15 minutes | `test_admin::test_wrong_password_and_unknown_name_look_the_same`, `test_five_wrong_passwords_lock_the_name`, `test_too_many_sign_ins_from_one_address` |
| API5 | Admin forms | Every form needs the session's CSRF token; cookie is HttpOnly, SameSite=Strict, path /admin (and Secure in production) | `test_admin::test_forms_without_the_csrf_token_are_refused`, `test_sign_in_sets_a_locked_down_cookie` |
| API5 | Admin pages | Text is escaped (no stored XSS); no JavaScript; strict Content-Security-Policy | `test_admin::test_names_are_shown_escaped`, `test_admin_pages_have_strict_headers` |
| API6 | Business flows | One meal from the offline queue is saved once even if sent twice | `test_security::test_the_same_client_ref_saves_one_meal` and the tests after it |
| API8 | Configuration | Production answers only over HTTPS (health check excepted) and sends HSTS | `test_security::test_production_answers_only_over_https` |
| API8 | Configuration | Security headers on every answer; no CORS; `Cache-Control: no-store` | `test_security::test_security_headers_and_no_cors` |
| API8 | Configuration | Unexpected errors show a fixed message, never details or stack traces | `test_security::test_unexpected_errors_reveal_nothing`, `test_errors` |
| API8 | Configuration | Production refuses to start with development secrets, console codes, the fake model, the development photo key, or an `ADMIN_USERS` entry that is not a hash | `test_config` |
| API8 | Configuration | API documentation pages are off in production | `test_security::test_api_docs_are_hidden_in_production` |
| API9 | Inventory | `openapi.yaml` matches the code | `test_openapi::test_openapi_file_is_current` |
| API10 | Model output | The model's answer is checked against the schema; bad output never crashes and is never shown; text in photos is ignored | `test_vision`, `test_scans_api::test_bad_model_output_needs_manual_entry_and_can_still_be_confirmed` |
| S11.1 | Photos at rest | Photos are encrypted (AES-256-GCM); a changed or swapped file does not open | `test_security::test_photos_are_encrypted_at_rest`, `test_tampered_or_swapped_photos_do_not_decrypt` |
| S11.1 | Photos at rest | The S3 store never makes photos public and stores them encrypted | `test_security::test_s3_store_keeps_photos_private_and_encrypted` |
| S11.3 | Secrets | No keys, passwords or private keys in the repository; `.env` is ignored by git | `test_security::test_no_secrets_in_the_repository`, `test_env_file_is_ignored_by_git` |
| S11.4 | Minimum data | Consent is recorded before an account is made; no national ID, payment or location fields exist | `test_auth` (consent); the data model in `backend/app/models` |
| S11.5 | Model privacy | The vision model receives only the photo (metadata removed) and the food list | `test_security::test_the_vision_model_gets_no_personal_data`, `test_scans_api::test_stored_photo_is_small_and_has_no_metadata` |
| S11.6 | Export and delete | Export holds the user's data and no secrets; delete removes every row, code and photo and leaves other users untouched | `test_security::test_export_has_my_data_and_no_secrets`, `test_delete_account_removes_everything`, `mobile/test/m7_screens_test.dart` |
| S11.7 | Audit log | Sign-ins, clinician target changes (names only, no values), exports, deletions, admin sign-ins and food edits are logged | `test_security::test_clinician_target_audit_keeps_no_health_values`, `test_admin` |
| S4 | Retention | Photos are deleted after 30 days; expired codes and tokens are deleted; revoked tokens are kept until they expire | `test_security::test_purge_deletes_old_photos_codes_and_tokens` |
| S12 | Pilot reports | A "wrong result" report needs consent; the server stores what it recomputes, not numbers from the phone; nobody can report another user's scan; ten a day at most | `test_reports_pilot::test_a_report_needs_consent`, `test_report_stores_what_the_server_computed`, `test_nobody_can_report_someone_elses_scan`, `test_ten_reports_a_day_at_most` |
| S12 | Pilot reports | Reviewers see a short user code, never the email; the photo opens only with an admin session; a reported photo is kept until reviewed (90 days at most) and deleted with the account | `test_reports_pilot::test_reviewers_see_the_report_without_the_email`, `test_a_held_photo_survives_the_purge_until_reviewed`, `test_export_has_reports_and_deletion_removes_them` |
| M9 | My foods | A user's own foods are visible, loggable and removable only by that user; the vision model, importer and admin food table never use them; reviewers see a short user code, never the email; typed values that cannot be right are refused; 30 new foods a day | `test_my_foods::test_nobody_else_sees_or_logs_my_food`, `test_the_vision_model_and_importer_use_shared_foods_only`, `test_shared_foods_reach_the_dietitian_without_the_email`, `test_values_that_cannot_be_right_are_refused`, `test_thirty_new_foods_a_day_at_most` |
| M9 | My foods | Exported with the account, deleted with it | `test_my_foods::test_export_has_my_foods_and_deletion_removes_them` |
| S12 | Pilot access | Only invited emails or domains can create an account when `SIGNUP_ALLOWLIST` is set; existing accounts still sign in | `test_reports_pilot::test_invite_list_limits_new_accounts`, `test_existing_accounts_always_sign_in` |
| App | Phone | Tokens in the phone's secure storage; no Android backup; plain HTTP only in debug builds; sign-out and account deletion clear the phone | `mobile/tool/patch_android.dart`, `mobile/test/m6_screens_test.dart`, `m7_screens_test.dart` |

## Manual (before launch, on the real server)

| # | Check | How | Done (date, by) |
| --- | --- | --- | --- |
| M1 | HTTPS is configured well | [SSL Labs test](https://www.ssllabs.com/ssltest/) on the API address gives A or better; plain `http://` redirects or is refused | |
| M2 | Database encrypted at rest | Use a managed PostgreSQL with encryption at rest, or an encrypted disk on your own server. Database backups encrypted too | |
| M3 | Secrets set and private | `JWT_SECRET` and `IMAGE_ENCRYPTION_KEY` made with `python -m scripts.new_secrets`, stored only in the host's secret settings; a copy of `IMAGE_ENCRYPTION_KEY` kept safely offline (without it, photos cannot be read) | |
| M4 | Only the proxy reaches the API | Port 8000 is not open to the internet; `FORWARDED_ALLOW_IPS` lists only the proxy | |
| M5 | Admin accounts | One `ADMIN_USERS` entry per person (no shared accounts), passwords from a password manager | |
| M6 | Scan with a tool | Run [OWASP ZAP](https://www.zaproxy.org/) baseline scan against a staging copy; no high or medium findings left | |
| M7 | Dependencies | `pip-audit -r backend/requirements.txt` and `flutter pub outdated` show no known vulnerabilities | |
| M8 | Release app | The Play Store build is a release build (no plain HTTP), signed with a key kept outside the repository | |
| M9 | Legal | Pakistan's data-protection rules and DRAP guidance on health software reviewed by someone qualified (Q18) | |
| M10 | Incident plan | Who is contacted if data leaks, and how users are told | |

## Accepted risks for the pilot

- Rate limits are kept in each server process's memory. With one server (the pilot) that is enough; with several, a shared store such as Redis is needed (Q17).
- An access token stays valid for up to 15 minutes after sign-out, but it opens nothing once the account is deleted.
- The admin page's CSV download is for trusted admins; a cell that starts with `=` would be treated as a formula if opened in Excel.
- Sign-in codes are only as safe as the user's email account.

## Reporting a problem

If you find a security problem, email the project owner (add the address here before launch) rather than opening a public issue.
