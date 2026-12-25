"""Generate Cisco IOS configuration snippets from an allocation plan."""

from __future__ import annotations

from .vlsm import Allocation


def router_on_a_stick(allocs: list[Allocation], trunk: str = "GigabitEthernet0/0") -> str:
    lines = [f"interface {trunk}", " no shutdown", "!"]
    for a in allocs:
        if a.vlan is None or a.prefix >= 31:
            continue
        lines += [
            f"interface {trunk}.{a.vlan}",
            f" description {a.name}",
            f" encapsulation dot1Q {a.vlan}",
            f" ip address {a.gateway} {a.mask}",
            "!",
        ]
    return "\n".join(lines)


def dhcp_pools(allocs: list[Allocation], dns: str = "8.8.8.8", reserve: int = 0) -> str:
    """DHCP pools; the gateway and ``reserve`` addresses after it are excluded."""
    lines = []
    for a in allocs:
        if a.prefix >= 30:
            continue
        last_excluded = a.gateway + reserve
        lines.append(f"ip dhcp excluded-address {a.gateway} {last_excluded}")
    lines.append("!")
    for a in allocs:
        if a.prefix >= 30:
            continue
        pool = a.name.upper().replace(" ", "_")
        lines += [
            f"ip dhcp pool {pool}",
            f" network {a.network.network_address} {a.mask}",
            f" default-router {a.gateway}",
            f" dns-server {dns}",
            "!",
        ]
    return "\n".join(lines)


def ospf(allocs: list[Allocation], process: int = 1, area: int = 0) -> str:
    lines = [f"router ospf {process}"]
    for a in allocs:
        lines.append(f" network {a.network.network_address} {a.wildcard} area {area}")
    return "\n".join(lines + ["!"])


def full_config(allocs: list[Allocation], hostname: str = "R1", trunk: str = "GigabitEthernet0/0",
                dns: str = "8.8.8.8") -> str:
    parts = [
        f"hostname {hostname}",
        "!",
        router_on_a_stick(allocs, trunk),
        dhcp_pools(allocs, dns),
        ospf(allocs),
        "end",
    ]
    return "\n".join(parts) + "\n"
