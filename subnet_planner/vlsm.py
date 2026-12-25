"""Variable Length Subnet Masking (VLSM) allocation.

Requirements are sorted by size (largest first) and each is given the
smallest prefix that fits its hosts plus the network and broadcast
addresses. Allocating largest-first keeps every block aligned on its own
boundary, so no address space is lost to fragmentation.
"""

from __future__ import annotations

import ipaddress
import math
from dataclasses import dataclass


class PlanError(ValueError):
    pass


@dataclass(frozen=True)
class Allocation:
    name: str
    hosts_needed: int
    network: ipaddress.IPv4Network
    vlan: int | None = None

    @property
    def prefix(self) -> int:
        return self.network.prefixlen

    @property
    def mask(self) -> str:
        return str(self.network.netmask)

    @property
    def wildcard(self) -> str:
        return str(self.network.hostmask)

    @property
    def usable(self) -> int:
        n = self.network.num_addresses
        return n if self.prefix == 32 else 2 if self.prefix == 31 else n - 2

    @property
    def first_host(self) -> ipaddress.IPv4Address:
        return self.network.network_address if self.prefix >= 31 else self.network.network_address + 1

    @property
    def last_host(self) -> ipaddress.IPv4Address:
        return self.network.broadcast_address if self.prefix >= 31 else self.network.broadcast_address - 1

    @property
    def gateway(self) -> ipaddress.IPv4Address:
        """Convention used here: the first usable address is the default gateway."""
        return self.first_host

    @property
    def wasted(self) -> int:
        return self.usable - self.hosts_needed

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "vlan": self.vlan,
            "hosts_needed": self.hosts_needed,
            "network": str(self.network.network_address),
            "prefix": self.prefix,
            "mask": self.mask,
            "first_host": str(self.first_host),
            "last_host": str(self.last_host),
            "broadcast": str(self.network.broadcast_address),
            "usable": self.usable,
            "wasted": self.wasted,
        }


def prefix_for_hosts(hosts: int) -> int:
    """Smallest prefix with at least ``hosts`` usable addresses."""
    if hosts < 1:
        raise PlanError("each subnet needs at least one host")
    if hosts == 1:
        return 32
    if hosts == 2:
        return 31  # point-to-point link (RFC 3021)
    bits = math.ceil(math.log2(hosts + 2))
    if bits > 32:
        raise PlanError(f"{hosts} hosts cannot fit in IPv4")
    return 32 - bits


def plan(base: str, requirements: list[dict]) -> list[Allocation]:
    """Allocate subnets for ``requirements`` inside ``base``.

    Each requirement is ``{"name": str, "hosts": int, "vlan": int (optional)}``.
    Raises PlanError if names repeat or the space runs out.
    """
    try:
        space = ipaddress.ip_network(base, strict=True)
    except ValueError as e:
        raise PlanError(f"invalid base network {base!r}: {e}") from None
    if space.version != 4:
        raise PlanError("only IPv4 is supported")
    names = [r["name"] for r in requirements]
    if len(set(names)) != len(names):
        raise PlanError("subnet names must be unique")
    vlans = [r["vlan"] for r in requirements if r.get("vlan") is not None]
    if len(set(vlans)) != len(vlans):
        raise PlanError("VLAN IDs must be unique")
    if any(not 1 <= v <= 4094 for v in vlans):
        raise PlanError("VLAN IDs must be between 1 and 4094")

    ordered = sorted(requirements, key=lambda r: (-int(r["hosts"]), r["name"]))
    cursor = int(space.network_address)
    end = int(space.broadcast_address)
    out = []
    for r in ordered:
        prefix = prefix_for_hosts(int(r["hosts"]))
        if prefix < space.prefixlen:
            raise PlanError(f"{r['name']} needs a /{prefix}, larger than {space}")
        size = 2 ** (32 - prefix)
        cursor = (cursor + size - 1) // size * size  # align to block boundary
        if cursor + size - 1 > end:
            used = cursor - int(space.network_address)
            raise PlanError(f"out of space at {r['name']}: {used} of {space.num_addresses} addresses used")
        net = ipaddress.ip_network((cursor, prefix))
        out.append(Allocation(r["name"], int(r["hosts"]), net, r.get("vlan")))
        cursor += size
    return out


def summarize(allocations: list[Allocation]) -> list[ipaddress.IPv4Network]:
    """Smallest set of routes covering all allocations (route summarisation)."""
    return list(ipaddress.collapse_addresses(a.network for a in allocations))


def utilisation(base: str, allocations: list[Allocation]) -> dict:
    space = ipaddress.ip_network(base)
    allocated = sum(a.network.num_addresses for a in allocations)
    needed = sum(a.hosts_needed for a in allocations)
    return {
        "space": space.num_addresses,
        "allocated": allocated,
        "hosts_needed": needed,
        "allocated_share": allocated / space.num_addresses,
        "host_efficiency": needed / sum(a.usable for a in allocations) if allocations else 0.0,
        "free": space.num_addresses - allocated,
    }
