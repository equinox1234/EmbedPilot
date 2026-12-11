#!/bin/sh
# Keep the standalone fixed-sample entry point for existing callers.
set -eu
if [ "$#" -ne 1 ]; then
    echo "Usage: sh run-isolated.sh /path/to/trusted-ubuntu-sysroot" >&2
    exit 2
fi
fixture=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
exec /bin/sh "$fixture/../../../src/embedpilot/_repair_isolated.sh" "$(realpath -- "$1")" "$fixture" "$fixture/candidate.patch"
