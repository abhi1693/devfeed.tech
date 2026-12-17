#!/bin/sh
# Temporary fallback while Alpine 3.24's ARM64 repository lags its security fixes.
set -eu
mode=$1
profile=$2
shift 2
case "$profile" in
    python) set -- 'krb5-libs>=1.22.4-r0' 'sqlite-libs>=3.54.1-r1' "$@" ;;
    node) ;;
    *) exit 1 ;;
esac
set -- 'busybox>=1.37.0-r35' "$@"

if [ "$mode" = install ]; then
    apk upgrade --no-cache
    if [ -d /runtime-apks/main ]; then
        set -- --keys-dir /runtime-apks/keys -X /runtime-apks/main "$@"
    fi
    exec apk add --no-cache "$@"
fi
[ "$mode" = prepare ]
if apk add --no-cache --simulate "$@" >/dev/null 2>&1; then
    exit 0
fi

revision=6886ccb041fe43c9cf0f1a76ad3d9a1f2a24785c
digest=d8cef8fcaf10ce4c3f1138b020a4bd9de9ef8dc8adcefceff1f98f9edda28e65
apk add --update-cache alpine-sdk curl perl linux-headers openssl-dev utmps-dev utmps-static zip readline-dev
curl --proto '=https' -fsS --retry 3 "https://codeload.github.com/alpinelinux/aports/tar.gz/$revision" -o /tmp/aports.tgz
echo "$digest  /tmp/aports.tgz" | sha256sum -c -
adduser -D -G abuild builder
cd /home/builder
tar -xzf /tmp/aports.tgz --strip-components=1 "aports-$revision/main/busybox" "aports-$revision/main/sqlite"
chown -R builder:abuild main
# BuildKit can stall in fakeroot. Compile and test unprivileged, then
# package in this disposable stage with an ephemeral signing key.
abuild-keygen -an
cp -r /etc/apk/keys /runtime-apks/keys
cp /root/.abuild/*.pub /runtime-apks/keys/
cp /root/.abuild/*.pub /etc/apk/keys/
for requirement do
    case "$requirement" in
        busybox*) port=busybox ;;
        sqlite-libs*) port=sqlite ;;
        krb5-libs*) continue ;;
        *) exit 1 ;;
    esac
    # abuild verifies all upstream sources against the recipe's SHA-512 hashes.
    if ! apk add --no-cache --simulate "$requirement" >/dev/null 2>&1; then
        su builder -c "cd main/$port && abuild validate clean fetch unpack prepare build"
        if [ "$port" = busybox ]; then
            # Alpine's SQLite recipe declares !check.
            su builder -c "cd main/$port && abuild check"
        fi
        (cd "main/$port" && abuild -F rootpkg index)
    fi
done
cp -r /root/packages/main /runtime-apks/
rm -rf /root/.abuild
