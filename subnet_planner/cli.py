"""Command-line interface.

    subnet-planner plan 192.168.10.0/24 Sales:50:10 IT:20:20 Guests:100:30 WAN:2
    subnet-planner plan 10.0.0.0/22 --file examples/campus.json --format ios
"""

from __future__ import annotations

import argparse
import csv
import json
import sys

from .ios import full_config
from .vlsm import PlanError, plan, summarize, utilisation

COLUMNS = ["name", "vlan", "hosts_needed", "network", "prefix", "mask", "first_host", "last_host",
           "broadcast", "usable", "wasted"]


def parse_spec(spec: str) -> dict:
    """NAME:HOSTS or NAME:HOSTS:VLAN"""
    parts = spec.split(":")
    if len(parts) not in (2, 3):
        raise PlanError(f"bad requirement {spec!r}; use NAME:HOSTS[:VLAN]")
    try:
        req = {"name": parts[0], "hosts": int(parts[1])}
        if len(parts) == 3:
            req["vlan"] = int(parts[2])
    except ValueError:
        raise PlanError(f"bad number in {spec!r}") from None
    return req


def _cell(v) -> str:
    return "-" if v is None else str(v)


def table(rows: list[dict]) -> str:
    cols = ["name", "vlan", "hosts_needed", "network", "prefix", "mask", "first_host", "last_host", "broadcast", "wasted"]
    widths = {c: max(len(c), *(len(_cell(r[c])) for r in rows)) for c in cols}
    head = "  ".join(c.ljust(widths[c]) for c in cols)
    body = ["  ".join(_cell(r[c]).ljust(widths[c]) for c in cols).rstrip() for r in rows]
    return "\n".join([head, "  ".join("-" * widths[c] for c in cols), *body])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="subnet-planner")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="allocate subnets with VLSM")
    p.add_argument("base", help="address space, e.g. 192.168.0.0/22")
    p.add_argument("specs", nargs="*", help="NAME:HOSTS[:VLAN]")
    p.add_argument("--file", help="JSON list of {name, hosts, vlan}")
    p.add_argument("--format", choices=["table", "csv", "json", "ios"], default="table")
    p.add_argument("--hostname", default="R1")
    args = ap.parse_args(argv)

    try:
        reqs = [parse_spec(s) for s in args.specs]
        if args.file:
            with open(args.file) as f:
                reqs += json.load(f)
        if not reqs:
            raise PlanError("give at least one requirement")
        allocs = plan(args.base, reqs)
    except (PlanError, OSError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    rows = [a.as_dict() for a in allocs]
    if args.format == "json":
        print(json.dumps({"subnets": rows, "summary_routes": [str(n) for n in summarize(allocs)],
                          "utilisation": utilisation(args.base, allocs)}, indent=2))
    elif args.format == "csv":
        w = csv.DictWriter(sys.stdout, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    elif args.format == "ios":
        print(full_config(allocs, hostname=args.hostname), end="")
    else:
        print(table(rows))
        u = utilisation(args.base, allocs)
        print(f"\nallocated {u['allocated']} of {u['space']} addresses ({u['allocated_share']:.0%}), "
              f"{u['free']} free; host efficiency {u['host_efficiency']:.0%}")
        print("summary routes:", ", ".join(str(n) for n in summarize(allocs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
