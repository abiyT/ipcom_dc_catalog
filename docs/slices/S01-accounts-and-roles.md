# S01 · Accounts and roles

Status: shipped
Plan version: 1
Depends on: S00
Locked: 2026-11-13 by Abiy
Shipped: 2026-11-13 · tag slice/S01

## Goal

After this slice, every page except the health page needs a sign-in. People sign in with local accounts as a viewer or an administrator, and the PRD's account rules apply: lockout, 12-character passwords, temporary passwords changed at first sign-in, a 30-minute idle timeout and deep links kept through sign-in. Administrators manage users from a Users page, and a viewer cannot reach any view that changes data.

## Sources

- PRD: Users and roles (two roles; local accounts; temporary password; 12 characters, hashed; lock 15 min after 5 failures; 30 min idle; LDAP/AD later without changing roles or data); Administrator workflows → Manage users; Architecture/NFR → Security (hashed passwords, account lockout, role check on every write); Risks ("Only one person knows the system" → at least 2 administrators); go-live criterion "A viewer cannot change any data".
- SLICES.md: S01 entry and its "Done when"; acceptance table (viewer criterion proven in S01, rechecked in S11, S12, S14); open question "Who are the administrators?".
- Wireframes: WF-01 Sign in, notes 1–4 and 6 (note 5, two-step sign-in, is S15); WF-15 Users, notes 1–4.
- Design: `design-system-decisions.md`: Blue = action and focus; success never green; never colour alone; controls 36 px on desktop and 48 px for touch (the sign-in page is the first page a phone sees after a QR scan).
- Builds on S00: `config/settings.py` (environment settings), `templates/base.html` (top bar, `{% block nav %}`), `static/css/tokens.css` and `base.css`, `apps/core` (`/health/`), the pytest + PostgreSQL harness, `docs/QA.md` gates.

## Scope

**In**
- `apps/accounts` with a custom user model: role (viewer or administrator), full name, must-change-password flag; usernames unique ignoring case.
- Sign-in (WF-01 State A) with a generic error that never reveals whether a username exists and says how many attempts are left; lockout for 15 minutes after 5 failures; sign-out.
- Set a new password at first sign-in (WF-01 State B) with a live 12-character checklist; users can also change their own password later.
- Password rules: at least 12 characters, not a common password, not entirely numeric, not too similar to the username or name, not the same as the current password; stored hashed.
- Sign-in required on every page by default (health and sign-in are the exceptions); deep links kept through sign-in and through the first-sign-in password change; 30-minute sliding idle timeout; HTMX requests on an expired session are sent to the sign-in page.
- Role guard: administrator-only pages, plus a central rule that refuses any write request (POST, PUT, PATCH, DELETE) from a viewer unless the view is explicitly allowed (sign-in, sign-out, own password); a 403 page.
- Users page (WF-15): list with role, status (Active, Must change password, Locked, Disabled) and last sign-in; create user with a generated temporary password shown once; reset password; change role; disable and enable; unlock; warning before leaving fewer than 2 administrators.
- Top bar: Admin nav item for administrators, role badge with text, initials, account menu (change password, sign out).
- Account event log (security record of sign-ins, failures, lockouts and every user-management action).
- `manage.py create_admin` to create the first administrator.
- Base styles for forms, buttons, tables, status badges and messages, used by these pages and reused later.

**Out** (belongs elsewhere)
- Two-step sign-in with an authenticator app (WF-01 State C, note 5) → S15
- Secure cookies, HTTPS, `check --deploy` → S15
- Named administrator accounts for go-live → S15 (open question below)
- LDAP / Active Directory sign-in → not in phase 1 (the design only keeps it possible)
- Self-service password reset by e-mail → not in phase 1 (WF-01 note 3: administrators reset)
- Showing account events in the change log → S12, if wanted
- Site overview as the landing page after sign-in → S05 (S01 adds a placeholder home page)
- Rack QR pages that use the deep-link mechanism → S10
- Role checks on connectivity, history and template forms → S11, S12, S14 (the S01 guard covers them automatically; those slices recheck)
- Data model, history with reasons (`django-simple-history`) → S02

## Data and migrations

- New app `accounts`, migration `accounts/0001_initial`:
  - `User` (custom user model, `AUTH_USER_MODEL = "accounts.User"`, built on Django's `AbstractUser`): `role` (`viewer` | `administrator`, default `viewer`), `full_name`, `must_change_password` (default true); unique constraint on lower-cased `username`.
  - `SignInThrottle`: `username` (lower-cased, unique), `failures`, `locked_until`, `last_failure_at`. Kept per username, existing or not, so the response never reveals whether an account exists.
  - `AccountEvent`: time, actor (nullable), target user (nullable), username as typed, event type, detail (JSON), client IP. Insert-only.
- Switching to a custom user model after S00 applied Django's built-in `auth` and `admin` migrations makes the existing development database inconsistent. The development database holds no real data, so it is recreated once with `docker compose down -v` before the first migrate (in step 1, also noted in the README). No server database exists yet.
- No effect on the 377 links: they are not imported until S03.

## Steps

- [x] **1. Accounts app and user model.** Create `apps/accounts` with `User`, the case-insensitive username constraint and the migration; set `AUTH_USER_MODEL`; recreate the dev database (`docker compose down -v`, then `up`); add shared test helpers in `tests/conftest.py` (`make_user(role=…)`, `viewer_client`, `admin_client`) for this and later slices. Files: `apps/accounts/`, `config/settings.py`, `tests/conftest.py`, `README.md`. Done when: migrations apply on a fresh database and QA-01 and QA-08 pass. QA: S01-QA-01, S01-QA-08
- [x] **2. Password rules.** `AUTH_PASSWORD_VALIDATORS`: minimum length 12, common password, numeric, user-attribute similarity, plus a project validator refusing the current password. Files: `config/settings.py`, `apps/accounts/validators.py`. Done when: QA-07 passes. QA: S01-QA-07
- [x] **3. Sign-in, lockout and sign-out.** `SignInThrottle` service (count, lock after 5, 15 minutes, reset on success); sign-in view and form with the generic message and attempts left; locked message; sign-out by POST; `AccountEvent` recording; template per WF-01 State A. Files: `apps/accounts/{models,services,forms,views,urls}.py`, `templates/accounts/sign_in.html`. Done when: QA-03, QA-04 and QA-05 pass. QA: S01-QA-03, S01-QA-04, S01-QA-05
- [x] **4. Sign-in required everywhere and idle timeout.** Django's `LoginRequiredMiddleware` (subclassed so HTMX requests get an `HX-Redirect` to the sign-in page instead of a page swap); `@login_not_required` on health and sign-in; `LOGIN_URL`, `LOGIN_REDIRECT_URL`; `SESSION_COOKIE_AGE = 1800`, `SESSION_SAVE_EVERY_REQUEST = True`; placeholder home page `/` ("Signed in as …", links the user may use). Files: `apps/accounts/middleware.py`, `apps/core/views.py`, `config/settings.py`, `templates/core/home.html`. Done when: QA-02, QA-11 and QA-12 pass, and the S00 tests still pass. QA: S01-QA-02, S01-QA-11, S01-QA-12
- [x] **5. First-sign-in password and own password change.** Middleware that sends a user with `must_change_password` to the set-password page from every page except sign-out and that page itself; set-password view (WF-01 State B) keeping `next`; change-own-password view from the account menu; live checklist script (`static/js/password-checklist.js`, local, no inline script). Files: `apps/accounts/`, `templates/accounts/set_password.html`, `static/js/`. Done when: QA-09 and QA-10 pass. QA: S01-QA-09, S01-QA-10
- [x] **6. Role guard and 403 page.** `admin_required` decorator for administrator-only pages; write-guard middleware refusing unsafe methods from viewers unless the view is marked `viewer_may_write` (sign-in, sign-out, own password only); `templates/403.html` ("You need an administrator account to change data"); the URL-walking test that covers every route in the project, so later slices are checked automatically. Files: `apps/accounts/{decorators,middleware}.py`, `templates/403.html`, `config/settings.py`. Done when: QA-13 passes. QA: S01-QA-13
- [x] **7. Top bar and base form styles.** Account area in the top bar (role badge as text ADMIN / VIEWER, initials, menu with Change password and Sign out); Admin nav item for administrators only; base CSS for inputs, buttons (primary = action blue), tables, status badges (text plus shape, never colour alone) and messages (never green), 36 px controls on desktop and 48 px on the sign-in and set-password pages. Files: `templates/base.html`, `templates/includes/`, `static/css/base.css`. Done when: QA-23 passes. QA: S01-QA-23
- [x] **8. Users list.** `/users/` for administrators (WF-15): name, username, role, status text, last sign-in; filter by status. Files: `apps/accounts/views.py`, `templates/accounts/users.html`. Done when: QA-20 passes. QA: S01-QA-20
- [x] **9. Create user and reset password.** Create form (full name, username, role) generating a 16-character temporary password shown once; reset password (new temporary password shown once, must change at next sign-in, lockout cleared, the user's other sessions end). Files: `apps/accounts/`, `templates/accounts/`. Done when: QA-14 and QA-16 pass. QA: S01-QA-14, S01-QA-16
- [x] **10. Change role, disable, enable, unlock, administrator count.** Row actions; confirmation page when a change would leave exactly 1 active administrator; refusal when it would leave none; an administrator cannot disable or demote themselves. Files: `apps/accounts/`, `templates/accounts/`. Done when: QA-15, QA-17, QA-18 and QA-19 pass. QA: S01-QA-15, S01-QA-17, S01-QA-18, S01-QA-19
- [x] **11. First administrator and account events.** `python manage.py create_admin --username … --full-name …` (prints a temporary password once); check that every event type is recorded; README section "First administrator". Files: `apps/accounts/management/commands/create_admin.py`, `README.md`. Done when: QA-21 and QA-22 pass. QA: S01-QA-21, S01-QA-22
- [x] **12. Visual and phone check.** Compare the sign-in, set-password and Users pages with WF-01 and WF-15 at 1280 px, and sign-in at 360 px; fix within the S01 files. Done when: QA-24, QA-25 and QA-26 pass when tried locally. QA: S01-QA-24, S01-QA-25, S01-QA-26

## QA points

Run by ship-slice. Tests live in `tests/slices/test_s01_accounts.py` and run with `docker compose run --rm app pytest -k s01_qaNN`. Fixture users: `abiy.admin` and `second.admin` (administrators), `tech.viewer` (viewer), all with password `Correct-Horse-42` unless stated.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S01-QA-01 | auto | Custom user model with two roles | `pytest -k s01_qa01` | `get_user_model()` is `accounts.User`; role choices are exactly `viewer` and `administrator`; a new user defaults to `viewer` and `must_change_password=True`; creating `Tech.Viewer` when `tech.viewer` exists raises `IntegrityError` | PRD Users and roles; WF-15 note 1 |
| S01-QA-02 | auto | Sign-in required by default | `pytest -k s01_qa02` | Signed out: `GET /` and `GET /users/` return 302 to `/sign-in/?next=…` with the original path; `GET /health/` and `GET /sign-in/` return 200 | PRD Users and roles; FR-10 ("after sign-in") |
| S01-QA-03 | auto | Successful sign-in | `pytest -k s01_qa03` | Posting `tech.viewer` / correct password to `/sign-in/` returns 302 to `/`; `last_login` is set; a `sign_in` account event exists for `tech.viewer` | WF-01 State A |
| S01-QA-04 | auto | Failure message is generic and counts down | `pytest -k s01_qa04` | Four wrong passwords for `tech.viewer` show "Wrong username or password." with 4, 3, 2, then 1 attempt left; four attempts for the non-existent `nobody.here` show exactly the same messages (same HTML for the message element) | WF-01 note 2 |
| S01-QA-05 | auto | Lockout for 15 minutes after 5 failures | `pytest -k s01_qa05` | After 5 wrong passwords, the correct password is refused with "locked for 15 minutes"; a `locked` event exists; with the clock moved 14 min 59 s it is still refused; at 15 min 1 s it succeeds and the failure count is back to 0. The same lock applies to `nobody.here` | PRD (lock 15 min after 5); WF-01 note 2 |
| S01-QA-06 | auto | Sign-out | `pytest -k s01_qa06` | `POST /sign-out/` ends the session (next `GET /` redirects to sign-in) and records `sign_out`; `GET /sign-out/` does not sign out (405) | Security |
| S01-QA-07 | auto | Password rules | `pytest -k s01_qa07` | Rejected: `Short-pw-11` (11 characters), `password1234` (common), `123456789012` (numeric), the user's current password; accepted: `Correct-Horse-42` (16 characters) | PRD (at least 12 characters); WF-01 note 4 |
| S01-QA-08 | auto | Passwords stored hashed | `pytest -k s01_qa08` | After setting `Correct-Horse-42`, the stored value starts with `pbkdf2_sha256$`, does not contain the plain password, and `check_password` is true | PRD (stored hashed); NFR Security |
| S01-QA-09 | auto | Temporary password must be changed at first sign-in | `pytest -k s01_qa09` | A user with `must_change_password` who signs in is sent to `/account/set-password/`; `GET /` and `GET /users/` redirect there until a valid new password is saved; afterwards the flag is false and `password_changed` is recorded | PRD; WF-01 State B, note 4 |
| S01-QA-10 | auto | Deep link kept through sign-in | `pytest -k s01_qa10` | Signed out, `GET /users/?status=locked` → sign-in with `next`; signing in as `abiy.admin` lands on `/users/?status=locked`; for a first sign-in the user passes through set-password and then lands on the same URL; `next=https://evil.example/` lands on `/` | WF-01 note 6; FR-10 |
| S01-QA-11 | auto | 30-minute idle timeout | `pytest -k s01_qa11` | `SESSION_COOKIE_AGE == 1800` and `SESSION_SAVE_EVERY_REQUEST` is true; a request at 29 minutes moves the session expiry forward; after the stored session expiry has passed, `GET /users/` redirects to sign-in with `next=/users/` | PRD (30 min idle); WF-01 note 6 |
| S01-QA-12 | auto | HTMX request on an expired session | `pytest -k s01_qa12` | Signed out, `GET /` with header `HX-Request: true` returns 401 with `HX-Redirect: /sign-in/?next=/` and no page body swap | WF-01 note 6 |
| S01-QA-13 | auto | A viewer cannot change any data | `pytest -k s01_qa13` | Walking every URL pattern in the project as `tech.viewer`: POST, PUT, PATCH and DELETE return 403 except on sign-in, sign-out and the viewer's own password pages; administrator-only pages (`/users/` and its actions) return 403 on GET too; the number of rows in every model table is unchanged afterwards | PRD acceptance "A viewer cannot change any data"; NFR (role check on every write); WF-15 note 1 |
| S01-QA-14 | auto | Create user with a temporary password shown once | `pytest -k s01_qa14` | `abiy.admin` creates "Contractor One" / `contractor.one` / viewer; the response shows a 16-character temporary password once; reloading `/users/` does not show it; the new user can sign in with it and is sent to set-password; `user_created` recorded with actor `abiy.admin` | WF-15 note 3 |
| S01-QA-15 | auto | Change role | `pytest -k s01_qa15` | Making `tech.viewer` an administrator lets them open `/users/` on their next request; making them a viewer again returns 403 on their next request; `role_changed` recorded with before and after | WF-15 row menu |
| S01-QA-16 | auto | Reset password | `pytest -k s01_qa16` | Reset for `tech.viewer` shows a new temporary password once; the old password no longer works and the new one does; `must_change_password` is true; an open session of `tech.viewer` is signed out on its next request; a lockout on `tech.viewer` is cleared; `password_reset` recorded | WF-15 row menu; WF-01 note 3 |
| S01-QA-17 | auto | Disable and enable | `pytest -k s01_qa17` | Disabling `tech.viewer` ends their open session on the next request; signing in shows the generic "Wrong username or password." message; enabling restores sign-in; `disabled` and `enabled` recorded | WF-15 status "Disabled"; PRD Administrator workflows |
| S01-QA-18 | auto | Unlock | `pytest -k s01_qa18` | After 5 failures `tech.viewer` shows status "Locked (15 min)" on `/users/`; Unlock sets it to "Active", the correct password works at once, `unlocked` recorded | WF-15 statuses and row menu |
| S01-QA-19 | auto | Never fewer than 1 administrator; warn below 2 | `pytest -k s01_qa19` | With `abiy.admin` and `second.admin` active, disabling or demoting `second.admin` shows a confirmation "This leaves 1 administrator" and changes nothing until confirmed; with only `abiy.admin` active, disabling or demoting them is refused; `abiy.admin` cannot disable or demote their own account | WF-15 note 4; PRD Risks (at least 2 administrators) |
| S01-QA-20 | auto | Users list shows each account state as text | `pytest -k s01_qa20` | With one user in each state, `/users/` shows "Active", "Must change password", "Locked (15 min)" and "Disabled" as text in the Status column, roles as "ADMIN"/"VIEWER", and last sign-in or "—"; `?status=locked` lists only the locked user | WF-15 notes 1–2; design: never colour alone |
| S01-QA-21 | auto | Every account event is recorded | `pytest -k s01_qa21` | Running each action once creates exactly one event of each type: `sign_in`, `sign_in_failed`, `locked`, `sign_out`, `password_changed`, `user_created`, `role_changed`, `password_reset`, `disabled`, `enabled`, `unlocked`; events cannot be edited or deleted through the app | PRD NFR Audit |
| S01-QA-22 | auto | First administrator from the command line | `pytest -k s01_qa22` | `create_admin --username first.admin --full-name "First Admin"` creates an active administrator with `must_change_password=True` and prints one 16-character temporary password; running it again for the same username fails without changes | Open question "Who are the administrators?" (A7) |
| S01-QA-23 | auto | Top bar shows role and Admin link correctly | `pytest -k s01_qa23` | Signed in as `abiy.admin`: the top bar contains "ADMIN", initials "AA", a sign-out form, and an "Admin" link to `/users/`; as `tech.viewer`: "VIEWER" and no "Admin" link | WF-02…15 app shell; WF-15 |
| S01-QA-24 | manual | Sign-in and set-password pages match WF-01 | 1. Sign out. 2. Open `http://localhost:8080/`. 3. Enter `tech.viewer` and a wrong password twice. 4. Sign in as a user who must change their password and type a new one slowly. | Night theme; logo slot, "DC01 Port Mapping Catalog", Username, Password, Sign in, and "Forgot your password? Ask a DC Catalog administrator."; after the wrong passwords, "Wrong username or password. 3 attempts left …"; on set-password, the checklist counts characters ("At least 12 characters (10 so far)") and ticks at 12; layout as WF-01 States A and B | WF-01 |
| S01-QA-25 | manual | Sign-in usable on a 360 px phone | DevTools device mode at 360 × 740, open the sign-in page, use only the keyboard and taps. | No horizontal scroll; fields and the Sign in button are at least 48 px tall; the focus ring is visible; the page fits without zooming | PRD NFR Devices; design (48 px touch) |
| S01-QA-26 | manual | Users page matches WF-15 | Sign in as an administrator, open Admin → Users, create a user, then open a row's actions. | Columns Name, Username, Role, Status, Last sign-in; status as text; the create form shows the generated password once with "Shown once. The user must change it at first sign-in."; row actions Reset password, Change role, Disable/Enable, Unlock; layout as WF-15 | WF-15 |

Standard gates (lint, Django checks, migrations check, full test suite, image build, smoke) always run as well; they are not listed here.

## Assumptions

- A1: A custom user model (`accounts.User`) is introduced now, as Django recommends before any real data exists. The development database is recreated once; there is no server database yet.
- A2: Failed attempts are counted per username, existing or not, not per IP address. The lock lasts 15 minutes from the 5th failure; a correct password during the lock is refused; a successful sign-in resets the count.
- A3: A disabled account gets the same generic "Wrong username or password." message, so the page never reveals which accounts exist or are disabled.
- A4: The app never allows zero active administrators. A change that would leave exactly 1 asks for confirmation (WF-15 note 4); an administrator cannot disable or demote themselves.
- A5: Temporary passwords are 16 random characters from an alphabet without look-alikes (no 0/O, 1/l/I), generated with Python's `secrets`, shown once and never stored in plain text.
- A6: After sign-in, users land on a placeholder home page at `/` until the site overview ships (S05).
- A7: The first administrator is created with `manage.py create_admin`; the named administrators for go-live are created in S15.
- A8: Users can change their own password from the account menu (a small addition beyond WF-01, using the same form as State B).
- A9: Account events are kept in their own insert-only table; showing them in the change log is decided in S12.
- A10: The idle timeout is sliding: each request extends the session to 30 minutes from that request.

## Open questions

- Who are the administrators, and roughly how many viewers? — blocks: no (A7; needed for S15)

## Risks

- Switching the user model breaks the existing dev database → recreate it in step 1 (`docker compose down -v`); documented in the README; no real data is lost.
- Someone locks out an administrator on purpose by guessing → the other administrator can unlock; `create_admin` can create a new administrator from the server's command line.
- A future write view is added without a role check → the central write guard refuses viewers by default, and QA-13 walks every route, so the new view is covered by the regression suite automatically.
- Sign-in on a phone after a QR scan is fiddly → 48 px controls on the sign-in pages and QA-25.

## Approvals

- 2026-11-13 v1 approved and locked by Abiy

## Amendments

None yet.

## Out-of-plan findings

## Work log

- 2026-11-13 · started
- 2026-11-13 · steps 1–11 · code written: apps/accounts (User with role/full_name/must_change_password and case-insensitive username constraint, SignInThrottle, AccountEvent, services, validators, decorators, middleware for sign-in required / first password / viewer write guard, forms, views, URLs, create_admin), apps/core home page and @login_not_required on health, settings (AUTH_USER_MODEL, LOGIN_URL, password validators, 30-min sliding sessions), templates (sign-in, set-password, users, user form, user action, temporary password, 403, home, nav/account/messages/field includes), static/css/base.css (forms, buttons, tables, badges, account menu, 48 px auth controls), static/js/password-checklist.js, tests/conftest.py (shared fixture users), tests/slices/test_s01_accounts.py · apps/accounts/, templates/, static/
- 2026-11-13 · step 1 · dev database recreated (`docker compose down -v`); `makemigrations accounts` generated 0001_initial; first Docker run: 36 passed (13 S00 + 23 S01), manage.py check no issues, makemigrations --check no changes, smoke passed; ruff found import order and 5 long Django help texts in the generated migration — fixed by sorting imports and wrapping the strings (values unchanged) · apps/accounts/migrations/0001_initial.py
- 2026-11-13 · steps 2–11 · second Docker run after the migration fix: ruff check and format pass, makemigrations --check no changes, pytest 36 passed (S01-QA-01 to QA-23 plus S00); `create_admin` made a development-only demo.admin · apps/accounts/
- 2026-11-13 · step 12 · checked in the built-in browser against the running stack: deep link /users/?status=locked → sign-in with next → wrong password shows "Wrong username or password. 4 attempts left…" → temporary password → set-password with the checklist "(10 so far)" turning to ✓ at 12 → lands on /users/?status=locked; Users list shows ADMIN/VIEWER and Active / Must change password as text; create user shows a 16-character password once; disabling one of 2 administrators stops at "This leaves 1 administrator…"; demoting yourself returns 400 "You cannot disable or demote your own account."; sign-out lands on sign-in; at 360 px the sign-in fields and button are 48 px, 16 px text, no horizontal scroll. Fixed: the Admin nav item was marked current on the password page; now only on the Users pages (template only, rechecked in the browser) · templates/includes/nav.html
- 2026-11-13 · note · development-only demo accounts are listed in .git/s01-demo-accounts.txt (not in git)
- 2026-11-13 · ready (the nav template fix came after the last Docker test run; ship-slice reruns every gate)

## QA record

### 2026-11-13 · plan v1 · ship run · all passed

Run on the developer PC (Windows, Docker Desktop) with `.git\s01-ship.cmd`, commands as in `docs/QA.md` (`docker compose run --rm app …`).

| ID | Type | Result | Note |
| --- | --- | --- | --- |
| G1 | gate | pass | on `main`, the only branch; unpushed: `plan(S01): lock v1`; 16 changed or new files, all S01; `git fetch` shows origin/main 0 commits ahead; no secrets (demo passwords only in the untracked `.git/s01-demo-accounts.txt`) |
| G2 | gate | pass | `ruff check .` all passed; `ruff format --check .` 36 files already formatted |
| G3 | gate | pass | `manage.py check`: no issues |
| G4 | gate | pass | `makemigrations --check --dry-run`: no changes detected |
| G5 | gate | pass | `pytest -v`: 36 passed (S00-QA-01…10, 12…14 and S01-QA-01…23) |
| G6 | gate | pass | dccatalog-app:dev and dccatalog-app:prod built; `up -d --wait` healthy |
| Smoke | gate | pass | `scripts/smoke.py http://nginx`: 5/5 |
| S01-QA-01 | auto | pass | `test_s01_qa01` passed |
| S01-QA-02 | auto | pass | `test_s01_qa02` passed |
| S01-QA-03 | auto | pass | `test_s01_qa03` passed |
| S01-QA-04 | auto | pass | `test_s01_qa04` passed |
| S01-QA-05 | auto | pass | `test_s01_qa05` passed |
| S01-QA-06 | auto | pass | `test_s01_qa06` passed |
| S01-QA-07 | auto | pass | `test_s01_qa07` passed |
| S01-QA-08 | auto | pass | `test_s01_qa08` passed |
| S01-QA-09 | auto | pass | `test_s01_qa09` passed |
| S01-QA-10 | auto | pass | `test_s01_qa10` passed |
| S01-QA-11 | auto | pass | `test_s01_qa11` passed |
| S01-QA-12 | auto | pass | `test_s01_qa12` passed |
| S01-QA-13 | auto | pass | `test_s01_qa13` passed |
| S01-QA-14 | auto | pass | `test_s01_qa14` passed |
| S01-QA-15 | auto | pass | `test_s01_qa15` passed |
| S01-QA-16 | auto | pass | `test_s01_qa16` passed |
| S01-QA-17 | auto | pass | `test_s01_qa17` passed |
| S01-QA-18 | auto | pass | `test_s01_qa18` passed |
| S01-QA-19 | auto | pass | `test_s01_qa19` passed |
| S01-QA-20 | auto | pass | `test_s01_qa20` passed |
| S01-QA-21 | auto | pass | `test_s01_qa21` passed |
| S01-QA-22 | auto | pass | `test_s01_qa22` passed |
| S01-QA-23 | auto | pass | `test_s01_qa23` passed |
| S01-QA-24 | manual | pass | confirmed by Abiy |
| S01-QA-25 | manual | pass | confirmed by Abiy |
| S01-QA-26 | manual | pass | confirmed by Abiy |

Waivers: none.
