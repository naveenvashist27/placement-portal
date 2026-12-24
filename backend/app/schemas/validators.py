"""Shared field validators."""

from urllib.parse import urlparse


def http_url_or_none(value: str | None) -> str | None:
    """Allow only http(s) links, so a stored link can never run script (javascript:, data:) when clicked."""
    if value is None or not value.strip():
        return None
    value = value.strip()
    parsed = urlparse(value)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError("must be an http:// or https:// link")
    return value[:512]
