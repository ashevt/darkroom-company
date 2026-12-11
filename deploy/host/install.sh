#!/usr/bin/env bash
# On a dedicated exe.dev Ubuntu/Debian VM, install the validated project checkout.
set -euo pipefail
[[ "$(id -u)" == "0" ]] || exit 1
src="$(cd -- "$(dirname -- "$0")/../.." && pwd)"
test -s /etc/darkroom/api.env
test -s /etc/darkroom/worker.env
[[ "$(uname -m)" == x86_64 ]] || { echo "The browser image currently targets linux/amd64." >&2; exit 1; }
umask 022
export DEBIAN_FRONTEND=noninteractive
apt-get -qq update
packages=(python3-venv git curl ca-certificates xz-utils zstd)
command -v docker >/dev/null || packages+=(docker.io)
apt-get -qy --no-install-recommends install "${packages[@]}"
systemctl enable --now docker
getent group darkroom-data >/dev/null || groupadd --system darkroom-data
for account in darkroom-web darkroom-worker; do
    if ! id "$account" >/dev/null 2>&1; then
        useradd --system --gid darkroom-data --home-dir "/var/lib/$account" --shell /usr/sbin/nologin "$account"
    fi
done
install -d -m 2770 -o darkroom-worker -g darkroom-data /var/lib/darkroom
install -d -m 0700 -o darkroom-worker -g darkroom-data /var/lib/darkroom-worker
install -d -m 0755 /opt/darkroom
python3 -m venv /opt/darkroom/venv
/opt/darkroom/venv/bin/pip install --disable-pip-version-check --no-input -r "$src/requirements.txt"

# Product browser checks require an actual gVisor runtime. Never fall back to runc.
if ! command -v runsc >/dev/null; then
    tmpdir="$(mktemp -d)"; trap 'rm -rf "$tmpdir"' EXIT
    gvisor_url=https://storage.googleapis.com/gvisor/releases/release/20261207.3/x86_64/gvisor.tar.zstd
    curl -fsSL --retry 3 --max-time 180 "$gvisor_url" -o "$tmpdir/gvisor.tar.zstd"
    echo "0cc9a088a613570655f801da5c6ca259d3c9581fa58bc2c52d50e058e5f50807e00a3ba3e5bdd9337e988363e569c8fe042256f220160c3d5a6bb81fd50a6f93  $tmpdir/gvisor.tar.zstd" | sha512sum --check --status
    tar --zstd -xf "$tmpdir/gvisor.tar.zstd" -C /usr/local/bin
fi
if ! docker info --format '{{json .Runtimes}}' | python3 -c 'import json,sys; sys.exit("runsc" not in json.load(sys.stdin))'; then
    runsc install --runtime=runsc
    systemctl reload docker
fi
/opt/darkroom/venv/bin/python "$src/deploy/browser/build.py"
image_id="$(docker image inspect darkroom-browser:verified --format '{{.Id}}')"
docker run --rm --pull=never --runtime=runsc --network=none --entrypoint /bin/true "$image_id"
install -d -m 0700 /etc/darkroom
echo "DARKROOM_BROWSER_IMAGE=$image_id" > /etc/darkroom/browser.env
chmod 0600 /etc/darkroom/browser.env
bash "$src/deploy/paperclip/install.sh"
if ! systemctl is-active --quiet darkroom-api; then
    python3 - <<'VERIFY'
import socket
with socket.socket() as probe:
    try: probe.bind(("0.0.0.0",8000))
    except OSError as exc: raise SystemExit("Port 8000 already has a listener. Resolve host ownership first.") from exc
VERIFY
fi
ln -sfn "$src" /opt/darkroom/current.next
mv -Tf /opt/darkroom/current.next /opt/darkroom/current
for role in api worker; do install -m 0644 "$src/deploy/host/darkroom-$role.service" /etc/systemd/system/; done
systemctl daemon-reload
systemctl enable darkroom-api darkroom-worker
systemctl restart darkroom-api
curl --fail --silent --show-error --retry 12 --retry-connrefused http://127.0.0.1:8000/api/health >/dev/null
systemctl restart darkroom-worker
systemctl is-active --quiet darkroom-worker
