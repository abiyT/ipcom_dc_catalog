"""HTTPS check of the server stack (S15-QA-02). Standard library only.

Run inside the Compose network of the server stack, for example (one line):

    docker compose -f compose.yaml -p dccatalog-https run --rm app
        python scripts/https_check.py nginx

Plain HTTP must redirect to HTTPS; HTTPS must answer with HSTS and secure cookies; TLS 1.1
must be refused; style sheets must have versioned names. The test certificate is self-signed,
so it is not verified here. Exits 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import http.client
import re
import ssl
import sys
import warnings


def insecure_context(**versions) -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    for name, value in versions.items():
        setattr(context, name, value)
    return context


def get(host: str, path: str, *, secure: bool, context=None):
    if secure:
        conn = http.client.HTTPSConnection(host, 443, timeout=10, context=context)
    else:
        conn = http.client.HTTPConnection(host, 80, timeout=10)
    conn.request("GET", path, headers={"User-Agent": "dccatalog-https-check"})
    response = conn.getresponse()
    body = response.read().decode("utf-8", "replace")
    headers = {k.lower(): v for k, v in response.getheaders()}
    cookies = [v for k, v in response.getheaders() if k.lower() == "set-cookie"]
    conn.close()
    return response.status, headers, cookies, body


def main(host: str) -> int:
    failures: list[str] = []

    def check(ok: bool, message: str) -> None:
        print(("ok    " if ok else "FAIL  ") + message)
        if not ok:
            failures.append(message)

    status, headers, _, _ = get(host, "/sign-in/", secure=False)
    location = headers.get("location", "")
    check(
        status == 301 and location.startswith("https://") and location.endswith("/sign-in/"),
        f"http://{host}/sign-in/ redirects to HTTPS ({status} {location})",
    )

    context = insecure_context()
    status, _, _, body = get(host, "/health/", secure=True, context=context)
    check(status == 200 and "Database: OK" in body, f"https://{host}/health/ is 200 ({status})")

    status, headers, cookies, body = get(host, "/sign-in/", secure=True, context=context)
    hsts = headers.get("strict-transport-security", "")
    check(status == 200, f"https://{host}/sign-in/ is 200 ({status})")
    check(hsts.startswith("max-age=31536000"), f"HSTS header ({hsts or 'missing'})")
    csrf = [c for c in cookies if c.startswith("csrftoken=")]
    check(bool(csrf) and "secure" in csrf[0].lower(), "csrftoken cookie is Secure")

    styles = re.findall(r'href="(/static/css/[^"]+\.css)"', body)
    versioned = [s for s in styles if re.search(r"\.[0-9a-f]{12}\.css$", s)]
    check(bool(styles) and versioned == styles, f"style sheets have versioned names ({styles[:2]})")
    for path in styles:
        code = get(host, path, secure=True, context=context)[0]
        check(code == 200, f"{path} loads ({code})")

    try:
        old = insecure_context()
        # Let this client offer TLS 1.1 (OpenSSL 3 forbids it by default), so the refusal
        # comes from the server.
        old.set_ciphers("DEFAULT@SECLEVEL=0")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            old.minimum_version = ssl.TLSVersion.TLSv1_1
            old.maximum_version = ssl.TLSVersion.TLSv1_1
        get(host, "/health/", secure=True, context=old)
        refused = False
    except (ssl.SSLError, OSError, ValueError):
        refused = True
    check(refused, "TLS 1.1 is refused")

    if failures:
        print(f"HTTPS check failed: {len(failures)} problem(s).")
        return 1
    print("HTTPS check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "nginx"))
