"""Smoke check through nginx (S00-QA-11).

Run inside the Compose network so it behaves the same on Windows and Linux:

    docker compose up -d --wait
    docker compose run --rm app python scripts/smoke.py http://nginx

Exits 0 when every check passes, 1 otherwise. Standard library only.
"""

from __future__ import annotations

import sys
import urllib.error
import urllib.request

CHECKS = [
    # path, text the body must contain (or None), must have a Cache-Control header
    ("/health/", "Database: OK", False),
    ("/static/css/tokens.css", "--bg", True),
    ("/static/css/base.css", "@font-face", True),
    ("/static/vendor/htmx.min.js", None, True),
    ("/static/fonts/InterVariable.woff2", None, True),
]


def fetch(url: str) -> tuple[int, dict[str, str], bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": "dccatalog-smoke"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return (
                response.status,
                {k.lower(): v for k, v in response.headers.items()},
                response.read(),
            )
    except urllib.error.HTTPError as error:
        return error.code, {k.lower(): v for k, v in error.headers.items()}, error.read()


def main(base_url: str) -> int:
    base_url = base_url.rstrip("/")
    failures = 0
    for path, must_contain, needs_cache in CHECKS:
        problems = []
        try:
            status, headers, body = fetch(base_url + path)
        except OSError as error:
            print(f"FAIL {path}: {error}")
            failures += 1
            continue
        if status != 200:
            problems.append(f"status {status}")
        if not headers.get("server", "").startswith("nginx"):
            problems.append(f"Server header is {headers.get('server')!r}, expected nginx")
        if must_contain and must_contain.encode() not in body:
            problems.append(f"body does not contain {must_contain!r}")
        if needs_cache and "cache-control" not in headers:
            problems.append("no Cache-Control header")
        if problems:
            failures += 1
            print(f"FAIL {path}: " + "; ".join(problems))
        else:
            print(f"ok   {path} ({status}, {len(body)} bytes)")
    print("Smoke check passed." if not failures else f"Smoke check failed: {failures} problem(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://nginx"))
