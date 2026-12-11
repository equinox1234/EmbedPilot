set -eu
base=$(mktemp -d)
trap 'rm -rf -- "$base"' EXIT
printf 'host-only\n' > "$base/host-marker"
export EMBEDPILOT_HOST_CANARY=host-only
run_probe() {
    bwrap --unshare-all --die-with-parent --new-session --cap-drop ALL --clearenv \
        --ro-bind /usr /usr --tmpfs /usr/local \
        --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
        --tmpfs /tmp --dev /dev --proc /proc --chdir /tmp \
        --setenv PATH /usr/bin --setenv LC_ALL C \
        --setenv HOST_MARKER "$base/host-marker" \
        --setenv HOST_NET_NS "$(readlink /proc/self/ns/net)" "$@"
}
run_probe /usr/bin/sh -eu -c '
    test -z "${EMBEDPILOT_HOST_CANARY-}"
    test ! -e "$HOST_MARKER"
    test "$(readlink /proc/self/ns/net)" != "$HOST_NET_NS"
    findmnt -n -o OPTIONS /usr | grep -qE "(^|,)ro(,|$)"
    (ulimit -f 1024; dd if=/dev/zero of=/tmp/probe bs=1M count=2 2>/dev/null) || result=$?
    test "${result:-0}" -ne 0
    test "$(wc -c </tmp/probe)" -le 1048576
    echo "environment, host path, network, read-only system and file-size probes passed"
'
limit_code=0
run_probe /usr/bin/timeout --kill-after=1s 1s /usr/bin/sh -c '
    while :; do echo heartbeat; sleep 0.1; done &
    wait
' > "$base/heartbeat" || limit_code=$?
test "$limit_code" -eq 124
first=$(wc -l <"$base/heartbeat")
sleep 0.3
last=$(wc -l <"$base/heartbeat")
test "$first" -gt 0
test "$first" -eq "$last"
echo "timeout stopped heartbeat emissions (exit 124, lines $last)"
