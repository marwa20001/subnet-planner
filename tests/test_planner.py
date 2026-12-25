import ipaddress
import json

import pytest

from subnet_planner import PlanError, plan, summarize
from subnet_planner.cli import main, parse_spec
from subnet_planner.ios import dhcp_pools, full_config, ospf, router_on_a_stick
from subnet_planner.vlsm import prefix_for_hosts, utilisation


@pytest.mark.parametrize("hosts,prefix", [(1, 32), (2, 31), (3, 29), (6, 29), (7, 28), (14, 28),
                                          (30, 27), (62, 26), (126, 25), (254, 24), (255, 23)])
def test_prefix_for_hosts(hosts, prefix):
    assert prefix_for_hosts(hosts) == prefix


def test_classic_textbook_example():
    allocs = plan("192.168.10.0/24", [
        {"name": "A", "hosts": 100}, {"name": "B", "hosts": 50},
        {"name": "C", "hosts": 25}, {"name": "D", "hosts": 2},
    ])
    got = {a.name: str(a.network) for a in allocs}
    assert got == {"A": "192.168.10.0/25", "B": "192.168.10.128/26",
                   "C": "192.168.10.192/27", "D": "192.168.10.224/31"}


def test_no_overlap_and_alignment_with_random_sizes():
    import random
    rng = random.Random(3)
    reqs = [{"name": f"n{i}", "hosts": rng.randint(1, 200)} for i in range(12)]
    allocs = plan("10.0.0.0/20", reqs)
    nets = [a.network for a in allocs]
    for i, a in enumerate(nets):
        assert a.subnet_of(ipaddress.ip_network("10.0.0.0/20"))
        for b in nets[i + 1:]:
            assert not a.overlaps(b)
    for a in allocs:
        assert a.usable >= a.hosts_needed


def test_errors():
    with pytest.raises(PlanError):
        plan("192.168.1.0/24", [{"name": "big", "hosts": 300}])
    with pytest.raises(PlanError):
        plan("192.168.1.0/24", [{"name": "x", "hosts": 100}, {"name": "y", "hosts": 100}, {"name": "z", "hosts": 100}])
    with pytest.raises(PlanError):
        plan("192.168.1.5/24", [{"name": "x", "hosts": 10}])  # host bits set
    with pytest.raises(PlanError):
        plan("192.168.1.0/24", [{"name": "x", "hosts": 10}, {"name": "x", "hosts": 5}])
    with pytest.raises(PlanError):
        plan("192.168.1.0/24", [{"name": "x", "hosts": 10, "vlan": 5000}])
    with pytest.raises(PlanError):
        plan("2001:db8::/48", [{"name": "x", "hosts": 10}])


def test_allocation_fields():
    a = plan("172.16.0.0/24", [{"name": "LAN", "hosts": 50, "vlan": 10}])[0]
    d = a.as_dict()
    assert d["mask"] == "255.255.255.192" and d["first_host"] == "172.16.0.1"
    assert d["last_host"] == "172.16.0.62" and d["broadcast"] == "172.16.0.63"
    assert d["wasted"] == 12 and a.wildcard == "0.0.0.63"


def test_summarize_and_utilisation():
    allocs = plan("10.1.0.0/23", [{"name": "a", "hosts": 200}, {"name": "b", "hosts": 200}])
    assert [str(n) for n in summarize(allocs)] == ["10.1.0.0/23"]
    u = utilisation("10.1.0.0/23", allocs)
    assert u["allocated"] == 512 and u["free"] == 0


def test_ios_generation():
    allocs = plan("192.168.0.0/23", [{"name": "Sales", "hosts": 100, "vlan": 10},
                                     {"name": "IT", "hosts": 20, "vlan": 20}, {"name": "WAN", "hosts": 2}])
    roas = router_on_a_stick(allocs)
    assert "interface GigabitEthernet0/0.10" in roas and "encapsulation dot1Q 20" in roas
    assert "WAN" not in roas  # no VLAN and /31
    assert "ip dhcp pool SALES" in dhcp_pools(allocs) and "WAN" not in dhcp_pools(allocs)
    assert " network 192.168.0.0 0.0.0.127 area 0" in ospf(allocs)
    assert full_config(allocs, hostname="EDGE").startswith("hostname EDGE")


def test_parse_spec():
    assert parse_spec("Sales:50:10") == {"name": "Sales", "hosts": 50, "vlan": 10}
    with pytest.raises(PlanError):
        parse_spec("Sales")
    with pytest.raises(PlanError):
        parse_spec("Sales:many")


def test_cli_formats(capsys, tmp_path):
    assert main(["plan", "192.168.10.0/24", "A:100:10", "B:50:20"]) == 0
    out = capsys.readouterr().out
    assert "192.168.10.0" in out and "summary routes" in out
    assert main(["plan", "192.168.10.0/24", "A:100", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["subnets"][0]["prefix"] == 25
    f = tmp_path / "r.json"
    f.write_text(json.dumps([{"name": "X", "hosts": 10, "vlan": 5}]))
    assert main(["plan", "10.0.0.0/24", "--file", str(f), "--format", "ios"]) == 0
    assert "dot1Q 5" in capsys.readouterr().out
    assert main(["plan", "10.0.0.0/30", "A:100"]) == 2
