# Subnet Planner: VLSM and Cisco IOS Generator

[![tests](https://github.com/marwa20001/subnet-planner/actions/workflows/tests.yml/badge.svg)](https://github.com/marwa20001/subnet-planner/actions/workflows/tests.yml)

A command-line tool that turns a list of departments and host counts into a **VLSM addressing plan** and a ready-to-paste **Cisco IOS configuration** (router-on-a-stick sub-interfaces, DHCP pools and OSPF network statements).

Subnetting by hand is error-prone: blocks end up misaligned, overlapping or wasting space. This tool applies the textbook VLSM method (largest requirement first, smallest prefix that fits, aligned to its own block size) and checks the result.

Standard library only (`ipaddress`, `argparse`, `json`, `csv`).

## Install

```bash
pip install -e .        # adds the `subnet-planner` command
```

## Usage

Requirements are `NAME:HOSTS` or `NAME:HOSTS:VLAN`, or a JSON file.

```bash
subnet-planner plan 192.168.10.0/24 Sales:100:10 IT:50:20 Guests:25:30 WAN:2
subnet-planner plan 10.20.0.0/21 --file examples/campus.json
subnet-planner plan 10.20.0.0/21 --file examples/campus.json --format ios --hostname CAMPUS-R1
```

Output formats: `table` (default), `csv`, `json` (with summary routes and utilisation) and `ios`.

### Example: a campus network in 10.20.0.0/21

```
name        vlan  hosts_needed  network      prefix  mask             first_host   last_host    broadcast    wasted
----------  ----  ------------  -----------  ------  ---------------  -----------  -----------  -----------  ------
Students    20    500           10.20.0.0    23      255.255.254.0    10.20.0.1    10.20.1.254  10.20.1.255  10
Staff       10    300           10.20.2.0    23      255.255.254.0    10.20.2.1    10.20.3.254  10.20.3.255  210
Labs        30    120           10.20.4.0    25      255.255.255.128  10.20.4.1    10.20.4.126  10.20.4.127  6
Servers     40    25            10.20.4.128  27      255.255.255.224  10.20.4.129  10.20.4.158  10.20.4.159  5
Printers    50    12            10.20.4.160  28      255.255.255.240  10.20.4.161  10.20.4.174  10.20.4.175  2
Management  99    6             10.20.4.176  29      255.255.255.248  10.20.4.177  10.20.4.182  10.20.4.183  0
WAN-ISP     -     2             10.20.4.184  31      255.255.255.254  10.20.4.184  10.20.4.185  10.20.4.185  0

allocated 1210 of 2048 addresses (59%), 838 free; host efficiency 81%
summary routes: 10.20.0.0/22, 10.20.4.0/25, 10.20.4.128/27, 10.20.4.160/28, 10.20.4.176/29, 10.20.4.184/31
```

Generated IOS (excerpt):

```
interface GigabitEthernet0/0.20
 description Students
 encapsulation dot1Q 20
 ip address 10.20.0.1 255.255.254.0
!
ip dhcp excluded-address 10.20.0.1 10.20.0.1
ip dhcp pool STUDENTS
 network 10.20.0.0 255.255.254.0
 default-router 10.20.0.1
 dns-server 8.8.8.8
!
router ospf 1
 network 10.20.0.0 0.0.1.255 area 0
```

## Design decisions

* **Point-to-point links** asking for 2 hosts get a `/31` (RFC 3021) instead of wasting a `/30`; single hosts get a `/32`.
* **Gateway convention**: the first usable address of each subnet is the default gateway and is excluded from DHCP.
* **Validation**: rejects host bits in the base network, duplicate names or VLAN IDs, VLANs outside 1 to 4094, IPv6, and plans that do not fit, with a message saying how much space was used.
* **Summary routes** are computed with `ipaddress.collapse_addresses`, useful for advertising one route upstream.

## Tests

```bash
pip install pytest && pytest -q     # 19 tests
```

Tests cover prefix sizing, a textbook allocation, a randomised no-overlap and alignment check, every validation error, IOS output and all CLI formats.

## Limitations

* IPv4 only.
* Generated configuration is a starting point for a lab or a design document; review it before applying to production equipment.

## License

MIT
