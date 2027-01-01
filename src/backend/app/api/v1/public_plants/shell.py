"""The small HTML page at ``/p/{address}``: what a link preview reads, and the way into the app (REQ-055 PS-UX-019).

The app is made of scripts, and what makes a link preview runs none. So the address answers with this page first. It
leads on to the same address with :data:`APP_MARKER`, and there the web server answers with the app. Called with the
marker itself it does not lead on again: a deployment without that rule shows a page that stands still, not one that
loads for ever.
"""

from __future__ import annotations

from html import escape

from app.domain.models.public_projection import PublicPage

APP_MARKER = "app"
_ONWARD = f"?{APP_MARKER}=1"

_BIO_EXCERPT = 200
_TITLE = "Kamerplanter"

#: A document of its own, beside the policy of the API: pictures of this installation, and nothing that runs.
SHELL_CSP = "default-src 'none'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def shell_page(page: PublicPage | None, *, app_base_url: str, leads_on: bool) -> str:
    """Without ``page`` always the same text. It names no address, so two addresses cannot be told apart by it."""
    tells = page is not None and page.shows_link_preview
    head = _preview(page, app_base_url) if page is not None and tells else [f"<title>{_TITLE}</title>"]
    if leads_on:
        head.append(f'<meta http-equiv="refresh" content="0;url={_ONWARD}">')
    name = escape(page.profile.display_name) if page is not None and tells else _TITLE
    language = escape(page.language, quote=True) if page is not None else "de"
    return "\n".join(
        [
            "<!doctype html>",
            f'<html lang="{language}">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<meta name="referrer" content="no-referrer">',
            *head,
            "</head>",
            "<body>",
            f"<h1>{name}</h1>",
            *([f'<p><a href="{_ONWARD}">Weiter / Continue</a></p>'] if leads_on else []),
            "</body>",
            "</html>",
            "",
        ]
    )


def _preview(page: PublicPage, app_base_url: str) -> list[str]:
    base = app_base_url.rstrip("/")
    profile = page.profile
    kind = profile.common_name or profile.scientific_name
    title = f"{profile.display_name} · {kind}" if kind else profile.display_name
    properties = {"og:type": "website", "og:title": title}
    if profile.bio:
        properties["og:description"] = _excerpt(profile.bio)
    if page.token is None:
        properties["og:url"] = f"{base}/p/{page.slug}"
    if profile.avatar_url:
        properties["og:image"] = f"{base}{profile.avatar_url}"
    return [
        f"<title>{escape(title)}</title>",
        *(f'<meta property="{name}" content="{escape(text, quote=True)}">' for name, text in properties.items()),
    ]


def _excerpt(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= _BIO_EXCERPT else f"{line[: _BIO_EXCERPT - 1].rstrip()}…"
