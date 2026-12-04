# S19 · Default account

Status: locked
Plan version: 1
Depends on: S01, S15
Locked: 2026-12-04 by Abiy
Shipped: —

## Goal

After this slice, a fresh installation has one account ready to use: administrator `admin` with password `admin`. Whoever installs the app can sign in at once, without a server command. On first sign-in the app asks for a new password, and nothing else opens until it is set. Until then, the sign-in page warns that the default account still has its starting password. The account is created only once, only on an empty installation, and never on a database that already has users.

## Sources

- Change requested by Abiy on 2026-12-04: "we need a default account". He chose a fixed known account, `admin` / `admin`, over a random or `.env` password, after being told the risk. The guards below were agreed with it.
- PRD:
  - Users and roles: administrators create accounts and reset passwords; users must change a temporary password at first sign-in; passwords are at least 12 characters and stored hashed; an account locks for 15 minutes after 5 failed attempts.
  - NFR Security (hashed passwords, lockout, role check on every write); NFR Hosting (internal network only).
  - Maintainability: the runbook covers installation.
- Builds on:
  - S01: `User` (`must_change_password`, roles), `services.create_user`, `AccountEvent` (`user_created`), the set-password page and `PasswordChangeRequiredMiddleware` (nothing else opens until a temporary password is replaced), password rules (12 characters, not common, not numeric, not the current one), lockout, `create_admin` (break-glass).
  - S15: two-step sign-in, the runbook's "Administrators" section, the admin guide (S15-QA-11 fixes its `##` sections).
  - S17: the API answers 403 "Set a new password before using the API." while a password must be changed.
  - S18: public QR pages need no sign-in (unchanged here).
  - The sign-in page redesign (commits abce19b and f09d661, 2026-12-04): `templates/accounts/sign_in.html`, `static/css/sign-in.css`.
  - `docker/entrypoint.sh`: waits for the database, then `migrate` and `collectstatic` before the web server.

## Scope

**In**
- **The default account.** A management command `ensure_default_admin` creates it when the user table is empty: username `admin`, full name "Default Administrator", role administrator, password `admin` (stored hashed), and "must set a new password" on.
  - The creation is recorded as a `user_created` account event with no actor and `{"default": true}`.
  - The command prints "Created the default administrator admin (password: admin). Sign in and change the password now."
  - If any user exists (active or not), it creates nothing and prints "Users exist; no default account created."
  - It never changes an existing `admin` user.
- **Run on every start.** `docker/entrypoint.sh` runs `ensure_default_admin` after `migrate` when the web server starts (development and server images alike). On an existing installation it does nothing.
- **First sign-in.** `admin` / `admin` signs in and lands on "Set a new password" (S01).
  - Every other page redirects there, and the API answers 403 until it is done.
  - The new password follows the normal rules (at least 12 characters, not common, not numeric, not `admin`).
  - Afterwards `admin` / `admin` no longer works.
  - Lockout after 5 failed attempts applies to `admin` as to everyone.
- **Warning on the sign-in page** while the default account is still active and its starting password not yet replaced: "The default administrator account (admin) still has its starting password. Sign in and change it now." It disappears once the password is changed or the account is disabled.
- **Docs:**
  - the runbook's "Administrators" section: sign in as `admin` / `admin` straight after installing, set a new password, create the named administrators, then disable `admin` on Users; `create_admin` stays as the break-glass;
  - an admin guide subsection (`###`) "Default account" under "Users and roles";
  - a dated note in the PRD's Users and roles ("changed 2026-12-04, S19").

**Out** (not planned)
- Renaming the default account, or choosing its username or password in `.env`. The username is fixed; administrators disable it once named administrators exist.
- Re-creating the default account on an installation that already has users. `create_admin` remains the way back in.
- Forcing two-step sign-in for the default account (S15 keeps it optional).

## Data and migrations

None. The account is created by the command at start-up, not by a migration. Test databases and existing installations therefore don't get it, and the 377 imported links are unchanged. The default account is identified by its `user_created` event with `{"default": true}`; no field is added.

## Steps

- [ ] **1. The default account command.**
  - `services.create_default_admin()` (on an empty user table only; password `admin` set directly, since the 12-character rule applies to chosen passwords, not to this starting one; must change; the event with `{"default": true}`).
  - `services.default_admin_pending()` (the default account still active and not yet changed).
  - The command `ensure_default_admin` with its two messages.

  Files: `apps/accounts/services.py`, `apps/accounts/management/commands/ensure_default_admin.py`, `tests/slices/test_s19_default_account.py`. Done when: QA-01 passes. QA: S19-QA-01
- [ ] **2. Run on start.** `docker/entrypoint.sh` runs `python manage.py ensure_default_admin` right after `migrate`. Files: `docker/entrypoint.sh`, tests. Done when: QA-02 passes and the S00 tests pass. QA: S19-QA-02
- [ ] **3. First sign-in and the warning.**
  - Check that the S01 flow already forces the new password for the default account; change nothing there unless a check fails.
  - Add the warning to the sign-in page (Night theme, warning style, written text, not colour alone).

  Files: `apps/accounts/views.py`, `templates/accounts/sign_in.html`, `static/css/sign-in.css`, tests. Done when: QA-03, QA-04 and QA-05 pass. QA: S19-QA-03, S19-QA-04, S19-QA-05
- [ ] **4. Docs.** The runbook's "Administrators" section, the admin guide subsection and the PRD note. Files: `docs/runbook.md`, `docs/admin-guide.md`, `docs/DC01 Port Mapping Catalog — Product Requirements Document.md`, tests. Done when: QA-06 passes and S15-QA-11 still passes. QA: S19-QA-06
- [ ] **5. Hands-on fresh install.** Start an empty stack and sign in with the default account. Done when: QA-07 passes when tried locally. QA: S19-QA-07

## QA points

Run by ship-slice. Automated points name the exact test or command; manual points give exact steps and the expected result. Unless stated, automated points run on a test database with no users.

| ID | Type | Checks | How | Expected | Source |
| --- | --- | --- | --- | --- | --- |
| S19-QA-01 | auto | The default account, once | `pytest -k s19_qa01` | **Empty user table:** `manage.py ensure_default_admin` prints "Created the default administrator admin (password: admin). Sign in and change the password now." User `admin` then exists: full name "Default Administrator", role administrator, active, must set a new password, the password checks as `admin`, and the stored password is a hash, not "admin". One `user_created` event with no actor, target admin and detail `{"default": true}`. **Second run:** "Users exist; no default account created.", with still 1 user and 1 event. **With a viewer already present** (and no admin): nothing is created. **With an `admin` user whose password was changed:** its password and flags are unchanged. | Change request 2026-12-04; PRD Users and roles |
| S19-QA-02 | auto | Runs on start | `pytest -k s19_qa02` | In `docker/entrypoint.sh`, `python manage.py ensure_default_admin` comes after `python manage.py migrate --noinput` and before `collectstatic`, inside the web-server branch. The S00 tests pass. | Change request (on install) |
| S19-QA-03 | auto | First sign-in forces a new password | `pytest -k s19_qa03` | After `ensure_default_admin`: signing in as `admin` / `admin` redirects to the set-password page. `/`, `/racks/`, `/users/` and `/exports/` redirect there too, and `/api/racks/` answers 403 "Set a new password before using the API." New password "admin", "short-pass1" (11 characters) or "123456789012" is refused with the S01 messages. "Rack-Room-2026x" is accepted and leads to the home page. Afterwards `admin` / `admin` is refused, `admin` / "Rack-Room-2026x" signs in, and a `password_changed` event exists. | PRD Users and roles (temporary password changed at first sign-in; 12 characters) |
| S19-QA-04 | auto | Warning on the sign-in page | `pytest -k s19_qa04` | After `ensure_default_admin`, `/sign-in/` (signed out) shows "The default administrator account (admin) still has its starting password. Sign in and change it now." as a status message with a written "!" mark. It disappears after the password change of QA-03, or after the account is disabled on Users. It is never shown when no default account exists (for example a database whose first admin came from `create_admin`). | Change request guard |
| S19-QA-05 | auto | Lockout applies | `pytest -k s19_qa05` | Five wrong passwords for `admin` lock it: the sixth try, even with `admin`, gives the S01 locked message. An administrator unlocking it on Users lets `admin` / `admin` sign in again (still to set a new password). | PRD Users and roles (lockout) |
| S19-QA-06 | auto | Docs | `pytest -k s19_qa06` | The runbook's "Administrators" section says to sign in as `admin` / `admin` right after installing, set a new password, create named administrators and disable `admin`, and keeps `create_admin` as the break-glass. The admin guide has "### Default account" under "## Users and roles". The PRD's Users and roles has a note with "S19" and "2026-12-04". S15-QA-11 passes. | NFR Maintainability |
| S19-QA-07 | manual | Fresh install | 1. In PowerShell: `set HTTP_PORT=38080& set HTTPS_PORT=38443& docker compose -f compose.yaml -p dccatalog-fresh up -d --wait` (empty volumes). 2. `docker compose -f compose.yaml -p dccatalog-fresh logs app` and look for the default account line. 3. Open `http://localhost:38080/sign-in/` (accept the test certificate if HTTPS is on). 4. Sign in as `admin` / `admin`, set a new password, open a few pages. 5. Sign out and look at the sign-in page. 6. `docker compose -f compose.yaml -p dccatalog-fresh down -v`. | Step 2 shows "Created the default administrator admin …". Step 3 shows the warning. Step 4 goes to "Set a new password" first, then the app works. Step 5: no warning. Restarting the stack before step 6 creates nothing new ("Users exist …" in the log). | Change request 2026-12-04 |

Standard gates (lint, Django checks, migrations check, full test suite) always run as well; they are not listed here.

## Assumptions

- A1 (agreed 2026-12-04): the default account is the fixed `admin` / `admin`, chosen by Abiy after the risk was explained. Its starting password is a deliberate exception to the 12-character rule; every password chosen afterwards follows the rules.
- A2: the account is created only when the user table is empty, so it appears on a fresh installation and nowhere else. It is never re-created; `create_admin` stays as the break-glass.
- A3: it is created at start-up by a command, not by a migration, so test databases and the existing development database don't get it.
- A4: the default account is recognised by its `user_created` event marked `default`, so no field is added.

## Open questions

- None that block.

## Risks

- Anyone on the bank's network who knows `admin` / `admin` can take over a fresh installation before the bank signs in. → Created only on an empty installation; the sign-in page warns until the password is changed; the runbook says to sign in first thing after installing; lockout after 5 failures; internal network only (NFR Hosting).
- A forgotten default account lingers. → The admin guide says to disable `admin` once named administrators exist, and the warning stays until its password is changed.

## Approvals

- 2026-12-04 v1 approved and locked by Abiy

## Amendments

None yet.

## Out-of-plan findings

## Work log

## QA record
