#!/bin/sh
# Run one heavy job at a time on a small machine: tools/heavy.sh <command...>
exec flock "${RX1_LOCK:-/tmp/rx1-heavy.lock}" "$@"
