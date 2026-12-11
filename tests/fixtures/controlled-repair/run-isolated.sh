#!/bin/sh
# Run the repository's fixed, trusted C sample in a restricted Linux environment.
set -eu

if [ "$#" -ne 1 ]; then
    echo "Usage: sh run-isolated.sh /path/to/trusted-ubuntu-sysroot" >&2
    exit 2
fi

fixture=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
sysroot=$(realpath -- "$1")
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
for file in retry.c check_retry.c candidate.patch; do
    cp -- "$fixture/$file" "$stage/$file"
done

timeout --kill-after=2s 30s bwrap \
    --unshare-all --die-with-parent --new-session --cap-drop ALL --clearenv \
    --ro-bind /usr /usr --tmpfs /usr/local \
    --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --ro-bind "$sysroot/usr" /toolchain --ro-bind "$stage" /input \
    --tmpfs /tmp --dev /dev --proc /proc --chdir /tmp \
    --setenv PATH /usr/bin --setenv LC_ALL C \
    --setenv HOST_NET_NS "$(readlink /proc/self/ns/net)" \
    /usr/bin/sh -eu -c '
        test "$(readlink /proc/self/ns/net)" != "$HOST_NET_NS"
        test ! -e /mnt/c
        test ! -e /home
        test ! -e /etc
        if touch /input/.write-check 2>/dev/null; then
            echo "Input mount unexpectedly writable" >&2
            exit 2
        fi
        cp /input/retry.c /input/check_retry.c .
        checker=$(sha256sum check_retry.c)
        compile_and_capture() {
            build=0
            default=null
            explicit=null
            crt=/toolchain/lib/x86_64-linux-gnu
            /toolchain/bin/tcc -nostdlib \
                -B/toolchain/lib/x86_64-linux-gnu/tcc \
                -I/toolchain/include -I/toolchain/include/x86_64-linux-gnu \
                "$crt/crt1.o" "$crt/crti.o" retry.c check_retry.c \
                /usr/lib/x86_64-linux-gnu/libc.so.6 "$crt/tcc/libtcc1.a" \
                "$crt/crtn.o" -o check || build=$?
            if [ "$build" -eq 0 ]; then
                default=0
                explicit=0
                ./check default >&2 || default=$?
                ./check explicit >&2 || explicit=$?
            fi
            printf "{\"build\":%s,\"default\":%s,\"explicit\":%s}" "$build" "$default" "$explicit"
        }
        baseline=$(compile_and_capture)
        patch_digest=$(sha256sum /input/candidate.patch)
        patch_digest=${patch_digest%% *}
        patch --batch --forward retry.c /input/candidate.patch >&2
        test "$checker" = "$(sha256sum check_retry.c)"
        candidate=$(compile_and_capture)
        printf "{\"baseline\":%s,\"candidate\":%s,\"patch_sha256\":\"%s\"}\n" \
            "$baseline" "$candidate" "$patch_digest"
    '
