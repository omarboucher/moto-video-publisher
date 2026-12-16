import _bootstrap  # noqa: F401

import ssl
import unittest
from unittest.mock import patch

from motosempre_publisher.cli import main
from motosempre_publisher.errors import PublisherError
from motosempre_publisher.openssl_floor import (
    MINIMUM_OPENSSL,
    ensure_openssl_version,
    openssl_version_ok,
)


class OpenSSLFloorTests(unittest.TestCase):
    def test_ssl_openssl_version_info_is_at_least_3_5(self):
        version_info = ssl.OPENSSL_VERSION_INFO
        supported = tuple(version_info) >= (3, 5)
        self.assertEqual(MINIMUM_OPENSSL, (3, 5))
        self.assertEqual(openssl_version_ok(version_info), supported)
        self.assertEqual(openssl_version_ok(), supported)
        if supported:
            ensure_openssl_version()
            return
        with self.assertRaises(PublisherError) as caught:
            ensure_openssl_version()
        self.assertIn("3.5", str(caught.exception))
        self.assertIn("X25519MLKEM768", str(caught.exception))

    def test_accepts_3_5_and_rejects_older_tuples(self):
        self.assertTrue(openssl_version_ok((3, 5)))
        self.assertTrue(openssl_version_ok((3, 5, 0, 0, 0)))
        self.assertTrue(openssl_version_ok((3, 5, 9, 0, 0)))
        self.assertTrue(openssl_version_ok((4, 0, 0, 0, 0)))
        self.assertFalse(openssl_version_ok((3, 4, 9, 0, 0)))
        self.assertFalse(openssl_version_ok((3, 0, 13, 0, 0)))
        with self.assertRaises(PublisherError):
            ensure_openssl_version((3, 0, 13, 0, 0))

    def test_main_refuses_when_openssl_version_info_is_below_3_5(self):
        with patch(
            "motosempre_publisher.openssl_floor.ssl.OPENSSL_VERSION_INFO",
            (3, 0, 13, 0, 0),
        ):
            code = main(["--help"])
        self.assertEqual(code, 2)

    def test_help_still_runs_when_openssl_version_info_is_3_5(self):
        with patch(
            "motosempre_publisher.openssl_floor.ssl.OPENSSL_VERSION_INFO",
            (3, 5, 0, 0, 0),
        ):
            with self.assertRaises(SystemExit) as caught:
                main(["--help"])
        self.assertEqual(caught.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
