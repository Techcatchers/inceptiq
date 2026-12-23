"""``anaplan_url`` validation (ADR 0003 §1): https, host exactly ``anaplan.com``
or a subdomain of it, no port, no userinfo, no fragment.  Every lookalike must be
refused because the configured URLs receive our client secret.

Checks these patterns:
- ``anaplan.com.evil.io`` (a subdomain of evil.io, not of anaplan.com)
- ``evilanaplan.com`` (doesn't end with .anaplan.com and isn't anaplan.com)
- ``user@anaplan.com@evil`` (userinfo injection)
- http (not https)
- explicit port
- path on a bare-origin field
- empty / blank
"""

import pytest
from iq_anaplan.oauth import anaplan_url

# ---------------------------------------------------------------------------
# Valid origins
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://us1a.app.anaplan.com",
        "https://anaplan.com",
        "https://eu3.app.anaplan.com",
        "https://us1a.app.anaplan.com/",  # trailing slash is stripped
    ],
)
def test_valid_anaplan_origins_are_accepted(url: str) -> None:
    result = anaplan_url(url)
    assert result.startswith("https://")
    assert "anaplan.com" in result


# ---------------------------------------------------------------------------
# Lookalikes: must all be refused
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://anaplan.com.evil.io",  # subdomain of evil.io, not anaplan.com
        "https://evilanaplan.com",  # doesn't end with .anaplan.com
        "https://user@anaplan.com@evil",  # userinfo injection
        "https://user@anaplan.com",  # userinfo in netloc
        "http://us1a.app.anaplan.com",  # http, not https
        "https://us1a.app.anaplan.com:443",  # explicit port
        "https://us1a.app.anaplan.com/oauth",  # path on bare-origin field
        "https://us1a.app.anaplan.com?q=1",  # query on bare-origin field
        "https://us1a.app.anaplan.com#frag",  # fragment not allowed
        "ftp://us1a.app.anaplan.com",  # ftp scheme
        "",  # empty string
        "not-a-url",  # not a URL
    ],
)
def test_lookalikes_and_non_https_urls_are_refused(url: str) -> None:
    with pytest.raises(ValueError, match=r"anaplan\.com"):
        anaplan_url(url)


# ---------------------------------------------------------------------------
# Added in the review round: non-ASCII look-alikes, and how hosts are returned
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://us1a.app.anapl\u0430n.com",  # a Cyrillic a
        "https://app.\uff41naplan.com",  # a fullwidth a
    ],
)
def test_a_non_ascii_look_alike_host_is_refused(url: str) -> None:
    with pytest.raises(ValueError, match=r"anaplan\.com"):
        anaplan_url(url)


def test_hosts_are_lowercased_in_an_origin() -> None:
    assert anaplan_url("https://US1A.App.Anaplan.com") == "https://us1a.app.anaplan.com"
