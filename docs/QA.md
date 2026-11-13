# QA gates

Every slice is checked with these gates before it ships, and `work-slice` runs them as a dry run before a slice is marked `ready`. After the gates come the slice's own QA points from its plan in `docs/slices/`.

## How to run commands

Everything runs in Docker Compose. Python commands run in the `app` service, which uses the dev image (pytest, ruff, git) and your working copy, because `compose.override.yaml` is loaded automatically:

```
docker compose run --rm app <command>
```

Start the stack first when a gate or QA point needs it: `docker compose up -d --wait`.

If Docker is not available on the machine, the gates cannot be run in full. Say so in the slice's QA record instead of skipping a gate.

## Gates

| ID | Gate | Command | Passes when |
| --- | --- | --- | --- |
| G1 | Clean change set | `git status --porcelain`, then the secrets check below | Only this slice's files are changed, and no secrets are staged |
| G2 | Lint and format | `docker compose run --rm app ruff check .` and `docker compose run --rm app ruff format --check .` | Both exit 0 |
| G3 | Django system checks | `docker compose run --rm app python manage.py check` (from S15 also `python manage.py check --deploy` with production settings) | No errors |
| G4 | Migrations complete | `docker compose run --rm app python manage.py makemigrations --check --dry-run` | "No changes detected" |
| G5 | Full test suite (regression) | `docker compose run --rm app pytest -q` | All tests pass; none skipped without a recorded reason |
| G6 | Images build | `docker compose build` and `docker compose -f compose.yaml build` | Both succeed (dev and prod images) |

### Secrets check (part of G1)

```
git ls-files --cached --others --exclude-standard | grep -iE '(^|/)\.env$|\.pem$|\.key$|\.p12$|\.dump$|\.sql(\.gz)?$'
```

Passes when it prints nothing. Also read the diff (`git diff --cached`) for passwords, tokens or keys written into code.

### Smoke check through nginx

Run after G6 for any slice that changes the stack, templates or static files (always for S00):

```
docker compose up -d --wait
docker compose run --rm app python scripts/smoke.py http://nginx
```

Passes when it ends with "Smoke check passed."

## Running one QA point

Automated QA points are tests named after the point, so one point runs on its own with:

```
docker compose run --rm app pytest -k s00_qa03
```

and a whole slice with `pytest -k s00_qa`.

## Rules

- G5 runs every test, including the QA tests of all shipped slices; that is the regression suite.
- Never pass a gate by changing its command, adding ignore rules or skipping tests. If a gate is wrong for the project, change this file through a plan amendment.
