"""The network guard (ADR 0013 §4), with a fake resolver: no lookup leaves the test."""

import asyncio
import ipaddress
import socket

import pytest

from core.integrations import netguard
from core.integrations.netguard import AddressRefused, Guard, Refusal

pytestmark = pytest.mark.anyio
OWN = (
    "postgresql+psycopg://iq:pw@postgres:5432/inceptiq",
    "redis://redis:6379/0",
    "http://sandbox:8080",
)
HOSTS: dict[str, list[str]] = {
    "postgres": ["172.30.0.2"],
    "redis": ["172.30.0.3"],
    "db.example": ["93.184.215.14"],
    "two.example": ["93.184.215.14", "10.0.0.5"],
    "metadata.google.internal": ["169.254.169.254"],
    "zoned.example": ["fe80::1%eth0"],
    "lan.example": ["10.0.0.5"],
}

type Answers = dict[str, list[str]]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def answers(monkeypatch: pytest.MonkeyPatch) -> Answers:
    """The resolver's answers by host; an IP literal answers itself, and any other
    host fails as a real lookup would."""
    table = dict(HOSTS)

    async def getaddrinfo(
        self: asyncio.AbstractEventLoop, host: str, port: int, **_: object
    ) -> list[tuple[object, ...]]:
        try:
            found = [str(ipaddress.ip_address(host))]
        except ValueError:
            if host not in table:
                raise socket.gaierror(socket.EAI_NONAME, "unknown") from None
            found = table[host]
        family = socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in found]

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", getaddrinfo)
    return table


def guard(*allowed: str) -> Guard:
    return Guard(tuple(ipaddress.ip_network(net) for net in allowed), OWN)


@pytest.mark.parametrize(
    ("host", "code"),
    [
        ("127.0.0.1", Refusal.LOOPBACK),
        ("::1", Refusal.LOOPBACK),
        ("::ffff:127.0.0.1", Refusal.LOOPBACK),
        ("169.254.169.254", Refusal.METADATA),
        ("metadata.google.internal", Refusal.METADATA),
        ("::ffff:169.254.169.254", Refusal.METADATA),
        ("2002:a9fe:a9fe::", Refusal.METADATA),  # 6to4
        ("64:ff9b::a9fe:a9fe", Refusal.METADATA),  # NAT64
        ("fd00:ec2::254", Refusal.METADATA),
        ("169.254.10.1", Refusal.LINK_LOCAL),
        ("zoned.example", Refusal.LINK_LOCAL),
        ("0.0.0.0", Refusal.UNSPECIFIED),  # noqa: S104 - an address refused, not bound
        ("224.0.0.1", Refusal.MULTICAST),
        ("240.0.0.1", Refusal.RESERVED),
        ("10.0.0.5", Refusal.PRIVATE),
        ("100.64.0.1", Refusal.PRIVATE),  # CGNAT
        ("fc00::1", Refusal.PRIVATE),
        ("lan.example", Refusal.PRIVATE),
        ("two.example", Refusal.PRIVATE),  # every address must pass
        ("nowhere.example", Refusal.UNRESOLVED),
    ],
)
async def test_refused_hosts_say_why_and_never_name_the_host(
    answers: Answers, host: str, code: Refusal
) -> None:
    with pytest.raises(AddressRefused) as caught:
        await guard().pin(host, 5432)
    assert caught.value.code is code
    assert host not in str(caught.value)


async def test_a_public_host_is_pinned_to_its_first_address(answers: Answers) -> None:
    answers["db.example"] = ["93.184.215.14", "93.184.215.15"]
    assert await guard().pin("db.example", 5432) == "93.184.215.14"


async def test_the_allow_list_opens_private_ranges_and_loopback(
    answers: Answers,
) -> None:
    allowed = guard("10.0.0.0/8", "127.0.0.1/32", "172.30.0.0/24")
    assert await allowed.pin("lan.example", 5432) == "10.0.0.5"
    assert await allowed.pin("127.0.0.1", 3306) == "127.0.0.1"
    assert await allowed.pin("172.30.0.9", 3306) == "172.30.0.9"
    assert allowed.allow_listed("::ffff:10.1.2.3")
    assert not allowed.allow_listed("93.184.215.14")
    with pytest.raises(AddressRefused) as caught:
        await allowed.pin("169.254.169.254", 80)
    assert caught.value.code is Refusal.METADATA


@pytest.mark.parametrize(
    ("host", "port"),
    [("postgres", 5432), ("172.30.0.3", 6379), ("::ffff:172.30.0.2", 5432)],
)
async def test_our_own_services_stay_refused_inside_the_allow_list(
    answers: Answers, host: str, port: int
) -> None:
    with pytest.raises(AddressRefused) as caught:
        await guard("172.30.0.0/24").pin(host, port)
    assert caught.value.code is Refusal.OWN_SERVICE


async def test_another_port_on_our_own_host_is_not_ours(answers: Answers) -> None:
    assert await guard("172.30.0.0/24").pin("postgres", 3306) == "172.30.0.2"


async def test_our_services_are_re_resolved_at_each_check(answers: Answers) -> None:
    allowed = guard("172.30.0.0/24")
    assert await allowed.pin("172.30.0.7", 5432) == "172.30.0.7"
    answers["postgres"] = ["172.30.0.7"]  # our database moved there
    with pytest.raises(AddressRefused):
        await allowed.pin("172.30.0.7", 5432)


async def test_a_rebinding_host_is_judged_on_the_answer_it_pins(
    answers: Answers,
) -> None:
    allowed = guard()
    assert await allowed.pin("db.example", 5432) == "93.184.215.14"
    answers["db.example"] = ["127.0.0.1"]  # the next lookup rebinds
    with pytest.raises(AddressRefused):
        await allowed.pin("db.example", 5432)


async def test_a_slow_resolver_is_unresolved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def hang(*_: object, **__: object) -> list[object]:
        await asyncio.Event().wait()
        return []

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", hang)
    monkeypatch.setattr(netguard, "RESOLVE_TIMEOUT_S", 0.01)
    with pytest.raises(AddressRefused) as caught:
        await guard().pin("db.example", 5432)
    assert caught.value.code is Refusal.UNRESOLVED


def nets(*items: str) -> tuple[netguard.Network, ...]:
    return tuple(ipaddress.ip_network(item) for item in items)


@pytest.mark.parametrize(
    ("value", "parsed"),
    [
        ("", ()),
        ((), ()),
        ("172.30.0.0/24, 192.168.65.0/24", nets("172.30.0.0/24", "192.168.65.0/24")),
        ("fd12::/16", nets("fd12::/16")),
    ],
)
def test_networks_parse(value: object, parsed: tuple[netguard.Network, ...]) -> None:
    assert netguard.parse_networks(value) == parsed


@pytest.mark.parametrize("value", ["nope", "10.0.0.5/8", "10.0.0.0/33", 5])
def test_a_malformed_network_is_refused(value: object) -> None:
    with pytest.raises(ValueError, match="IQ_DB_ALLOWED_NETWORKS"):
        netguard.parse_networks(value)


@pytest.mark.parametrize(
    ("networks", "development", "error"),
    [
        (("10.0.0.0/8", "172.30.0.0/24"), False, None),
        (("127.0.0.1/32",), True, None),
        (("127.0.0.1/32",), False, "loopback"),
        (("::1/128",), False, "loopback"),
        (("0.0.0.0/0",), True, "link-local"),
        (("169.254.169.254/32",), True, "link-local"),
        (("fd00:ec2::/32",), True, "metadata"),
    ],
)
def test_boot_refuses_a_dangerous_allow_list(
    networks: tuple[str, ...], development: bool, error: str | None
) -> None:
    def check() -> None:
        netguard.check_allowed(nets(*networks), development=development)

    if error is None:
        check()
    else:
        with pytest.raises(ValueError, match=error):
            check()


async def test_an_address_is_judged_normalised_but_pinned_as_resolved(
    answers: Answers,
) -> None:
    mapped = "::ffff:10.0.0.5"
    pinned = await guard("10.0.0.0/8").pin(mapped, 5432)
    assert pinned == str(ipaddress.ip_address(mapped))
    assert ":" in pinned  # the IPv6 form the resolver gave, not 10.0.0.5
