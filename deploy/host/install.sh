#!/usr/bin/env bash
# On a dedicated exe.dev Ubuntu/Debian VM, install the validated project checkout.
set -euo pipefail
[[ "$(id -u)" == "0" ]] || exit 1
src="$(cd -- "$(dirname -- "$0")/../.." && pwd)"
candidate_env="${1:-/etc/darkroom}"
test -s "$candidate_env/api.env"
test -s "$candidate_env/worker.env"
browser_mode="${2:-static}"
[[ "$browser_mode" == static || "$browser_mode" == isolated ]] || { echo "Unknown browser mode." >&2; exit 1; }
if [[ "$browser_mode" == isolated && "$(uname -m)" != x86_64 ]]; then
    echo "The dynamic browser image currently targets linux/amd64." >&2; exit 1
fi
if ! systemctl is-active --quiet darkroom-api; then
    python3 - <<'VERIFY'
import socket
with socket.socket() as probe:
    try: probe.bind(("0.0.0.0",8000))
    except OSError as exc: raise SystemExit("Port 8000 already has a listener. Resolve host ownership first.") from exc
VERIFY
fi
umask 022
export DEBIAN_FRONTEND=noninteractive
apt-get -qq update
packages=(python3-venv git curl ca-certificates xz-utils)
if [[ "$browser_mode" == isolated ]]; then
    packages+=(zstd)
    command -v docker >/dev/null || packages+=(docker.io)
fi
apt-get -qy --no-install-recommends install "${packages[@]}"
getent group darkroom-data >/dev/null || groupadd --system darkroom-data
for account in darkroom-web darkroom-worker; do
    if ! id "$account" >/dev/null 2>&1; then
        useradd --system --gid darkroom-data --home-dir "/var/lib/$account" --shell /usr/sbin/nologin "$account"
    fi
done
install -d -m 2770 -o darkroom-worker -g darkroom-data /var/lib/darkroom
# SQLite otherwise creates the first database with owner-only write access.
touch /var/lib/darkroom/factory.sqlite3
for file in /var/lib/darkroom/factory.sqlite3{,-shm,-wal}; do
    if [[ -f "$file" ]]; then chgrp darkroom-data "$file"; chmod 0660 "$file"; fi
done
install -d -m 0700 -o darkroom-worker -g darkroom-data /var/lib/darkroom-worker
install -d -m 0755 /opt/darkroom
# A release owns its interpreter and dependencies. Switching back to a prior
# source tree also restores the exact previously working environment.
if [[ ! -f "$src/.venv/.ready" ]]; then
    python3 -m venv "$src/.venv"
    "$src/.venv/bin/pip" install --disable-pip-version-check --no-input -r "$src/requirements.txt"
    touch "$src/.venv/.ready"
fi

# The native board serves the reviewed team from the active release.
if [[ -f /etc/systemd/system/darkroom-api.service.d/95-native.conf ]]; then
    (cd "$src" && .venv/bin/python -m deploy.paperclip.company --zip && chmod 644 darkroom-team.zip)
fi

install -d -m 0700 /etc/darkroom
if [[ "$browser_mode" == isolated ]]; then
    systemctl enable --now docker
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
    "$src/.venv/bin/python" "$src/deploy/browser/build.py"
    image_id="$(docker image inspect darkroom-browser:verified --format '{{.Id}}')"
    docker run --rm --pull=never --runtime=runsc --network=none --entrypoint /bin/true "$image_id"
    printf 'DARKROOM_BROWSER_IMAGE=%s\nDARKROOM_BROWSER_AVAILABLE=true\nDARKROOM_BROWSER_BROKER=1\n' "$image_id" > /etc/darkroom/.browser.env.next
else
    echo DARKROOM_BROWSER_AVAILABLE=false > /etc/darkroom/.browser.env.next
fi
chmod 0600 /etc/darkroom/.browser.env.next
bash "$src/deploy/paperclip/install.sh"
previous=""
if [[ -e /opt/darkroom/current/factory/app.py ]]; then previous="$(readlink -f /opt/darkroom/current)"; fi
before="$(mktemp -d /etc/darkroom/.before-XXXXXX)"
for name in api worker browser; do
    if [[ -f /etc/darkroom/$name.env ]]; then cp -p "/etc/darkroom/$name.env" "$before/$name.env"; fi
done
dropin=/etc/systemd/system/darkroom-worker.service.d/browser.conf
if [[ -f "$dropin" ]]; then cp -p "$dropin" "$before/browser.conf"; fi
rollback() {
    local failed=$?
    set +e
    trap - ERR
    if [[ -f "$before/browser.conf" ]]; then
        install -D -m 0644 "$before/browser.conf" "$dropin"
    else
        rm -f -- "$dropin"
    fi
    for name in api worker browser; do
        if [[ -f "$before/$name.env" ]]; then
            install -m 0600 "$before/$name.env" "/etc/darkroom/$name.env"
        else
            rm -f -- "/etc/darkroom/$name.env"
        fi
    done
    if [[ -n "$previous" && -f "$previous/factory/app.py" ]]; then
        ln -sfn "$previous" /opt/darkroom/current.previous
        mv -Tf /opt/darkroom/current.previous /opt/darkroom/current
        for role in api worker; do
            if [[ -f "$before/$role.env" ]]; then
                install -m 0644 "$previous/deploy/host/darkroom-$role.service" /etc/systemd/system/
            fi
        done
        systemctl daemon-reload
        systemctl restart darkroom-api darkroom-worker
    else
        systemctl disable --now darkroom-worker darkroom-api
    fi
    rm -rf -- "$before"
    exit "$failed"
}
trap rollback ERR
mv /etc/darkroom/.browser.env.next /etc/darkroom/browser.env
if [[ "$browser_mode" == isolated ]]; then
    install -d -m 0755 "$(dirname "$dropin")"
    install -m 0644 "$src"/deploy/host/darkroom-browser{.socket,@.service} /etc/systemd/system/
    printf '[Unit]\nRequires=darkroom-browser.socket\nAfter=darkroom-browser.socket\n' > "$dropin"
else
    rm -f -- "$dropin"
fi
if [[ "$candidate_env" != /etc/darkroom ]]; then
    for role in api worker; do
        install -m 0600 "$candidate_env/$role.env" "/etc/darkroom/.$role.env.next"
        mv "/etc/darkroom/.$role.env.next" "/etc/darkroom/$role.env"
    done
fi
ln -sfn "$src" /opt/darkroom/current.next
mv -Tf /opt/darkroom/current.next /opt/darkroom/current
for role in api worker; do install -m 0644 "$src/deploy/host/darkroom-$role.service" /etc/systemd/system/; done
systemctl daemon-reload
if [[ "$browser_mode" == static && -f /etc/systemd/system/darkroom-browser.socket ]]; then
    systemctl disable --now darkroom-browser.socket
fi
systemctl enable darkroom-api darkroom-worker
systemctl restart darkroom-api
api_port=8000
if [[ -f /etc/systemd/system/darkroom-api.service.d/95-native.conf ]]; then api_port=8100; fi
curl --fail --silent --show-error --retry 12 --retry-connrefused --retry-delay 1 --retry-max-time 45 --max-time 5 http://127.0.0.1:${api_port}/api/health >/dev/null
systemctl restart darkroom-worker
# A Type=simple unit can enter "active" before Python has initialized its database.
# Only the supervising process holds this persistent exclusive lock.
worker_ready=false
for _ in {1..30}; do
    if systemctl is-active --quiet darkroom-worker && [[ -f /var/lib/darkroom/supervisor.lock ]]; then
        if flock -n -E 81 /var/lib/darkroom/supervisor.lock true; then
            :
        elif [[ "$?" == 81 ]]; then
            worker_ready=true
            break
        fi
    fi
    sleep 1
done
[[ "$worker_ready" == true ]]
if [[ "$browser_mode" == isolated ]]; then
    curl --fail --silent --show-error --max-time 5 http://127.0.0.1:${api_port}/api/health |
        python3 -c 'import json,sys; sys.exit(json.load(sys.stdin).get("dynamic_browser") is not True)'
fi

if [[ "$candidate_env" =~ ^/etc/darkroom/env-releases/([0-9a-f]{64})$ ]]; then
    release_receipt="${BASH_REMATCH[1]}"
    install -d -m 0700 /var/lib/darkroom-host/rollouts
    touch "/var/lib/darkroom-host/rollouts/$release_receipt"
    rm -rf -- "$candidate_env"
fi
trap - ERR
rm -rf -- "$before"
