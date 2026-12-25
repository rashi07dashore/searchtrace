"""URL identity. Cautious by design: only changes that cannot select another page."""

from urllib.parse import unquote_plus, urlsplit, urlunsplit

_TRACKING = frozenset({"gclid", "dclid", "fbclid", "msclkid", "mc_cid", "mc_eid"})
_DEFAULT_PORTS = {"http": 80, "https": 443}


def _is_tracking(parameter: str) -> bool:
    name = unquote_plus(parameter.partition("=")[0]).lower()
    return name.startswith("utm_") or name in _TRACKING


def canonicalize_url(url: str) -> str:
    """Return the form used to match the same page across executions.

    Lowercases the scheme and host, and drops default ports, fragments and known
    tracking parameters. Other parameters keep their order and encoding. Paths,
    ``www.`` and http/https are left alone, since sites can treat them differently.
    """
    url = url.strip()
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return url
    if not parts.scheme or not parts.hostname:
        return url
    host = parts.hostname
    if ":" in host:
        host = f"[{host}]"
    if port is not None and port != _DEFAULT_PORTS.get(parts.scheme):
        host = f"{host}:{port}"
    kept = [item for item in parts.query.split("&") if item and not _is_tracking(item)]
    # "#!" addresses are routes in some older single-page apps, not positions on a page.
    fragment = parts.fragment if parts.fragment.startswith("!") else ""
    return urlunsplit((parts.scheme, host, parts.path or "/", "&".join(kept), fragment))


def domain_of(url: str) -> str:
    """The lowercase host without ``www.``, or an empty string."""
    try:
        host = urlsplit(url.strip()).hostname or ""
    except ValueError:
        return ""
    return host.removeprefix("www.")


def domain_matches(domain: str, expected: str) -> bool:
    """Whether ``domain`` is ``expected`` or one of its subdomains."""
    expected = expected.strip().lower().removeprefix("www.").rstrip(".")
    return bool(expected) and (domain == expected or domain.endswith(f".{expected}"))
