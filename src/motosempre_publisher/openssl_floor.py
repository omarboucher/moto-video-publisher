"""Require the interpreter's OpenSSL to be 3.5 or newer.

OpenSSL 3.5 puts the hybrid group X25519MLKEM768 first in the default TLS 1.3
group list. On Python 3.13 and 3.14, httplib2 and requests inherit that list.
On Python 3.15 or newer, tls_groups.py calls SSLContext.set_groups so those
clients offer only X25519MLKEM768. This module only reads ssl.OPENSSL_VERSION_INFO.
"""

from __future__ import annotations

import ssl

from motosempre_publisher.errors import PublisherError

# Compared with tuple ordering against ssl.OPENSSL_VERSION_INFO, which is
# (major, minor, fix, patch, status). (3, 5) matches 3.5.0 and anything newer.
MINIMUM_OPENSSL = (3, 5)


def openssl_version_ok(version_info: tuple[int, ...] | None = None) -> bool:
    info = ssl.OPENSSL_VERSION_INFO if version_info is None else version_info
    return tuple(info) >= MINIMUM_OPENSSL


def ensure_openssl_version(version_info: tuple[int, ...] | None = None) -> None:
    info = tuple(ssl.OPENSSL_VERSION_INFO if version_info is None else version_info)
    if info >= MINIMUM_OPENSSL:
        return
    found = ".".join(str(part) for part in info[:3])
    raise PublisherError(
        "Este Python está ligado a um OpenSSL anterior ao 3.5 "
        f"({found}). "
        "Instale um Python ligado ao OpenSSL 3.5 ou mais novo "
        "(no Windows, o instalador do python.org 3.13.16 ou mais novo, ou 3.14.8 ou mais novo). "
        "O httplib2 e o urllib3 herdam desse OpenSSL o grupo híbrido X25519MLKEM768 no TLS 1.3. "
        'Confira com: python -c "import ssl; print(ssl.OPENSSL_VERSION)"'
    )
