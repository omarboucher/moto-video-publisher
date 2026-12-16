import _bootstrap  # noqa: F401

import socket
import ssl
import threading
import unittest
from unittest.mock import patch

from motosempre_publisher.tls_groups import (
    HYBRID_GROUP,
    hybrid_only_supported,
    hybrid_requests_session,
    install_httplib2_hybrid_group,
    prepare_requests_session,
    restrict_ssl_context,
)

# IANA TLS Supported Groups: X25519MLKEM768 is 4588 (0x11EC).
X25519MLKEM768_ID = 0x11EC


def _client_hello_groups(context: ssl.SSLContext) -> tuple[list[int], list[int]]:
    """Return (supported group ids, key-share group ids) from one ClientHello."""
    captured: dict[str, bytes] = {}

    def serve(listener: socket.socket) -> None:
        conn, _ = listener.accept()
        conn.settimeout(5)
        data = b""
        try:
            while len(data) < 5:
                chunk = conn.recv(8192)
                if not chunk:
                    break
                data += chunk
            if len(data) >= 5:
                need = 5 + int.from_bytes(data[3:5], "big")
                while len(data) < need:
                    chunk = conn.recv(8192)
                    if not chunk:
                        break
                    data += chunk
        finally:
            captured["data"] = data
            conn.close()

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(5)
    port = listener.getsockname()[1]
    thread = threading.Thread(target=serve, args=(listener,), daemon=True)
    thread.start()
    try:
        raw = socket.create_connection(("127.0.0.1", port), timeout=5)
        try:
            context.wrap_socket(raw, server_hostname="localhost")
        except Exception:
            pass
        raw.close()
    finally:
        thread.join(timeout=5)
        listener.close()

    data = captured["data"]
    if len(data) < 5 or data[0] != 0x16:
        raise AssertionError("client did not send a TLS handshake record")
    record_len = int.from_bytes(data[3:5], "big")
    body = data[5 : 5 + record_len]
    if body[0] != 0x01:
        raise AssertionError("handshake was not a ClientHello")
    hello_len = int.from_bytes(body[1:4], "big")
    hello = body[4 : 4 + hello_len]
    index = 2 + 32
    index += 1 + hello[index]
    cipher_len = int.from_bytes(hello[index : index + 2], "big")
    index += 2 + cipher_len
    index += 1 + hello[index]
    ext_total = int.from_bytes(hello[index : index + 2], "big")
    index += 2
    end = index + ext_total
    groups: list[int] = []
    shares: list[int] = []
    while index + 4 <= end:
        ext_type = int.from_bytes(hello[index : index + 2], "big")
        ext_len = int.from_bytes(hello[index + 2 : index + 4], "big")
        ext = hello[index + 4 : index + 4 + ext_len]
        if ext_type == 10:
            list_len = int.from_bytes(ext[0:2], "big")
            raw_groups = ext[2 : 2 + list_len]
            groups = [
                int.from_bytes(raw_groups[i : i + 2], "big")
                for i in range(0, len(raw_groups), 2)
            ]
        elif ext_type == 51:
            list_len = int.from_bytes(ext[0:2], "big")
            raw_shares = ext[2 : 2 + list_len]
            cursor = 0
            while cursor + 4 <= len(raw_shares):
                group_id = int.from_bytes(raw_shares[cursor : cursor + 2], "big")
                share_len = int.from_bytes(raw_shares[cursor + 2 : cursor + 4], "big")
                shares.append(group_id)
                cursor += 4 + share_len
        index += 4 + ext_len
    return groups, shares


class TlsGroupTests(unittest.TestCase):
    def test_python_before_3_15_keeps_the_default_group_list(self):
        class Context:
            def __init__(self) -> None:
                self.called = False

            def set_groups(self, groups: str) -> None:
                self.called = True

        context = Context()
        with patch("motosempre_publisher.tls_groups.sys.version_info", (3, 14, 0)):
            self.assertFalse(hybrid_only_supported())
            restrict_ssl_context(context)  # type: ignore[arg-type]
            install_httplib2_hybrid_group()
        self.assertFalse(context.called)

    def test_restrict_sets_only_the_hybrid_group_name(self):
        if not hybrid_only_supported():
            self.skipTest("SSLContext.set_groups requires Python 3.15 or newer")

        class Context:
            def __init__(self) -> None:
                self.groups: str | None = None

            def set_groups(self, groups: str) -> None:
                self.groups = groups

        context = Context()
        restrict_ssl_context(context)  # type: ignore[arg-type]
        self.assertEqual(context.groups, HYBRID_GROUP)
        self.assertNotIn(":", context.groups)

    def test_client_hello_offers_only_x25519mlkem768(self):
        if not hybrid_only_supported():
            self.skipTest("SSLContext.set_groups requires Python 3.15 or newer")
        plain = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        plain.check_hostname = False
        plain.verify_mode = ssl.CERT_NONE
        default_groups, _ = _client_hello_groups(plain)
        self.assertGreater(len(default_groups), 1)
        self.assertIn(X25519MLKEM768_ID, default_groups)

        only = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        only.check_hostname = False
        only.verify_mode = ssl.CERT_NONE
        restrict_ssl_context(only)
        groups, shares = _client_hello_groups(only)
        self.assertEqual(groups, [X25519MLKEM768_ID])
        self.assertEqual(shares, [X25519MLKEM768_ID])

    def test_httplib2_context_offers_only_x25519mlkem768(self):
        if not hybrid_only_supported():
            self.skipTest("SSLContext.set_groups requires Python 3.15 or newer")
        try:
            import httplib2
        except ImportError:
            self.skipTest("httplib2 is not installed")
        install_httplib2_hybrid_group()
        wrapped = httplib2._build_ssl_context
        install_httplib2_hybrid_group()
        self.assertIs(httplib2._build_ssl_context, wrapped)
        context = httplib2._build_ssl_context(True, None)
        groups, shares = _client_hello_groups(context)
        self.assertEqual(groups, [X25519MLKEM768_ID])
        self.assertEqual(shares, [X25519MLKEM768_ID])

    def test_requests_context_offers_only_x25519mlkem768(self):
        if not hybrid_only_supported():
            self.skipTest("SSLContext.set_groups requires Python 3.15 or newer")
        try:
            import requests
        except ImportError:
            self.skipTest("requests is not installed")
        session = hybrid_requests_session()
        adapter = session.get_adapter("https://www.googleapis.com/")
        self.assertEqual(adapter.__class__.__name__, "HybridGroupAdapter")
        first = requests.Request("GET", "https://www.googleapis.com/").prepare()
        second = requests.Request("GET", "https://oauth2.googleapis.com/token").prepare()
        _, first_kwargs = adapter.build_connection_pool_key_attributes(first, True)
        _, second_kwargs = adapter.build_connection_pool_key_attributes(second, True)
        self.assertIs(first_kwargs["ssl_context"], second_kwargs["ssl_context"])
        groups, shares = _client_hello_groups(first_kwargs["ssl_context"])
        self.assertEqual(groups, [X25519MLKEM768_ID])
        self.assertEqual(shares, [X25519MLKEM768_ID])

        existing = requests.Session()
        prepare_requests_session(existing)
        self.assertEqual(
            existing.get_adapter("https://accounts.google.com/").__class__.__name__,
            "HybridGroupAdapter",
        )

    def test_build_youtube_installs_httplib2_groups_before_build(self):
        try:
            import googleapiclient.discovery
        except ImportError:
            self.skipTest("google-api-python-client is not installed")
        order: list[str] = []
        with patch(
            "motosempre_publisher.tls_groups.install_httplib2_hybrid_group",
            side_effect=lambda: order.append("install"),
        ):
            with patch.object(
                googleapiclient.discovery,
                "build",
                side_effect=lambda *args, **kwargs: order.append("build"),
            ):
                from motosempre_publisher.auth import build_youtube

                build_youtube(object())
        self.assertEqual(order, ["install", "build"])


if __name__ == "__main__":
    unittest.main()
