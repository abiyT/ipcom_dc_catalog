# DC Catalog · deployment and restore runbook

How to install, run, back up and restore the DC01 Port Mapping Catalog on the client's server. Written for the IT team that runs the server; no Python knowledge is needed. Every command runs from the folder that holds the code (for example `/opt/dccatalog`), on the server, as a user allowed to run Docker.

On the server, every Docker command names the server file with `-f compose.yaml`. Without it, Docker also loads `compose.override.yaml`, which is for development only (plain HTTP, debug mode).

## Server

- One Linux virtual machine on the internal network (no internet exposure): 2 vCPU, 4 GB RAM, 40 GB disk (PRD).
- Docker Engine with the Compose plugin (`docker compose version` prints a version).
- Its clock synchronised (NTP). Two-step sign-in codes are time-based: a clock more than a minute off refuses them.
- Ports 80 and 443 reachable from the users' network. Port 80 only redirects to HTTPS.
- A DNS name for it, for example `dccatalog.example.local`. The examples below use that name.
- A network share (SMB or NFS) for the copies of the nightly backups, on another machine.

## Install

1. Get the code at the release tag, for example `slice/S15` or a later one:
   ```
   git clone <repository URL> /opt/dccatalog
   cd /opt/dccatalog
   git checkout slice/S15
   ```
2. Copy the settings file and edit it: `cp .env.example .env`, then `chmod 600 .env`. Never commit `.env` or copy it anywhere else. Set every value:

   | Setting | Value on the server |
   | --- | --- |
   | `DJANGO_SECRET_KEY` | A long random value, made once with `openssl rand -base64 48` and kept secret |
   | `DJANGO_DEBUG` | `0` |
   | `DJANGO_ALLOWED_HOSTS` | The server's names, comma-separated: `dccatalog.example.local,nginx` |
   | `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://dccatalog.example.local` |
   | `DJANGO_HTTPS` | `1` (secure cookies, HSTS, redirect to HTTPS) |
   | `APP_VERSION` | The release, for example `1.0.0` (shown in the page footer) |
   | `CATALOG_SITE` | `DC01` |
   | `CATALOG_PUBLIC_URL` | `https://dccatalog.example.local`, the address printed in every rack QR code |
   | `POSTGRES_DB`, `POSTGRES_USER` | Keep `dccatalog` |
   | `POSTGRES_PASSWORD` | A long random value (`openssl rand -base64 24`) |
   | `POSTGRES_HOST`, `POSTGRES_PORT` | Keep `db` and `5432` |
   | `HTTP_PORT`, `HTTPS_PORT` | `80` and `443` |
   | `BACKUP_TIME` | Time of the nightly backup, `02:30` |
   | `BACKUP_KEEP_DAYS` | `30` |
   | `BACKUP_OFFSITE_DIR` | The mounted network share, for example `/mnt/dccatalog-backups` |

3. Build the images: `docker compose -f compose.yaml build`.

## Certificate

nginx reads two PEM files from the `certs/` folder next to `compose.yaml`:

- `certs/cert.pem`: the server certificate followed by the intermediate certificates of the client's CA (the chain);
- `certs/key.pem`: its private key, unencrypted, readable only by root (`chmod 600 certs/key.pem`).

The certificate must name the server's DNS name (subject alternative name). The folder is never committed (`.gitignore`).

- **From a .pfx or .p12 file:** `openssl pkcs12 -in server.pfx -clcerts -nokeys -out certs/cert.pem`, then `openssl pkcs12 -in server.pfx -nocerts -nodes -out certs/key.pem`, and append the intermediate certificates to `cert.pem`.
- **Until the client's certificate arrives**, or on a test machine: `sh scripts/make_test_cert.sh` makes a self-signed pair for `localhost`, `nginx` and `127.0.0.1`, valid 30 days. It needs `openssl` on the host; on a development PC run it in the dev image: `docker compose run --rm --no-deps app sh scripts/make_test_cert.sh`. Browsers warn about a self-signed certificate.
- **Renewal:** replace both files, then `docker compose -f compose.yaml restart nginx`. Note the expiry date (`openssl x509 -in certs/cert.pem -noout -enddate`) in the IT calendar.

## Network share

The nightly backup copies each dump to `BACKUP_OFFSITE_DIR`, which must be a network share on another machine (PRD: copied off the VM).

1. Mount the share permanently, for example in `/etc/fstab`:
   - SMB: `//backupserver/dccatalog /mnt/dccatalog-backups cifs credentials=/root/.dccatalog-smb,uid=0,gid=0,file_mode=0600,dir_mode=0700 0 0`
   - NFS: `backupserver:/export/dccatalog /mnt/dccatalog-backups nfs defaults 0 0`
2. `mount -a`, then create the marker file once: `touch /mnt/dccatalog-backups/.dccatalog-offsite`. The backup copies only into a folder with this file, so it never fills the local disk when the share is not mounted; it logs a warning instead.
3. Set `BACKUP_OFFSITE_DIR=/mnt/dccatalog-backups` in `.env`.

## First start

1. `docker compose -f compose.yaml up -d --wait`. The app creates the database tables and collects its static files at start. All four services (`db`, `app`, `nginx`, `backup`) restart by themselves after a failure or a reboot.
2. Open `https://dccatalog.example.local/health/`: it must say "Database: OK". `http://` must redirect to `https://`.
3. `docker compose -f compose.yaml logs backup` must say "scheduled daily at 02:30, keeping 30 days".
4. Make a first backup to check the share: `docker compose -f compose.yaml run --rm backup now`. The log must say "wrote …", "copied to /offsite".

## Administrators

The PRD asks for at least 2 administrators, so one can unlock or reset the other.

1. **Straight after installing, sign in with the default account: `admin` / `admin`.** A fresh installation (no users yet) creates it on its first start; the app log shows "Created the default administrator admin …". Until its password is changed, the sign-in page warns that the default account still has its starting password, and anyone on the network who knows it could sign in, so do this first.
2. The app asks for a new password at once (at least 12 characters, not common, not only numbers); nothing else opens until it is set.
3. Create the named administrators and the viewers on Admin → Users (`/users/`); each gets a temporary password shown once. Then disable `admin` on Users (menu → Disable, with a reason) once two named administrators can sign in.
4. Ask every administrator to turn on two-step sign-in (account menu → Two-step sign-in). If one loses the phone, another administrator turns it off for them on the Users page, with a reason.
5. The default account is never created again on an installation that has users. If every administrator is locked out, create one from the command line; it prints a temporary password once:
   `docker compose -f compose.yaml run --rm app python manage.py create_admin --username first.admin --full-name "First Admin"`

## Production build and import

Data migration steps 3–5 of the PRD.

1. Confirm with the client that TR02 is identical to TR01 (S03 assumption). If not, correct the link list or the TR02 build first.
2. Build DC01 from the standard templates. Either sign in as an administrator: until DC01 exists, Home shows "DC01 isn't built yet" with a **Build DC01** button (keep or change the reason, then click it). Or from the server:
   `docker compose -f compose.yaml run --rm app python manage.py build_site DC01 --user first.admin`
   Both build the same 46 racks and record the build in the change log.
3. Dry-run the corrected link list, then commit it (all rows or none):
   `docker compose -f compose.yaml run --rm app python manage.py import_links data/corrected_links.csv`
   `docker compose -f compose.yaml run --rm app python manage.py import_links data/corrected_links.csv --commit --reason "Go-live import" --user first.admin`
   It must report 377 rows, 0 errors. A list with corrections from the audit can be uploaded on Import (`/import/`) instead.
4. Physical audit: check at least 2 IT racks and both network racks per pod, plus both telecom racks, against their pages. Fix mismatches with re-patches (each with a reason) or in the list before the import.
5. Make a backup: `docker compose -f compose.yaml run --rm backup now`.

## QR address and labels

1. Before printing, set the QR code address to `https://dccatalog.example.local`: Admin → QR address (`/qr/address/`), or `CATALOG_PUBLIC_URL` in `.env`. Each QR code holds the rack's permanent ID, so renaming a rack keeps its label working, but a new server address needs new labels.
2. Print the labels: Racks → Print rack QR labels (`/qr/labels/`), per room or for the whole site; fix one to each rack door.
3. Scan one with a phone on the internal Wi-Fi: it opens that rack's page after sign-in.

## Backups

- Every night at `BACKUP_TIME` the `backup` service writes `backups/dccatalog-YYYY-MM-DD-HHMM.dump` (a `pg_dump` custom-format file), reads it back with `pg_restore --list`, copies it to the network share and removes dumps older than `BACKUP_KEEP_DAYS` days in both places.
- Backup now (before an update, or to check): `docker compose -f compose.yaml run --rm backup now`.
- **Weekly check:** `docker compose -f compose.yaml logs --since 168h backup` shows a "wrote" and a "copied" line for each night. "FAILED" or "WARNING" lines need attention: usually the share is not mounted.
- Check the backup machinery itself (as at S15 QA): `docker compose -f compose.yaml run --rm --entrypoint sh backup /scripts/backup_check.sh` and `docker compose -f compose.yaml run --rm --entrypoint sh backup /scripts/restore_check.sh`; both end with "… check passed."
- The dumps contain everything, including password hashes and two-step keys: keep the share as protected as the server.

## Restore

To put a dump back into a running installation (all data is replaced by the dump):

1. Choose the dump, from `backups/` or from the share (copy it into `backups/`).
2. Stop the app: `docker compose -f compose.yaml stop app nginx`.
3. Restore: `docker compose -f compose.yaml run --rm --entrypoint sh backup /scripts/restore.sh /backups/dccatalog-YYYY-MM-DD-HHMM.dump` (or `latest` for the newest dump in `backups/`). It prints the racks, links and changes restored.
4. Start again: `docker compose -f compose.yaml up -d --wait`. The app applies any newer migrations at start.
5. Sign in and check the site overview and the latest changes on History.

## Restore test

The PRD requires a nightly backup to be restored on a test VM before go-live, and it is good practice once a year after that.

1. On the test VM (or a separate test stack), install as above with a test certificate and its own `.env`: `sh scripts/make_test_cert.sh`, then `docker compose -f compose.yaml up -d --wait`.
2. Copy last night's dump from the share into its `backups/` folder.
3. Restore it as in Restore, steps 2–4.
4. Sign in as an administrator of the production data and compare with production at the time of the dump: the site totals on the site overview, the number of racks and links, the latest changes on History, and an export. `scripts/compare_stack.py` prints these for a stack, so both can be compared line by line: `docker compose -f compose.yaml exec -T app python manage.py shell -c "exec(open('scripts/compare_stack.py').read())"`.
5. Record the date and the result in `docs/acceptance.md` (go-live) or the IT log (later tests). Then remove the test stack: `docker compose -f compose.yaml down -v`.

## Updates

1. Back up now (see Backups).
2. Get the new release: `git fetch --tags`, then `git checkout <tag>`. Compare `.env.example` with `.env` for new settings.
3. `docker compose -f compose.yaml build`, then `docker compose -f compose.yaml up -d --wait`. Database migrations run at start; static files get new versioned names, so browsers load the new styles at once.
4. Check `/health/` and sign in.
5. If something is wrong: `git checkout <previous tag>`, build and start again, and restore the backup from step 1 if the new release changed the database.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| A page says "Server error" | `docker compose -f compose.yaml logs --tail 200 app` |
| `/health/` says the database is unavailable | `docker compose -f compose.yaml ps` and `logs db`; check disk space (`df -h`) |
| Browser warns about the certificate | The certificate expired, or does not name the server; see Certificate |
| A user is locked out | 15 minutes, or an administrator unlocks it on Users |
| An administrator lost the phone with the authenticator app | Another administrator turns two-step sign-in off on Users (with a reason) |
| Two-step codes are always refused | The server's or the phone's clock is wrong; check NTP |
| Every administrator is locked out | `create_admin` (see Administrators) |
| No backup copy on the share | `logs backup`; mount the share and check the `.dccatalog-offsite` marker file |
| The disk is filling | `du -sh backups`; lower `BACKUP_KEEP_DAYS` only if the share still keeps 30 days |
| Old styles after an update | Reload the page once; file names are versioned since S15 |

Every six months, repeat a physical sample audit of the racks against the catalog (PRD risk: changes made without updating the app).
