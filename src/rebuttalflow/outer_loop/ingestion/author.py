"""Personal-terminal OpenReview authentication; never invoked by the orchestrator."""

import getpass
import re
import sys
import warnings
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stdout
from typing import Any
from urllib.parse import parse_qs, urlsplit

from rebuttalflow.controller.project import StateError
from rebuttalflow.outer_loop.ingestion import OpenReviewReadOnlyClient

API = "https://api2.openreview.net"


def forum_id(value: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_-]+", value):
        return value
    try:
        url = urlsplit(value)
        ids = parse_qs(url.query, keep_blank_values=True).get("id", [])
        if (
            url.scheme == "https"
            and url.netloc == "openreview.net"
            and url.path == "/forum"
            and len(ids) == 1
            and re.fullmatch(r"[A-Za-z0-9_-]+", ids[0])
        ):
            return ids[0]
    except ValueError:
        pass
    raise StateError(
        "invalid_forum_url",
        "forum",
        "Invalid OpenReview forum",
        "Use the https://openreview.net/forum?id=... link or its forum ID.",
        2,
    )


def credentials() -> tuple[str, str]:
    remedy = "Run review sync in your personal terminal; never send credentials to the agent."
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise StateError(
            "author_terminal_required",
            "openreview",
            "Interactive author login required",
            remedy,
            5,
        )
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            print("OpenReview email: ", end="", file=sys.stderr, flush=True)
            email = input().strip()
            password = (
                getpass.getpass("OpenReview password (hidden): ") if email else ""
            )
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        email = password = ""
    if not email or not password:
        raise StateError(
            "author_login_cancelled", "openreview", "No login submitted", remedy, 5
        )
    return email, password


class _LoginSession:
    """The SDK may post to authentication endpoints only, without redirects."""

    def __init__(self, session: Any):
        self.session = session

    def post(self, url: str, **kwargs: Any) -> Any:
        if url not in {API + "/login", API + "/mfa/challenge", API + "/mfa/verify"}:
            raise ValueError("Unexpected authentication endpoint")
        # The SDK's HTTP exception may contain the response body or an MFA token.
        # Report only the allowlisted operation and status, never the remote message.
        step = url.removeprefix(API + "/")
        try:
            response = self.session.post(
                url, allow_redirects=False, timeout=(5, 30), **kwargs
            )
        except OSError:
            raise StateError(
                "author_login_network",
                "openreview",
                f"No usable HTTP response during {step}",
                "Check the connection to api2.openreview.net in your personal terminal before retrying.",
                5,
            ) from None
        status = response.status_code
        if not 200 <= status < 300:
            hint = "Check the sign-in flow on the official OpenReview website before retrying."
            if status == 401:
                hint = "Verify your account sign-in or current MFA code on the official website."
            elif status == 403:
                hint = "Check access in your own browser. The harness will not bypass an access challenge."
            elif status == 429:
                hint = "Stop login attempts and wait for the service's rate limit to clear."
            raise StateError(
                "author_login_http",
                "openreview",
                f"OpenReview rejected {step} (HTTP {status})",
                hint,
                5,
            )
        return response


class AuthorReviewSource(OpenReviewReadOnlyClient):
    name = "openreview-author-v2"

    def __init__(self, review_invitation: str | None = None):
        super().__init__(API, review_invitation)

    @contextmanager
    def _session(self) -> Iterator[Any]:
        client = self._client()
        with client.session as session:
            session.trust_env = False
            email, password = credentials()
            client.session = _LoginSession(session)
            try:
                with redirect_stdout(sys.stderr):
                    client.login_user(email, password, expiresIn=600)
                if not client.token:
                    raise ValueError("No author session")
                session.headers.update(client.headers)
            except StateError:
                raise
            except Exception:  # noqa: BLE001 - SDK errors may echo private login responses.
                raise StateError(
                    "author_login_failed",
                    "openreview",
                    "OpenReview author login did not complete",
                    "Check your connection, account and MFA in your personal terminal, then retry.",
                    5,
                ) from None
            finally:
                del password
            yield session
