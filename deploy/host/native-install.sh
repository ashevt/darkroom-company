#!/bin/bash
set -eu
cd /opt/darkroom/current
owner=$(python3 - <<'PY'
import sqlite3,uuid
db=sqlite3.connect("file:/var/lib/darkroom/factory.sqlite3?mode=ro",uri=True)
[(owner,)]=db.execute("select id from people where operator=1").fetchall()
print(uuid.UUID(owner))
PY
)
mkdir -p /etc/systemd/system/{darkroom-api,darkroom-worker,darkroom-paperclip}.service.d
cat >/etc/systemd/system/darkroom-api.service.d/95-native.conf <<UNIT
[Service]
Environment=DARKROOM_BOARD_OWNER=$owner
LoadCredential=board-password:/etc/darkroom/paperclip/operator-password
ExecStart=
ExecStart=/opt/darkroom/current/.venv/bin/python -m uvicorn factory.app:app --host 127.0.0.1 --port 8100 --no-access-log
UNIT
cat >/etc/systemd/system/darkroom-worker.service.d/95-native.conf <<UNIT
[Service]
Environment=DARKROOM_NATIVE_DELIVERY=1
ReadWritePaths=/run/darkroom-native
UNIT
echo 'd /run/darkroom-native 2750 darkroom-worker darkroom-paperclip -' >/etc/tmpfiles.d/darkroom-native.conf
systemd-tmpfiles --create /etc/tmpfiles.d/darkroom-native.conf
if [ "$(readlink /etc/nginx/sites-enabled/default)" = /etc/nginx/sites-available/default ]; then
    mv /etc/nginx/sites-enabled/default /etc/nginx/darkroom-previous-default
fi
echo -e "[Service]\nEnvironment=PAPERCLIP_ALLOWED_HOSTNAMES=darkroom-factory.exe.xyz" >/etc/systemd/system/darkroom-paperclip.service.d/95-native.conf
install -m644 deploy/host/paperclip.nginx /etc/nginx/conf.d/darkroom.conf
nginx -t
systemctl daemon-reload
systemctl restart darkroom-paperclip
systemctl restart darkroom-api darkroom-worker
systemctl enable --now nginx
systemctl reload nginx
