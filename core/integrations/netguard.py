"""Core's network guard for a host an admin types (ADR 0013 §4). Standard library only.

A credentials connection with a host is checked on every open: the host is resolved
once (5 s at most), **every** address must pass, and the first is pinned as
``address``, the one the plugin connects to, so a second lookup can't rebind it. TLS
still verifies the name the admin typed.

- **Always refused:** unspecified, multicast, reserved and link-local addresses (the
  metadata server included) and ``fd00:ec2::254``, in any IPv4-mapped, 6to4 or NAT64
  form; and **INCEPTIQ's own services** by address and port (``DATABASE_URL``,
  ``REDIS_URL``, the sandbox's URL), re-resolved at each check, even inside an
  allow-listed network.
- **Refused unless allow-listed:** loopback and any other address that isn't globally
  routable (private ranges, ``fc00::/7``, CGNAT).

A refusal carries a reason code, never the host or the address: it is logged as
``plugin.address_refused`` and sent as the 422's code.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit

from inceptiq_sdk import PluginError

type IP = ipaddress.IPv4Address | ipaddress.IPv6Address
type Network = ipaddress.IPv4Network | ipaddress.IPv6Network

RESOLVE_TIMEOUT_S = 5.0
METADATA: tuple[IP, ...] = (
    ipaddress.ip_address("169.254.169.254"),
    ipaddress.ip_address("fd00:ec2::254"),
)
LINK_LOCAL: tuple[Network, ...] = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("fe80::/10"),
)
LOOPBACK: tuple[Network, ...] = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
)
NAT64 = ipaddress.ip_network("64:ff9b::/96")
DEFAULT_PORTS = {"postgresql": 5432, "redis": 6379, "rediss": 6379, "http": 80}


class Refusal(StrEnum):
    UNRESOLVED = "unresolved"
    METADATA = "metadata"
    LINK_LOCAL = "link_local"
    UNSPECIFIED = "unspecified"
    MULTICAST = "multicast"
    RESERVED = "reserved"
    OWN_SERVICE = "own_service"
    LOOPBACK = "loopback"
    PRIVATE = "private"
    TLS_OFF = "tls_off"
    """TLS ``off`` outside an allow-listed network."""


class AddressRefused(PluginError):  # noqa: N818 - ADR 0013 §4 names the refusal
    """The host is refused: ``code`` says why. Never names the host or the address.
    A ``PluginError``, so a sync or a health check stores it as a failure."""

    def __init__(self, code: Refusal) -> None:
        super().__init__(f"the address is refused ({code})")
        self.code = code


def normalise(ip: IP) -> IP:
    """The IPv4 address an IPv4-mapped, 6to4 or NAT64 address stands for, so a
    refused address can't be reached in another form."""
    if isinstance(ip, ipaddress.IPv4Address):
        return ip
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip.sixtofour is not None:
        return ip.sixtofour
    if ip in NAT64:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip


def _always(ip: IP) -> Refusal | None:
    """Refused whatever the allow-list says."""
    checks = (
        (ip in METADATA, Refusal.METADATA),
        (any(ip in net for net in LINK_LOCAL) or ip.is_link_local, Refusal.LINK_LOCAL),
        (ip.is_unspecified, Refusal.UNSPECIFIED),
        (ip.is_multicast, Refusal.MULTICAST),
        (ip.is_reserved and not ip.is_loopback, Refusal.RESERVED),  # ::1 is in ::/8
    )
    return next((code for hit, code in checks if hit), None)


def check_allowed(networks: Sequence[Network], *, development: bool) -> None:
    """Boot's check of ``IQ_DB_ALLOWED_NETWORKS`` (rule 7).

    Raises:
        ValueError: A network overlaps link-local or a metadata address, or lists
            loopback outside ``ENVIRONMENT=development``.
    """
    for net in networks:
        if any(net.overlaps(bad) for bad in LINK_LOCAL if bad.version == net.version):
            msg = "IQ_DB_ALLOWED_NETWORKS may not overlap link-local addresses"
            raise ValueError(msg)
        if any(ip in net for ip in METADATA if ip.version == net.version):
            msg = "IQ_DB_ALLOWED_NETWORKS may not hold a metadata address"
            raise ValueError(msg)
        loops = any(net.overlaps(lo) for lo in LOOPBACK if lo.version == net.version)
        if loops and not development:
            msg = (
                "IQ_DB_ALLOWED_NETWORKS lists loopback outside ENVIRONMENT=development"
            )
            raise ValueError(msg)


def parse_networks(value: object) -> tuple[Network, ...]:
    """``10.1.0.0/16,192.168.65.0/24``: CIDRs, comma-separated; empty is none.

    Raises:
        ValueError: An item isn't a network (a host part set counts).
    """
    if value == ():  # the default
        return ()
    if not isinstance(value, str):
        msg = "IQ_DB_ALLOWED_NETWORKS must be CIDRs, comma-separated"
        raise ValueError(msg)
    items = [item.strip() for item in value.split(",") if item.strip()]
    try:
        return tuple(ipaddress.ip_network(item) for item in items)
    except ValueError:
        msg = "IQ_DB_ALLOWED_NETWORKS must be CIDRs such as 10.1.0.0/16"
        raise ValueError(msg) from None


async def resolve(host: str, port: int) -> list[IP]:
    """Every address ``host`` resolves to, in the resolver's order.

    Raises:
        AddressRefused: ``unresolved``: no answer, or none in 5 s.
    """
    loop = asyncio.get_running_loop()
    try:
        async with asyncio.timeout(RESOLVE_TIMEOUT_S):
            found = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError, TimeoutError, UnicodeError:
        raise AddressRefused(Refusal.UNRESOLVED) from None
    addresses: list[IP] = []
    for *_, sockaddr in found:
        ip = ipaddress.ip_address(str(sockaddr[0]).partition("%")[0])
        if ip not in addresses:
            addresses.append(ip)
    if not addresses:
        raise AddressRefused(Refusal.UNRESOLVED)
    return addresses


async def _own(url: str) -> set[tuple[IP, int]]:
    """A service of ours, as ``(address, port)`` pairs. A host that doesn't resolve
    here can't be reached from here either, so it adds none."""
    parts = urlsplit(url)
    scheme = parts.scheme.partition("+")[0]
    try:
        port = parts.port or DEFAULT_PORTS.get(scheme)
    except ValueError:
        return set()
    if not parts.hostname or port is None:
        return set()
    try:
        found = await resolve(parts.hostname, port)
    except AddressRefused:
        return set()
    return {(normalise(ip), port) for ip in found}


@dataclass(frozen=True)
class Guard:
    """The deployment's guard: its allow-list and its own services' URLs."""

    allowed: tuple[Network, ...]
    own: tuple[str, ...]
    """URLs of INCEPTIQ's own services, re-resolved at each check."""

    def allow_listed(self, address: str) -> bool:
        ip = normalise(ipaddress.ip_address(address))
        return any(ip in net for net in self.allowed)

    async def _own_services(self) -> set[tuple[IP, int]]:
        found: set[tuple[IP, int]] = set()
        for url in self.own:
            found |= await _own(url)
        return found

    def _verdict(self, ip: IP, port: int, own: set[tuple[IP, int]]) -> Refusal | None:
        if refused := _always(ip):
            return refused
        if (ip, port) in own:
            return Refusal.OWN_SERVICE
        if any(ip in net for net in self.allowed):
            return None
        if ip.is_loopback:
            return Refusal.LOOPBACK
        return None if ip.is_global else Refusal.PRIVATE

    async def pin(self, host: str, port: int) -> str:
        """The address to connect to: the first ``host`` resolves to, once every one
        of them passes.

        Raises:
            AddressRefused: Any address is refused, or the host doesn't resolve.
        """
        found = await resolve(host, port)
        own = await self._own_services()
        for ip in found:
            if refused := self._verdict(normalise(ip), port, own):
                raise AddressRefused(refused)
        return str(found[0])  # judged in its IPv4 form, connected to as resolved
