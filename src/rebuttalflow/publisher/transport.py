"""One TLS request to a fixed origin. No retries, redirects, proxies or credential files."""

import json
import os
import subprocess
import sys
from http.client import HTTPSConnection

from rebuttalflow.controller.approval_ctrl import gate
from rebuttalflow.publisher.verifier import Payload


def credential() -> str:
    # Only a directly launched human process can receive an injected token.
    # The regular CLI launches the Publisher with no inherited secrets.
    token = os.environ.get("OPENREVIEW_PUBLISHER_TOKEN", "")
    if not token and sys.platform == "darwin":
        try:
            found = subprocess.run(
                [
                    "/usr/bin/security",
                    "find-generic-password",
                    "-s",
                    "org.rebuttalflow.publisher",
                    "-w",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=True,
                timeout=30,
            )
            token = found.stdout.decode("ascii").strip()
        except (OSError, UnicodeError, subprocess.SubprocessError):
            raise gate(
                "Dedicated Publisher Keychain item unavailable; no request sent"
            ) from None
    if (
        not token
        or not token.isascii()
        or not token.isprintable()
        or any(c.isspace() for c in token)
    ):
        raise gate(
            "Inject a bearer token into the separate human Publisher environment"
        )
    return token


def send(token: str, payload: Payload) -> Payload:
    conn = HTTPSConnection("api2.openreview.net", timeout=15)
    try:
        conn.request(
            "POST",
            "/notes/edits",
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + token,
            },
        )
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            raise ValueError("No successful note edit receipt")
        result: object = json.loads(response.read(1_048_577))
        if not isinstance(result, dict):
            raise TypeError("Invalid note edit receipt")
        return result
    finally:
        conn.close()
