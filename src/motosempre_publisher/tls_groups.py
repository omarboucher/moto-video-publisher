"""Offer only the TLS group X25519MLKEM768 from httplib2 and requests.

Python 3.15 adds ssl.SSLContext.set_groups. On that runtime this module calls
it with the single group X25519MLKEM768. It does not implement a KEM. On
Python 3.13 and 3.14 the method is absent, so the OpenSSL default group list
stays in place, hybrid group first and classical groups still offered.
"""

from __future__ import annotations

import ssl
import sys
from typing import Any

HYBRID_GROUP = "X25519MLKEM768"

_adapter_class: type | None = None


def hybrid_only_supported() -> bool:
    return sys.version_info >= (3, 15) and hasattr(ssl.SSLContext, "set_groups")


def restrict_ssl_context(context: ssl.SSLContext) -> ssl.SSLContext:
    if hybrid_only_supported():
        context.set_groups(HYBRID_GROUP)
    return context


def install_httplib2_hybrid_group() -> None:
    """Make every httplib2 SSLContext offer only X25519MLKEM768.

    httplib2 builds that context in its private ``_build_ssl_context`` and
    does not take one from the caller. google-api-python-client also
    constructs its own ``httplib2.Http``, including when it refreshes a
    token, so the builder itself has to apply ``set_groups``.
    """
    if not hybrid_only_supported():
        return
    import httplib2

    original = httplib2._build_ssl_context
    if getattr(original, "_motosempre_hybrid_wrapped", False):
        return

    def _build_ssl_context(*args: Any, **kwargs: Any) -> ssl.SSLContext:
        return restrict_ssl_context(original(*args, **kwargs))

    _build_ssl_context._motosempre_hybrid_wrapped = True  # type: ignore[attr-defined]
    httplib2._build_ssl_context = _build_ssl_context


def _hybrid_adapter_class() -> type:
    global _adapter_class
    if _adapter_class is not None:
        return _adapter_class
    from requests.adapters import HTTPAdapter
    from urllib3.util.ssl_ import create_urllib3_context

    class HybridGroupAdapter(HTTPAdapter):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._ssl_context = restrict_ssl_context(create_urllib3_context())

        def build_connection_pool_key_attributes(
            self,
            request: Any,
            verify: Any,
            cert: Any = None,
        ) -> tuple[dict[str, Any], dict[str, Any]]:
            host_params, pool_kwargs = super().build_connection_pool_key_attributes(
                request, verify, cert
            )
            url = str(getattr(request, "url", "") or "")
            if verify and url.lower().startswith("https"):
                pool_kwargs["ssl_context"] = self._ssl_context
            return host_params, pool_kwargs

    _adapter_class = HybridGroupAdapter
    return _adapter_class


def prepare_requests_session(session: Any) -> Any:
    """Point a requests session's HTTPS adapter at the hybrid-only context."""
    if hybrid_only_supported():
        session.mount("https://", _hybrid_adapter_class()())
    return session


def hybrid_requests_session() -> Any:
    import requests

    return prepare_requests_session(requests.Session())
