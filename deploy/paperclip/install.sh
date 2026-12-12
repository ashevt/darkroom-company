#!/usr/bin/env bash
# Install and bootstrap the pinned release on a dedicated Debian/Ubuntu VM.
set -euo pipefail
[[ "$(id -u)" == "0" ]] || { echo "Run as root on the dedicated Factory host." >&2; exit 1; }
umask 077
src="$(cd -- "$(dirname -- "$0")" && pwd)"
base=/opt/darkroom-paperclip
state=/etc/darkroom/paperclip
account=darkroom-paperclip
data=/var/lib/darkroom-paperclip
node_version=24.22.3
mkdir -p "$base"
chmod 0755 "$base"
install -d -m 0700 "$state"
if ! id "$account" >/dev/null 2>&1; then
    useradd --system --user-group --home-dir "$data" --create-home --shell /usr/sbin/nologin "$account"
fi
install -d -m 0700 -o "$account" -g "$account" "$data"
case "$(uname -m)" in
    x86_64) arch=x64; checksum=4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb ;;
    aarch64) arch=arm64; checksum=6e51a2ada00f0011cc266f65d98922b403d7ad88f809ca2aa615a5fe1ce6e86c ;;
    *) echo "Unsupported Node architecture." >&2; exit 1 ;;
esac
download="$(mktemp -d "$base/.download-XXXXXX")"
stage=""
cleanup() {
    rm -rf -- "$download"
    if [[ -n "$stage" ]]; then rm -rf -- "$stage"; fi
}
trap cleanup EXIT
node_dir="$base/node-v$node_version-linux-$arch"
if [[ ! -x "$node_dir/bin/node" ]]; then
    archive="$download/node.tar.xz"
    curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 --max-time 180 "https://nodejs.org/dist/v$node_version/node-v$node_version-linux-$arch.tar.xz" -o "$archive"
    echo "$checksum  $archive" | sha256sum --check --status
    tar -xJf "$archive" -C "$download"
    baked="$download/node-v$node_version-linux-$arch"
    test "$("$baked/bin/node" --version)" = "v$node_version"
    chmod -R a+rX "$baked"
    mv -T "$baked" "$node_dir"
fi
ln -sfn "$node_dir" "$base/node"
release=2026.1207.0
app="$base/releases/$release"
install -d -m 0755 "$base/releases"
if [[ ! -f "$app/.complete" ]]; then
    stage="$(mktemp -d "$base/releases/.install-XXXXXX")"
    install -m 0644 "$src/package.json" "$src/package-lock.json" "$stage/"
    (cd "$stage"; PATH="$base/node/bin:$PATH" "$base/node/bin/npm" --cache "$download/npm-cache" install --omit=dev --ignore-scripts --no-audit --no-fund)
    (cd "$stage/node_modules/@embedded-postgres/linux-$arch"; "$base/node/bin/node" scripts/hydrate-symlinks.js)
    touch "$stage/.complete"
    chmod -R a+rX "$stage"
    mv -T "$stage" "$app"
fi
python3 "$src/compat.py" "$app"
ln -sfn "$app" "$base/release"
python3 "$src/bootstrap.py" initialize --state "$state"
install -m 0644 "$src/darkroom-paperclip.service" /etc/systemd/system/darkroom-paperclip.service
systemctl daemon-reload
if ! systemctl is-active --quiet darkroom-paperclip.service; then
    python3 - <<'VERIFY'
import socket
with socket.socket() as probe:
    try:
        probe.bind(("127.0.0.1", 3100))
    except OSError as exc:
        raise SystemExit("Loopback port 3100 is occupied. Check its owner before installing.") from exc
VERIFY
fi
systemctl enable --now darkroom-paperclip.service
python3 "$src/bootstrap.py" authorize --state "$state"
# Close native registration after first bootstrap. Darkroom end users sign in via its own identity provider.
if ! grep -qx 'PAPERCLIP_AUTH_DISABLE_SIGN_UP=true' "$state/paperclip.env"; then
    echo 'PAPERCLIP_AUTH_DISABLE_SIGN_UP=true' >> "$state/paperclip.env"
    systemctl restart darkroom-paperclip.service
    python3 "$src/bootstrap.py" authorize --state "$state"
fi
echo "Paperclip is ready on loopback port 3100. Supervisor EnvironmentFile: $state/supervisor.env"
