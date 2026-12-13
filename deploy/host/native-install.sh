#!/bin/bash
set -eu
cd /opt/darkroom/current
# Keep the standalone service on loopback for deployment health checks only.
mkdir -p /etc/systemd/system/{darkroom-api,darkroom-worker,darkroom-paperclip}.service.d
cat >/etc/systemd/system/darkroom-api.service.d/95-native.conf <<UNIT
[Service]
Environment=DARKROOM_NATIVE_BOARD=1
UnsetEnvironment=DARKROOM_GOOGLE_CLIENT_ID DARKROOM_GOOGLE_CLIENT_SECRET DARKROOM_BOARD_OWNER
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
cat >/etc/systemd/system/darkroom-paperclip.service.d/95-native.conf <<UNIT
[Service]
Environment=PAPERCLIP_ALLOWED_HOSTNAMES=darkroom-factory.exe.xyz
Environment=PAPERCLIP_AUTH_PUBLIC_BASE_URL=https://darkroom-factory.exe.xyz
Environment=PAPERCLIP_API_URL=http://127.0.0.1:3100
EnvironmentFile=/etc/darkroom/paperclip/board.env
UNIT
# Private HTTPS gate required. Paperclip handles account creation and company invitations.
(umask 077; echo PAPERCLIP_AUTH_DISABLE_SIGN_UP=false > /etc/darkroom/paperclip/board.env)
.venv/bin/python -m deploy.paperclip.company --zip
chmod 644 darkroom-team.zip
install -m644 deploy/host/paperclip.nginx /etc/nginx/conf.d/darkroom.conf
nginx -t
systemctl daemon-reload
systemctl enable --now nginx
systemctl reload nginx
systemctl restart darkroom-paperclip
curl -fsS --retry 45 --retry-all-errors --retry-delay 1 --max-time 4 http://127.0.0.1:3100/api/health >/dev/null
systemctl restart darkroom-api darkroom-worker
