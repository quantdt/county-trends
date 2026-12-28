"""Response security headers.

WP-9 (Application engineer). Specification WP-9 asks for HTTPS with HSTS set
to one year, and a Content-Security-Policy header.

The policy is strict because the application earns it: there is no inline
script, no inline style, no third-party origin and no frame. Every asset is
served from the application's own origin by the USWDS build.
"""

from __future__ import annotations

from flask import Flask, Response, request

# One year, the duration WP-9 asks for.
HSTS_MAX_AGE_SECONDS = 31_536_000

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        # data: covers the favicon and any inline raster asset USWDS ships.
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        # Nothing here should ever be framed, and nothing frames anything.
        "frame-ancestors 'none'",
        "frame-src 'none'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ]
)

# A static host such as GitHub Pages cannot send response headers, so every
# page also carries the policy in a meta element. A meta policy cannot hold
# frame-ancestors (browsers ignore it there), so that directive is left out.
CONTENT_SECURITY_POLICY_META = "; ".join(
    part
    for part in CONTENT_SECURITY_POLICY.split("; ")
    if not part.startswith("frame-ancestors")
)

STATIC_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    # frame-ancestors covers modern browsers; this covers the rest.
    "X-Frame-Options": "DENY",
}


def strict_transport_security() -> str:
    return f"max-age={HSTS_MAX_AGE_SECONDS}; includeSubDomains; preload"


def register(app: Flask) -> None:
    """Attach the security headers to every response."""

    @app.context_processor
    def _policy() -> dict:
        return {"csp_meta": CONTENT_SECURITY_POLICY_META}

    @app.after_request
    def _headers(response: Response) -> Response:
        for name, value in STATIC_HEADERS.items():
            response.headers.setdefault(name, value)

        # HSTS is only meaningful over HTTPS. Sending it over plain HTTP is
        # ignored by browsers, and setting it on localhost would pin a
        # developer's machine to HTTPS for every project sharing that host.
        if request.is_secure:
            response.headers.setdefault(
                "Strict-Transport-Security", strict_transport_security()
            )

        return response
