# SPDX-License-Identifier: GPL-3.0-or-later
"""The plugin as packaged, against stand-ins for a Gotify and an ntfy server on
127.0.0.1: no outside network. Run package.sh first; the tests unpack out/notify-<version>.tar.gz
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


class Ntfy:
    """What an ntfy server was sent: a message as JSON, or a file with the message in its
    address. One without a place for attachments refuses the file."""

    def __init__(self) -> None:
        self.received: list[dict[str, Any]] = []
        self.takes_files = True
        self.port = 0


@pytest.fixture
def ntfy() -> Iterator[Ntfy]:
    kept = Ntfy()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            parts = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(parts.query).items()}
            if "filename" not in query:
                kept.received.append({**json.loads(body), "file": None})
                self._send(200, {"id": "x"})
            elif kept.takes_files:
                kept.received.append({**query, "topic": parts.path.strip("/"), "file": body})
                self._send(200, {"id": "x"})
            else:
                # As ntfy answers without attachment-cache-dir set.
                refused = "invalid request: attachments not allowed"
                self._send(400, {"code": 40014, "http": 400, "error": refused})

        def _send(self, status: int, answer: dict[str, Any]) -> None:
            data = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    kept.port = server.server_port
    yield kept
    server.shutdown()


def settings(port: int, token: str = GOOD, **toggles: bool) -> dict[str, Any]:
    return {
        "urls": f"gotify://127.0.0.1:{port}/{token}",
        "on_check": True,
        "on_match": True,
        "on_apply": False,
        **toggles,
    }


# As a curator from before the picture sends it.
MATCH = {
    "event": "match",
    "title": "Matching finished",
    "body": "Music: 54 ready in the preview, 12 waiting for review.",
    "library": "Music",
}
LYRICS = {
    "event": "apply",
    "title": "Lyrics written · Music",
    "body": "Copper Hills and Rock & Roll <Live>: 21 tracks now have lyrics, all synced.",
    "library": "Music",
}
JPEG = b"\xff\xd8\xff\xe0" + b"made-up covers" * 40 + b"\xff\xd9"


@pytest.fixture
def lyrics(tmp_path: Path) -> dict[str, Any]:
    path = tmp_path / "covers.jpg"
    path.write_bytes(JPEG)
    return {**LYRICS, "picture": str(path)}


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


def test_the_picture_goes_where_it_is_taken_and_the_words_everywhere(
    plugin: Any, gotify: tuple[int, list[dict[str, Any]]], ntfy: Ntfy, lyrics: dict[str, Any]
) -> None:
    port, received = gotify
    both = settings(port, on_apply=True)
    both["urls"] += f" ntfy://127.0.0.1:{ntfy.port}/one ntfy://127.0.0.1:{ntfy.port}/two"
    plugin.AppriseNotifier(both).notify(lyrics)
    # Gotify takes no pictures: Apprise sends it the words, and says nothing of it.
    assert [(m["title"], m["message"]) for m in received] == [(LYRICS["title"], LYRICS["body"])]
    assert [
        (m["topic"], m["title"], m["message"], m["filename"], m["file"]) for m in ntfy.received
    ] == [(topic, LYRICS["title"], LYRICS["body"], "covers.jpg", JPEG) for topic in ("one", "two")]


def test_a_refused_picture_leaves_the_words(
    plugin: Any,
    gotify: tuple[int, list[dict[str, Any]]],
    ntfy: Ntfy,
    lyrics: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    port, received = gotify
    ntfy.takes_files = False
    both = settings(port, on_apply=True)
    both["urls"] = f"ntfy://127.0.0.1:{ntfy.port}/one {both['urls']}"
    plugin.AppriseNotifier(both).notify(lyrics)  # no failure: the words are there
    assert [(m["title"], m["message"], m["file"]) for m in ntfy.received] == [
        (LYRICS["title"], LYRICS["body"], None)
    ]
    assert len(received) == 1  # the other isn't sent it twice
    assert "attachments not allowed" in caplog.text and "went alone" in caplog.text


@pytest.mark.parametrize("path", ["gone.jpg", "empty.jpg", None])
def test_no_picture_to_read(plugin: Any, ntfy: Ntfy, tmp_path: Path, path: str | None) -> None:
    (tmp_path / "empty.jpg").write_bytes(b"")
    one = {"urls": f"ntfy://127.0.0.1:{ntfy.port}/one", "on_apply": True}
    named = {**LYRICS, "picture": str(tmp_path / path) if path else None}
    plugin.AppriseNotifier(one).notify(named)
    assert [(m["message"], m["file"]) for m in ntfy.received] == [(LYRICS["body"], None)]


def test_one_address_failing_doesn_t_keep_the_others_from_it(
    plugin: Any, gotify: tuple[int, list[dict[str, Any]]], ntfy: Ntfy, lyrics: dict[str, Any]
) -> None:
    port, _ = gotify
    both = settings(port, token=BAD, on_apply=True)
    both["urls"] += f" ntfy://127.0.0.1:{ntfy.port}/one"
    with pytest.raises(RuntimeError) as failed:
        plugin.AppriseNotifier(both).notify(lyrics)
    assert "401" in str(failed.value) and BAD not in str(failed.value)
    assert [m["file"] for m in ntfy.received] == [JPEG]


def test_which_services_take_a_picture(plugin: Any) -> None:
    """What the README says of them, as this Apprise has it."""
    known = {
        "NotifyGotify": f"gotify://127.0.0.1/{GOOD}",
        "NotifyHomeAssistant": f"hassio://127.0.0.1/{GOOD}",
        "NotifyNtfy": "ntfy://127.0.0.1/topic",
        "NotifyTelegram": "tgram://123456789:abcdefg_hijklmnop/123456/",
        "NotifyDiscord": "discord://123456789012345678/abcdefghijklmnopqrstuvwxyz",
        "NotifyPushover": f"pover://{'u' * 30}@{'a' * 30}",
        "NotifyEmail": "mailto://user:pass@example.org",
        "NotifyMatrix": "matrix://user:pass@127.0.0.1/#room",
    }
    takes = {}
    for name, address in known.items():
        service = plugin.apprise.Apprise.instantiate(address)
        assert type(service).__name__ == name
        takes[name] = service.attachment_support
    assert {n for n, yes in takes.items() if not yes} == {"NotifyGotify", "NotifyHomeAssistant"}


def test_an_album_s_name_is_never_taken_for_html(
    plugin: Any, monkeypatch: pytest.MonkeyPatch, lyrics: dict[str, Any]
) -> None:
    """Telegram is sent HTML, and refuses a message whose HTML is broken."""
    sent = []

    class Answer:
        status_code, content = 200, b'{"ok": true, "result": {"message_id": 1}}'

    def post(url: str, **kwargs: Any) -> Answer:
        sent.append((url.rsplit("/", 1)[-1], kwargs))
        return Answer()

    monkeypatch.setattr(sys.modules["apprise.plugins.telegram"].requests, "post", post)
    one = {"urls": "tgram://123456789:abcdefg_hijklmnop/123456/", "on_apply": True}
    plugin.AppriseNotifier(one).notify(lyrics)
    said = "".join(str(kwargs.get("data")) for _, kwargs in sent)
    assert "Rock &amp; Roll &lt;Live&gt;" in said and "<Live>" not in said
    assert any("files" in kwargs for _, kwargs in sent)  # and the picture went
