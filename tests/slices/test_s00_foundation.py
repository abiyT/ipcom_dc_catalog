"""S00 · Project foundation: QA points S00-QA-01 to S00-QA-14 (automated ones).

Each test is named after its QA point so `pytest -k s00_qa03` runs exactly one point.
S00-QA-11 (smoke through nginx) and S00-QA-15 (git remote) are commands, see docs/QA.md.
"""

from __future__ import annotations

import ast
import csv
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.db import OperationalError, connection

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
STATIC = ROOT / "static"


# ---------------------------------------------------------------- helpers


def _settings_in_subprocess(env_overrides: dict[str, str | None]) -> subprocess.CompletedProcess:
    """Import config.settings in a fresh interpreter with a controlled environment."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "POSTGRES_"))}
    for key, value in env_overrides.items():
        if value is not None:
            env[key] = value
    code = (
        "import json, config.settings as s;"
        "print(json.dumps({'DEBUG': s.DEBUG, 'ALLOWED_HOSTS': s.ALLOWED_HOSTS,"
        "'NAME': s.DATABASES['default']['NAME'], 'ENGINE': s.DATABASES['default']['ENGINE'],"
        "'TIME_ZONE': s.TIME_ZONE}))"
    )
    return subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True
    )


def _css_blocks(css: str) -> list[tuple[str, str]]:
    """Return (selector-with-context, body) for every declaration block, @media included."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    blocks: list[tuple[str, str]] = []
    pos = 0
    stack: list[str] = []
    selector_start = 0
    while pos < len(css):
        ch = css[pos]
        if ch == "{":
            selector = css[selector_start:pos].strip()
            if selector.startswith("@"):
                stack.append(selector)
                selector_start = pos + 1
            else:
                end = css.index("}", pos)
                context = " ".join(stack)
                blocks.append(((context + " " + selector).strip(), css[pos + 1 : end]))
                pos = end
                selector_start = pos + 1
        elif ch == "}":
            if stack:
                stack.pop()
            selector_start = pos + 1
        pos += 1
    return blocks


def _declarations(body: str) -> dict[str, str]:
    out = {}
    for part in body.split(";"):
        if ":" in part:
            name, value = part.split(":", 1)
            out[name.strip()] = value.strip()
    return out


def _expected_tokens() -> tuple[dict[str, str], dict[str, str]]:
    """Read the Night and Print tokens from docs/design-system-decisions.md."""
    text = (DOCS / "design-system-decisions.md").read_text(encoding="utf-8")
    night_text = text.split("## Night theme tokens", 1)[1].split("##", 1)[0]
    print_text = text.split("## Print theme tokens", 1)[1].split("##", 1)[0]
    night: dict[str, str] = {}
    for name, value in re.findall(r"(--[a-z-]+) (#[0-9A-Fa-f]{6})", night_text):
        night[name] = value
    for media in ("fiber", "copper"):
        m = re.search(rf"--{media} #\w{{6}} / tint (#\w{{6}}) / text (#\w{{6}})", night_text)
        night[f"--{media}-tint"], night[f"--{media}-text"] = m.group(1), m.group(2)
    night["--spare"] = re.search(r"spare dashed (#\w{6})", night_text).group(1)
    prnt = dict(re.findall(r"(--p-[a-z]+) (#[0-9A-Fa-f]{6})", print_text))
    return night, prnt


def _token_values() -> tuple[dict[str, str], list[tuple[str, dict[str, str]]]]:
    css = (STATIC / "css" / "tokens.css").read_text(encoding="utf-8")
    blocks = [(sel, _declarations(body)) for sel, body in _css_blocks(css)]
    night = {}
    for sel, decls in blocks:
        if ":root" in sel and "@media" not in sel:
            night.update(decls)
    return night, blocks


def _hex_to_luminance(value: str) -> float:
    value = value.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    la, lb = _hex_to_luminance(a), _hex_to_luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "safe.directory=*", *args], cwd=ROOT, capture_output=True, text=True
    )


# ---------------------------------------------------------------- QA points


def test_s00_qa01_settings_from_environment():
    ok = _settings_in_subprocess(
        {
            "DJANGO_SECRET_KEY": "test-only-secret-key-for-qa01",
            "DJANGO_DEBUG": "0",
            "DJANGO_ALLOWED_HOSTS": "dc.example.local",
            "POSTGRES_DB": "x",
        }
    )
    assert ok.returncode == 0, ok.stderr
    values = json.loads(ok.stdout.strip().splitlines()[-1])
    assert values["DEBUG"] is False
    assert values["ALLOWED_HOSTS"] == ["dc.example.local"]
    assert values["NAME"] == "x"
    assert values["ENGINE"] == "django.db.backends.postgresql"
    assert values["TIME_ZONE"] == "Africa/Addis_Ababa"

    missing = _settings_in_subprocess({"DJANGO_DEBUG": "0", "DJANGO_SECRET_KEY": None})
    assert missing.returncode != 0
    assert "ImproperlyConfigured" in missing.stderr


@pytest.mark.django_db
def test_s00_qa02_postgresql_17():
    connection.ensure_connection()
    assert connection.vendor == "postgresql"
    assert 170000 <= connection.pg_version < 180000, connection.pg_version


@pytest.mark.django_db
def test_s00_qa03_health_page_uses_base_template(client, settings):
    settings.APP_VERSION = "9.9.9-qa03"
    response = client.get("/health/")
    assert response.status_code == 200
    html = response.content.decode()
    assert "Database: OK" in html
    assert "9.9.9-qa03" in html
    assert '<html lang="en" data-theme="night">' in html
    assert re.search(r'<a [^>]*href="#main"', html)
    assert '<main id="main"' in html
    assert "DC Catalog" in html
    assert 'href="/static/css/tokens.css"' in html
    assert 'href="/static/css/base.css"' in html
    assert re.search(r'<script [^>]*defer[^>]*src="/static/vendor/htmx.min.js"', html) or re.search(
        r'<script [^>]*src="/static/vendor/htmx.min.js"[^>]*defer', html
    )
    match = re.search(r"hx-headers='([^']+)'", html)
    assert match, "hx-headers missing on body"
    assert "X-CSRFToken" in json.loads(match.group(1))


def test_s00_qa04_health_page_reports_database_failure(client, monkeypatch):
    class BrokenConnection:
        def cursor(self):
            raise OperationalError("could not connect to server: secret-host:5432")

    monkeypatch.setattr("apps.core.views.connection", BrokenConnection())
    response = client.get("/health/")
    assert response.status_code == 503
    html = response.content.decode()
    assert "Database: unavailable" in html
    assert "secret-host" not in html
    assert "Traceback" not in html
    assert "OperationalError" not in html


def test_s00_qa05_tokens_match_design_system():
    expected_night, expected_print = _expected_tokens()
    assert len(expected_night) == 19
    assert len(expected_print) == 6
    night, blocks = _token_values()
    for name, value in expected_night.items():
        assert night.get(name, "").lower() == value.lower(), name

    print_attr = [d for s, d in blocks if '[data-theme="print"]' in s and "@media" not in s]
    print_media = [d for s, d in blocks if s.startswith("@media print")]
    assert print_attr and print_media
    for group in (print_attr, print_media):
        merged: dict[str, str] = {}
        for decls in group:
            merged.update(decls)
        for name, value in expected_print.items():
            assert merged.get(name, "").lower() == value.lower(), name


def test_s00_qa06_text_contrast_at_least_4_5():
    night, blocks = _token_values()
    prnt: dict[str, str] = {}
    for sel, decls in blocks:
        if '[data-theme="print"]' in sel and "@media" not in sel:
            prnt.update(decls)
    pairs = [
        (night[fg], night[bg])
        for fg in ("--ink", "--muted")
        for bg in ("--bg", "--surface", "--raised")
    ]
    pairs += [("#FFFFFF", night["--action"]), (prnt["--p-ink"], prnt["--p-paper"])]
    for fg, bg in pairs:
        assert _contrast(fg, bg) >= 4.5, (fg, bg, round(_contrast(fg, bg), 2))


def test_s00_qa07_fonts_and_htmx_served_locally(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    call_command("collectstatic", "--dry-run", "--noinput", verbosity=0)

    htmx = finders.find("vendor/htmx.min.js")
    assert htmx
    assert re.search(r'version:"2\.\d+\.\d+"', Path(htmx).read_text(encoding="utf-8"))

    families = {
        "Inter": "InterVariable",
        "JetBrains Mono": "JetBrainsMono",
        "Noto Sans Ethiopic": "NotoSansEthiopic",
    }
    for prefix in families.values():
        found = [p for p in (STATIC / "fonts").glob(f"{prefix}*.woff2")]
        assert found and all(finders.find(f"fonts/{p.name}") for p in found), prefix
        assert (STATIC / "fonts" / f"{prefix.replace('Variable', '')}-OFL.txt").exists() or (
            STATIC / "fonts" / f"{prefix}-OFL.txt"
        ).exists(), prefix

    base_css = (STATIC / "css" / "base.css").read_text(encoding="utf-8")
    faces = re.findall(r"@font-face\s*{([^}]*)}", base_css)
    declared = {}
    for face in faces:
        family = re.search(r'font-family:\s*"([^"]+)"', face).group(1)
        urls = re.findall(r'url\("([^"]+)"\)', face)
        declared.setdefault(family, []).extend(urls)
    for family in families:
        assert declared.get(family), family
        for url in declared[family]:
            assert url.startswith("../fonts/") and url.endswith(".woff2"), url
            assert finders.find("fonts/" + url.removeprefix("../fonts/")), url


def test_s00_qa08_no_secrets_can_be_committed():
    for path in (".env", ".venv/x", "staticfiles/x", "backup.dump", "server.key"):
        result = _git("check-ignore", "-q", "--no-index", path)
        assert result.returncode == 0, f"{path} is not ignored: {result.stderr}"

    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    example_values = dict(
        line.split("=", 1)
        for line in example.splitlines()
        if line.strip() and not line.startswith("#")
    )

    tree = ast.parse((ROOT / "config" / "settings.py").read_text(encoding="utf-8"))
    read_by_settings = {
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id.startswith("env")
        and node.args
        and isinstance(node.args[0], ast.Constant)
    }
    compose_text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    read_by_compose = set(re.findall(r"\$\{([A-Z_]+)", compose_text))
    assert read_by_settings, "settings read no environment variables"
    assert read_by_settings <= set(example_values), read_by_settings - set(example_values)
    assert set(example_values) <= read_by_settings | read_by_compose, (
        set(example_values) - read_by_settings - read_by_compose
    )
    for key in ("DJANGO_SECRET_KEY", "POSTGRES_PASSWORD"):
        assert example_values[key].startswith("change-me"), key


def test_s00_qa09_sources_moved_unchanged():
    prd = DOCS / "DC01 Port Mapping Catalog — Product Requirements Document.md"
    for path in (
        prd,
        DOCS / "SLICES.md",
        DOCS / "slices" / "S00-project-foundation.md",
        DOCS / "design-system-decisions.md",
        DOCS / "Wireframes" / "index.html",
    ):
        assert path.exists(), path
    wireframes = sorted(p.name for p in (DOCS / "Wireframes").glob("[0-9][0-9]-*.html"))
    assert len(wireframes) == 18, wireframes

    csv_path = ROOT / "data" / "corrected_links.csv"
    with csv_path.open(encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        rows = list(reader)
    assert ",".join(header) == (
        "link_id,type,media,trunk_type,usable_ports,end_a,end_b,status,source_cell,"
        "original_excel_text,note"
    )
    assert len(rows) == 377
    ids = [r[0] for r in rows]
    assert len(set(ids)) == 377
    assert sorted(ids) == [f"L{n:04d}" for n in range(1, 378)]

    for name in (
        prd.name,
        "SLICES.md",
        "slices",
        "design-system-decisions.md",
        "Wireframes",
        "corrected_links.csv",
    ):
        assert not (ROOT / name).exists(), f"{name} still at the repository root"


EXTERNAL_PATTERNS = [
    re.compile(r"""(?:src|href|action)\s*=\s*["']?\s*(?:https?:)?//""", re.I),
    re.compile(r"""url\(\s*["']?\s*(?:https?:)?//""", re.I),
    re.compile(r"""@import\s+(?:url\()?\s*["']?\s*(?:https?:)?//""", re.I),
]


@pytest.mark.django_db
def test_s00_qa10_no_external_urls(client):
    sources = {"rendered /health/": client.get("/health/").content.decode()}
    for folder, pattern in (
        (ROOT / "templates", "**/*.html"),
        (STATIC / "css", "*.css"),
        (STATIC / "vendor", "*.js"),
    ):
        for path in folder.glob(pattern):
            text = path.read_text(encoding="utf-8")
            if path.suffix == ".css":
                text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
            sources[str(path.relative_to(ROOT))] = text
    for name, text in sources.items():
        for pattern in EXTERNAL_PATTERNS:
            match = pattern.search(text)
            assert not match, (
                f"{name}: external reference near {text[match.start() : match.start() + 60]!r}"
            )


def test_s00_qa12_compose_shape():
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    services = compose["services"]
    # S15 amendment v2: the nightly backup helper runs next to app, db and nginx.
    assert set(services) == {"app", "db", "nginx", "backup"}
    for name, service in services.items():
        assert service.get("restart") == "unless-stopped", name
    db = services["db"]
    assert str(db["image"]).startswith("postgres:17")
    assert db.get("healthcheck", {}).get("test")
    data_volume = [v for v in db.get("volumes", []) if str(v).endswith("/var/lib/postgresql/data")]
    assert data_volume and data_volume[0].split(":")[0] in compose.get("volumes", {})
    assert services["app"]["depends_on"]["db"]["condition"] == "service_healthy"
    assert [n for n, s in services.items() if s.get("ports")] == ["nginx"]
    for name, service in services.items():
        env = service.get("environment") or {}
        items = env.items() if isinstance(env, dict) else (e.split("=", 1) for e in env)
        for key, value in items:
            if any(word in key for word in ("PASSWORD", "SECRET", "KEY")):
                assert str(value).startswith("${"), f"{name}.{key} is written inline"


def test_s00_qa13_base_css_type_and_narrow_screens():
    css = (STATIC / "css" / "base.css").read_text(encoding="utf-8")
    blocks = [(sel, _declarations(body)) for sel, body in _css_blocks(css)]
    universal = [d for s, d in blocks if s.startswith("*") and "box-sizing" in d]
    assert universal and universal[0]["box-sizing"] == "border-box"

    tokens = (STATIC / "css" / "tokens.css").read_text(encoding="utf-8")
    font_ui = re.search(r"--font-ui:\s*([^;]+);", tokens).group(1)
    assert font_ui.strip().startswith('"Inter"'), font_ui

    body = {}
    for sel, decls in blocks:
        if re.fullmatch(r"body", sel.split(" ")[-1]) and "@media" not in sel:
            body.update(decls)
    assert body.get("font-size") == "14px"
    assert body.get("font-family") == "var(--font-ui)"

    for sel, decls in blocks:
        targets = [part.strip() for part in sel.split(",")]
        if any(t in ("body", ".topbar", ".page", "main") for t in targets):
            for prop in ("width", "min-width"):
                if prop in decls:
                    px = re.match(r"(\d+)px", decls[prop])
                    assert not px or int(px.group(1)) <= 360, (sel, prop, decls[prop])


def test_s00_qa14_qa_doc_lists_gates():
    text = (DOCS / "QA.md").read_text(encoding="utf-8")
    for gate in ("G1", "G2", "G3", "G4", "G5", "G6"):
        assert re.search(rf"\|\s*{gate}\s*\|", text), gate
    for command in (
        "git status --porcelain",
        "ruff check .",
        "ruff format --check .",
        "python manage.py check",
        "python manage.py makemigrations --check --dry-run",
        "pytest -q",
        "docker compose build",
        "python scripts/smoke.py http://nginx",
    ):
        assert command in text, command
