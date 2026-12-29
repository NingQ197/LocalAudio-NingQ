#!/bin/bash
# Run in a disposable Debian 12 amd64 builder after rootfs.sh.
set -euo pipefail
test -f rootfs/bin/sh
test -x coturn-4.18.0/bin/turnserver
grep -q "TS_QUERY_HOST" issuer/issuer.py
install -m 0555 coturn-4.18.0/bin/{turnserver,turnutils_stunclient} rootfs/usr/bin/
install -m 0444 coturn-4.18.0/LICENSE rootfs/opt/ts3-relay/COTURN-LICENSE
install -m 0555 server/{entrypoint.sh,healthcheck.sh} rootfs/opt/ts3-relay/
install -m 0444 server/{denied-peers.conf,ipv6.awk,THIRD_PARTY_NOTICES.txt} rootfs/opt/ts3-relay/
install -m 0444 issuer/issuer.py rootfs/issuer.py
chroot rootfs ldd /usr/bin/turnserver > /tmp/sq-libs
! grep -q 'not found' /tmp/sq-libs
grep -q libsqlite3 /tmp/sq-libs
chroot rootfs /usr/bin/turnserver --version
tar --owner=0 --group=0 -C rootfs -cf - . | docker import --change 'USER 65534:65534' --change 'WORKDIR /tmp' --change 'ENV PATH=/usr/bin:/bin:/usr/sbin:/sbin' --change 'ENTRYPOINT ["/opt/ts3-relay/entrypoint.sh"]' - localaudio-sq:1.0
docker save localaudio-sq:1.0 > image.tar
chmod 644 image.tar
