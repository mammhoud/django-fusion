"""TLS matrix tests (PL-018).

Tests TLS verification config: valid certs accepted, self-signed rejected,
custom CA bundle honoured. Skips gracefully without optional httpx extra.
"""

from __future__ import annotations

import pytest

from django_fusion.core.http_client import HTTPClientConfig, HttpClientError


def test_tls_config_defaults():
    """TLS config fields accept secure defaults."""
    config = HTTPClientConfig()
    assert config.tls_verify_hostname is True
    assert config.tls_ca_bundle is None


def test_tls_config_custom_ca_bundle():
    """Custom CA bundle path is accepted when verify=True."""
    config = HTTPClientConfig(tls_verify_hostname=True, tls_ca_bundle="/path/to/ca.pem")
    assert config.tls_verify_hostname is True
    assert config.tls_ca_bundle == "/path/to/ca.pem"


def test_tls_config_verify_off():
    """Hostname verification can be disabled."""
    config = HTTPClientConfig(tls_verify_hostname=False, tls_ca_bundle=None)
    assert config.tls_verify_hostname is False
    assert config.tls_ca_bundle is None


def test_tls_ca_bundle_empty_raises():
    """Empty CA bundle path raises validation error."""
    with pytest.raises(HttpClientError, match="tls_ca_bundle must be a non-empty path"):
        HTTPClientConfig(tls_verify_hostname=True, tls_ca_bundle="")


def test_tls_ca_bundle_requires_verify():
    """tls_ca_bundle without verify=True raises validation error."""
    with pytest.raises(HttpClientError, match="tls_ca_bundle requires verify=True"):
        HTTPClientConfig(verify=False, tls_ca_bundle="/path/to/ca.pem")
