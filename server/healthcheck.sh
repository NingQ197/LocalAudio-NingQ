#!/bin/sh
set -eu
probe() {
  # coturn 4.18.0 can exit 0 on a STUN error or an unrelated datagram.
  # Require the discovered loopback mapping as well as a successful exit.
  # Two sequential probes must fit inside Docker's five-second health timeout.
  reply=$(/usr/bin/turnutils_stunclient -t 1500 -p "${TURN_PORT:-21113}" "$1" 2>&1) || return 1
  case "$reply" in
    *"IPv$2. UDP reflexive addr: $1:"*) return 0;;
    *) return 1;;
  esac
}
case "${TURN_IP_MODE:-ipv4}" in
  ipv4) probe 127.0.0.1 4;;
  dual) probe 127.0.0.1 4; probe ::1 6;;
  ipv6) probe ::1 6;;
  *) exit 1;;
esac
