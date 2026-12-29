#!/bin/bash
# Debian 12 amd64 clean runtime. Extract only authenticated package archives.
set -euo pipefail
mkdir -p debs rootfs
cd debs
apt-get download dash bash coreutils mawk grep hostname libc-bin libc6 libgcc-s1 libstdc++6 libpcre2-8-0 libselinux1 libacl1 libattr1 libgmp10 libtinfo6 libevent-2.1-7 libevent-core-2.1-7 libevent-extra-2.1-7 libevent-openssl-2.1-7 libevent-pthreads-2.1-7 libssl3 libsqlite3-0 python3.11-minimal libpython3.11-minimal libpython3.11-stdlib python3-cryptography python3-cffi-backend libffi8 libbz2-1.0 liblzma5 zlib1g libexpat1 libuuid1 libcrypt1 libtirpc3 libnsl2 libncursesw6 libreadline8 libdb5.3 libzstd1
for p in *.deb; do dpkg-deb -x "$p" ../rootfs; done
cd ../rootfs
mkdir -p tmp etc opt/ts3-relay usr/bin
chmod 1777 tmp
ln -sf dash bin/sh
ln -sf python3.11 usr/bin/python3
ln -sf mawk usr/bin/awk
printf 'root:x:0:0:root:/root:/bin/sh\nnobody:x:65534:65534:nobody:/nonexistent:/bin/false\n' >etc/passwd
printf 'root:x:0:\nnogroup:x:65534:\n' >etc/group
printf 'hosts: files dns\n' >etc/nsswitch.conf
find . -type f -perm /6000 -exec chmod a-s {} +
