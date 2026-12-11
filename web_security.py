import os
import base64
import binascii
import secrets

from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


def install_web_security(app: FastAPI):
    """Protect Coach Cram's web interface and API."""

    # -------- LOAD SECURITY CONFIGURATION --------
    auth_required = (
        os.getenv("COACH_CRAM_AUTH_REQUIRED", "true")
        .strip()
        .lower() != "false"
    )
    username = os.getenv("COACH_CRAM_USERNAME", "")
    password = os.getenv("COACH_CRAM_PASSWORD", "")

    allowed_origin = (
        os.getenv("COACH_CRAM_ORIGIN")
        or os.getenv("RENDER_EXTERNAL_URL")
        or ""
    ).strip().rstrip("/")

    if auth_required and (
        not username
        or not username.isascii()
        or ":" in username
    ):

        raise RuntimeError(
            "A valid COACH_CRAM_USERNAME is required."
        )

    if auth_required and (
        len(password) < 32
        or not password.isascii()
    ):

        raise RuntimeError(
            "COACH_CRAM_PASSWORD must contain "
            "at least 32 ASCII characters."
        )

    origin = urlsplit(allowed_origin)

    if (
        origin.scheme not in {"http", "https"}
        or not origin.hostname
        or origin.path
        or origin.query
        or origin.fragment
        or origin.username is not None
        or origin.password is not None
    ):

        raise RuntimeError(
            "COACH_CRAM_ORIGIN must be a valid origin."
        )

    # Only allow unencrypted HTTP during local development

    if (
        origin.scheme == "http"
        and origin.hostname not in {
            "127.0.0.1",
            "localhost",
            "::1"
        }
    ):

        raise RuntimeError(
            "Remote Coach Cram deployments require HTTPS."
        )

    allow_public_access = (
        os.getenv("COACH_CRAM_ALLOW_PUBLIC_ACCESS", "false")
        .strip()
        .lower() == "true"
    )
    if (
        not auth_required
        and not allow_public_access
        and origin.hostname not in {
            "127.0.0.1",
            "localhost",
            "::1"
        }
    ):
        raise RuntimeError(
            "Public unauthenticated access must be "
            "explicitly enabled."
        )

    allowed_host = origin.netloc.lower()

    expected_username = username.encode("utf-8")
    expected_password = password.encode("utf-8")


    # -------- AUTHENTICATION --------

    def credentials_are_valid(request: Request) -> bool:

        authorization = request.headers.get(
            "authorization", ""
        )

        scheme, separator, encoded = authorization.partition(" ")

        if (
            scheme.lower() != "basic"
            or not separator
            or not encoded
        ):

            return False

        try:

            decoded = base64.b64decode(
                encoded,
                validate=True
            )

            supplied_username, separator, supplied_password = (
                decoded.partition(b":")
            )

            if not separator:
                return False

        except (ValueError, binascii.Error):

            return False

        username_matches = secrets.compare_digest(
            supplied_username,
            expected_username
        )

        password_matches = secrets.compare_digest(
            supplied_password,
            expected_password
        )

        return username_matches and password_matches


    # -------- SECURITY HEADERS --------

    def secure_response(response):

        response.headers["Cache-Control"] = "no-store"

        response.headers["X-Content-Type-Options"] = (
            "nosniff"
        )

        response.headers["X-Frame-Options"] = "DENY"

        response.headers["Referrer-Policy"] = (
            "no-referrer"
        )

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "frame-ancestors 'none'; "
            "base-uri 'none'; "
            "form-action 'self';"
        )

        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )

        if origin.scheme == "https":

            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000"
            )

        return response


    # -------- SECURITY MIDDLEWARE --------

    @app.middleware("http")
    async def protect_application(
        request: Request,
        call_next
    ):

        # Allow Render to check application health
        # without knowing our login credentials.

        if (
            request.method == "GET"
            and request.url.path == "/api/health"
        ):

            response = await call_next(request)

            return secure_response(response)


        # Reject unexpected Host headers

        if (
            request.headers.get("host", "").lower()
            != allowed_host
        ):

            return secure_response(
                JSONResponse(
                    status_code=400,
                    content={
                        "detail": "Invalid request host."
                    }
                )
            )


        # Require authentication for all other requests

        if auth_required and not credentials_are_valid(request):

            return secure_response(
                JSONResponse(
                    status_code=401,
                    content={
                        "detail": "Authentication required."
                    },
                    headers={
                        "WWW-Authenticate": (
                            'Basic realm="Coach Cram"'
                        )
                    }
                )
            )


        # -------- CSRF PROTECTION --------

        if request.method not in {"GET", "HEAD", "OPTIONS"}:

            request_origin = request.headers.get(
                "origin"
            )

            if request_origin != allowed_origin:

                return secure_response(
                    JSONResponse(
                        status_code=403,
                        content={
                            "detail": (
                                "Request origin is not authorized."
                            )
                        }
                    )
                )


        # Allow the authorized request to continue

        response = await call_next(request)

        return secure_response(response)

    if auth_required:    
        print("[security] Web authentication enabled.")
    else:
        print("[security] Web authentication disabled.")
    print("[security] Origin validation enabled.")
    print("[security] Security headers enabled.")