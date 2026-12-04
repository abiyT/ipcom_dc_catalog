"""Rack QR codes (FR-10, FR-11; WF-16 note 1, WF-17 note 4).

Each rack's QR code encodes `<QR code address>/q/<rack QR key>/`, the rack's public phone page
(S18). The key is random and unguessable, so a label opens only its own rack without sign-in,
and it never changes, so a renamed or moved rack keeps its code (S10 A1, S18 A2). Signed-in
pages inside the app keep using `/r/<rack ID>/`.
Codes are made with segno and never stored: a full QR code (not Micro) at error level M, with
the standard quiet zone of 4 modules.
"""

from __future__ import annotations

from dataclasses import dataclass

import segno
from django.conf import settings
from django.urls import reverse
from django.utils.html import escape

QUIET_ZONE = 4
ERROR_LEVEL = "m"


SOURCE_SETTING = "setting"
SOURCE_ENV = "env"
SOURCE_PAGE = "page"


def detected_base(request) -> str:
    """The address the browser used for this page, port included (nginx passes it on)."""
    return request.build_absolute_uri("/").rstrip("/")


def configured_base() -> tuple[str, str]:
    """(address, source) set by an administrator, else from .env; ('', '') when neither.

    Order of use (S10 amendment v2, A9): the administrator's setting in the app, then
    `CATALOG_PUBLIC_URL`, then the address of the current page.
    """
    from .models import CatalogSetting

    stored = CatalogSetting.objects.filter(pk=1).values_list("qr_base_url", flat=True).first()
    if stored:
        return stored.rstrip("/"), SOURCE_SETTING
    env = (settings.CATALOG_PUBLIC_URL or "").strip().rstrip("/")
    if env:
        return env, SOURCE_ENV
    return "", ""


def public_base(request=None) -> str:
    """The server address phones use, without a trailing slash."""
    base, _ = configured_base()
    if base:
        return base
    if request is not None:
        return detected_base(request)
    return ""


def public_url_set() -> bool:
    return bool(configured_base()[0])


def rack_url(rack, request=None, base: str | None = None) -> str:
    """What the rack's QR code encodes: its public phone page by QR key (S18).

    Pass `base` (from `public_base`) when making many codes, to read the setting once.
    """
    if base is None:
        base = public_base(request)
    return f"{base}{reverse('catalog:public_rack', args=[rack.qr_key])}"


def make(url: str):
    """The QR code for `url` (segno): full QR, error level M, no automatic error boost."""
    return segno.make_qr(url, error=ERROR_LEVEL, boost_error=False)


@dataclass
class Code:
    """A QR code as dark-module runs on a square grid that includes the quiet zone."""

    url: str
    size: int
    runs: list[tuple[int, int, int]]  # (row, first column, length), all in modules
    version: int
    error: str

    @property
    def dark_modules(self) -> int:
        return sum(length for _, _, length in self.runs)


def runs_of(matrix) -> list[tuple[int, int, int]]:
    """Horizontal runs of dark modules, offset by the quiet zone."""
    runs = []
    for r, row in enumerate(matrix):
        c = 0
        width = len(row)
        while c < width:
            if row[c]:
                start = c
                while c < width and row[c]:
                    c += 1
                runs.append((r + QUIET_ZONE, start + QUIET_ZONE, c - start))
            else:
                c += 1
    return runs


def code(url: str) -> Code:
    qr = make(url)
    matrix = qr.matrix
    return Code(
        url=url,
        size=len(matrix) + 2 * QUIET_ZONE,
        runs=runs_of(matrix),
        version=qr.version,
        error=str(qr.error).upper(),
    )


def svg(qr: Code, title: str, css_class: str = "qr") -> str:
    """Inline SVG for screens: a white square with one dark path, drawn to any size by CSS."""
    path = "".join(f"M{c} {r}h{n}v1h-{n}z" for r, c, n in qr.runs)
    n = qr.size
    return (
        f'<svg class="{css_class}" viewBox="0 0 {n} {n}" role="img" '
        f'xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">'
        f"<title>{escape(title)}</title>"
        f'<rect width="{n}" height="{n}" fill="#fff"/>'
        f'<path d="{path}" fill="#111827"/></svg>'
    )
