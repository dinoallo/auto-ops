#!/usr/bin/env python3
"""Resolve hostnames on the Ansible control node and print a JSON mapping.

Usage: resolve_hostnames.py HOSTNAME [HOSTNAME ...]

The system resolver is used, so /etc/hosts, nsswitch.conf, and the DNS servers
configured on the control node are honoured. When a hostname has several
addresses, the first IPv4 address wins; when a hostname has no IPv4 address, the
first IPv6 address is used instead.
"""

import json
import socket
import sys


def resolve(hostname):
    addresses = []
    for info in socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM):
        address = info[4][0]
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        raise ValueError("no address returned")
    ipv4 = [address for address in addresses if ":" not in address]
    return ipv4[0] if ipv4 else addresses[0]


def main(argv):
    if len(argv) < 2:
        print("usage: resolve_hostnames.py HOSTNAME [HOSTNAME ...]", file=sys.stderr)
        return 2
    mapping = {}
    failures = []
    for hostname in argv[1:]:
        try:
            mapping[hostname] = resolve(hostname)
        except (OSError, ValueError) as error:
            failures.append(f"{hostname}: {error}")
    if failures:
        print("failed to resolve: " + ", ".join(failures), file=sys.stderr)
        return 1
    print(json.dumps(dict(sorted(mapping.items())), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
