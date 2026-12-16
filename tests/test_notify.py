# SPDX-License-Identifier: GPL-3.0-or-later
"""The plugin as packaged, against a stand-in for a Gotify server on 127.0.0.1: no
outside network. Run package.sh first; the tests unpack out/notify-<version>.tar.gz
with gexis-curator's own package check."""

from __future__ import annotations

import json
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from gexis_curator import packages

ROOT = Path(__file__).resolve().parents[1]
GOOD = "Gq7Rk2LmNp4StUvWx"
BAD = "Zz9Yy8Xx7Ww6Vv5Uu"


def built() -> Path:
    version = json.loads((ROOT / "notify" / "plugin.json").read_text())["version"]
    package = ROOT / "out" / f"notify-{version}.tar.gz"
    if not package.exists():
        pytest.fail("Run ./package.sh first: out/ has no package to test.")
    return package


@pytest.fixture(scope="session")
def plugin(tmp_path_factory: pytest.TempPathFactory) -> Any:
    folder = tmp_path_factory.mktemp("installed") / "notify"
    packages.unpack(built().read_bytes(), folder)
    sys.path.insert(0, str(folder))
    import curator_notify

    return curator_notify


@pytest.fixture
def gotify() -> Iterator[tuple[int, list[dict[str, Any]]]]:
    received: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length).decode()
            query = parse_qs(urlsplit(self.path).query)
            token = self.headers.get("X-Gotify-Key") or (query.get("token") or [""])[0]
            if token != GOOD:
                answer = {
                    "error": "Unauthorized",
                    "errorCode": 401,
                    "errorDescription": "you need to provide a valid access token",
                }
                self._send(401, answer)
                return
            received.append(json.loads(body))
            self._send(200, {"id": len(received)})

        def _send(self, status: int, answer: dict[str, Any]) -> None:
            data = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port, received
    server.shutdown()


def settings(port: int, token: str = GOOD, **toggles: bool) -> dict[str, Any]:
    return {
        "urls": f"gotify://127.0.0.1:{port}/{token}",
        "on_check": True,
        "on_match": True,
        "on_apply": False,
        **toggles,
    }


MATCH = {
    "event": "match",
    "title": "Matching finished",
    "body": "Music: 54 ready in the preview, 12 waiting for review.",
    "library": "Music",
}


def test_the_package_passes_the_curator_s_check() -> None:
    checked = packages.check(built().read_bytes())
    assert (checked.plugin.id, checked.plugin.kinds, checked.plugin.contacts) == (
        "notify",
        ("notifier",),
        "the services you set",
    )
    assert checked.plugin.hosts == ()


def test_a_message_reaches_gotify(plugin: Any, gotify: tuple[int, list[dict[str, Any]]]) -> None:
    port, received = gotify
    plugin.AppriseNotifier(settings(port)).notify(MATCH)
    assert [(m["title"], m["message"]) for m in received] == [(MATCH["title"], MATCH["body"])]


def test_an_event_whose_toggle_is_off_is_skipped(
    plugin: Any, gotify: tuple[int, list[dict[str, Any]]]
) -> None:
    port, received = gotify
    notifier = plugin.AppriseNotifier(settings(port, on_match=False))
    notifier.notify(MATCH)
    notifier.notify({**MATCH, "event": "undo"})  # shares on_apply, which is off
    assert received == []


def test_a_test_message_always_goes(plugin: Any, gotify: tuple[int, list[dict[str, Any]]]) -> None:
    port, received = gotify
    off = settings(port, on_check=False, on_match=False, on_apply=False)
    plugin.AppriseNotifier(off).notify({**MATCH, "event": "test", "title": "Test message"})
    assert [m["title"] for m in received] == ["Test message"]


def test_a_refused_token_raises_without_the_token(
    plugin: Any, gotify: tuple[int, list[dict[str, Any]]]
) -> None:
    port, received = gotify
    with pytest.raises(RuntimeError) as failed:
        plugin.AppriseNotifier(settings(port, token=BAD)).notify(MATCH)
    reason = str(failed.value)
    assert reason.startswith("Not sent: ") and "401" in reason
    assert BAD not in reason and f"{port}/{BAD}" not in reason
    assert received == []


def test_an_address_apprise_can_t_read_names_only_its_kind(plugin: Any) -> None:
    secret = "nosuchservice://hostname/" + BAD
    with pytest.raises(ValueError) as failed:
        plugin.AppriseNotifier({"urls": secret, "on_match": True}).notify(MATCH)
    assert str(failed.value) == "Apprise can’t read an address of the kind nosuchservice://."
    assert BAD not in str(failed.value)


def test_no_address_set(plugin: Any) -> None:
    with pytest.raises(ValueError, match=r"No address is set: add one under Where to send\."):
        plugin.AppriseNotifier({"urls": "  ", "on_match": True}).notify(MATCH)


def test_scrub_takes_out_every_part_that_may_hold_a_secret(plugin: Any) -> None:
    address = "gotifys://user:pa55word@gotify.example.org/AbCdEf123?priority=5&token=xyzxyz"
    said = f"Failed to send to {address} as user with pa55word, AbCdEf123 and xyzxyz."
    clean = plugin.scrub(said, [address])
    for secret in ("pa55word", "AbCdEf123", "xyzxyz", address):
        assert secret not in clean
    # The host alone says where, and stays.
    assert plugin.scrub("gotify.example.org answered 401.", [address]) == (
        "gotify.example.org answered 401."
    )


def test_a_reason_that_holds_the_address_is_scrubbed(
    plugin: Any, gotify: tuple[int, list[dict[str, Any]]], monkeypatch: pytest.MonkeyPatch
) -> None:
    port, _ = gotify
    address = f"gotify://127.0.0.1:{port}/{BAD}"

    def failing(self: Any, **_kwargs: Any) -> bool:
        plugin.apprise.logger.warning(f"Could not send to {address}; token {BAD} refused.")
        return False

    monkeypatch.setattr(plugin.apprise.Apprise, "notify", failing)
    with pytest.raises(RuntimeError) as failed:
        plugin.AppriseNotifier(settings(port, token=BAD)).notify(MATCH)
    assert BAD not in str(failed.value) and address not in str(failed.value)
    assert str(failed.value).startswith("Not sent: Could not send to …")
