import pytest
from searchtrace.urls import canonicalize_url, domain_matches, domain_of


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("HTTPS://Docs.Example.COM", "https://docs.example.com/"),
        ("https://x.com:443/a#section", "https://x.com/a"),
        ("http://x.com:8080/a", "http://x.com:8080/a"),
        ("https://x.com/a?utm_source=n&id=7&fbclid=1", "https://x.com/a?id=7"),
        # Everything that might select another page is kept, in order and as encoded.
        ("https://x.com/a?b=2&a=1&a=%2F&flag", "https://x.com/a?b=2&a=1&a=%2F&flag"),
        ("https://x.com/a?ref=main&source=s", "https://x.com/a?ref=main&source=s"),
        ("https://x.com/Path/", "https://x.com/Path/"),
        ("https://www.x.com/", "https://www.x.com/"),
        ("https://x.com/#!/route", "https://x.com/#!/route"),
        ("https://[::1]:8443/a", "https://[::1]:8443/a"),
        ("not a url", "not a url"),
        ("https://x.com:bad/", "https://x.com:bad/"),
        ("", ""),
    ],
)
def test_canonicalize(url, expected):
    assert canonicalize_url(url) == expected
    assert canonicalize_url(expected) == expected


def test_domains():
    assert domain_of("https://WWW.Example.com:80/x") == "example.com"
    assert domain_of("nonsense") == ""
    assert domain_matches("docs.example.com", "example.com")
    assert domain_matches("example.com", "www.Example.com")
    assert not domain_matches("badexample.com", "example.com")
    assert not domain_matches("example.com", "docs.example.com")
    assert not domain_matches("example.com", "")
