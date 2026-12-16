# SPDX-License-Identifier: GPL-3.0-or-later
"""Notifications for gexis-curator, through Apprise (a notifier of contract 1).

The curator words each message and calls notify(); this plugin only sends it to the
addresses set under Where to send. A test message always goes; the others only for
the events whose toggle is on. Anything that keeps a message from being sent raises,
with a reason that never holds an address or its token: the curator keeps the reason
for the plugin's row.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

import apprise

# Each event's toggle; applying and putting back share one.
TOGGLES = {"check": "on_check", "match": "on_match", "apply": "on_apply", "undo": "on_apply"}
# Anything this long and plain is taken for a token, wherever it appears in a reason.
# No dots: a host name stays, as it says where a message was going.
_TOKENISH = re.compile(r"[A-Za-z0-9_\-~%+]{16,}")


def _secrets(address: str) -> list[str]:
    """The parts of an address that may hold a secret: the whole address, its user,
    password, path segments and query values. The host stays: it says where."""
    found = [address]
    try:
        parts = urlsplit(address)
    except ValueError:
        return found
    found += [p for p in (parts.username, parts.password) if p]
    found += [segment for segment in parts.path.split("/") if segment]
    found += [value for _key, value in parse_qsl(parts.query) if value]
    found += [unquote(s) for s in found]
    # The longest first, so a part inside another doesn't leave the rest behind.
    return sorted({s for s in found if len(s) >= 3}, key=len, reverse=True)


def scrub(text: str, addresses: list[str]) -> str:
    for address in addresses:
        for secret in _secrets(address):
            text = text.replace(secret, "…")
    return _TOKENISH.sub("…", text)


def _scheme(address: str) -> str:
    scheme = address.partition("://")[0] if "://" in address else ""
    return scheme if re.fullmatch(r"[A-Za-z][A-Za-z0-9+.-]{0,30}", scheme) else "unknown"


class AppriseNotifier:
    def __init__(self, settings: Mapping[str, Any]) -> None:
        self.settings = dict(settings)
        self.addresses = str(self.settings.get("urls") or "").split()

    def notify(self, message: Mapping[str, Any]) -> None:
        event = str(message.get("event"))
        toggle = TOGGLES.get(event)
        if event != "test" and (toggle is None or not self.settings.get(toggle)):
            return
        if not self.addresses:
            raise ValueError("No address is set: add one under Where to send.")
        # Kept in memory only: the plugin writes no files.
        sender = apprise.Apprise(asset=apprise.AppriseAsset(storage_mode="memory"))
        for address in self.addresses:
            with apprise.LogCapture(level=logging.WARNING, fmt="%(message)s"):
                added = sender.add(address)
            if not added:
                raise ValueError(
                    f"Apprise can’t read an address of the kind {_scheme(address)}://."
                )
        with apprise.LogCapture(level=logging.WARNING, fmt="%(message)s") as captured:
            sent = sender.notify(title=str(message["title"]), body=str(message["body"]))
        if not sent:
            said = " ".join(line.strip() for line in captured.getvalue().splitlines())
            reason = scrub(said, self.addresses) or "Apprise gave no reason."
            raise RuntimeError(f"Not sent: {reason}")
