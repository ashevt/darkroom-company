#!/bin/sh
# exe.dev runs this concurrently with early SSH commands on a fresh VM.
set -eu
if node -e 'const [major,minor] = process.versions.node.split(".").map(Number); process.exit(major > 24 || (major === 24 && minor >= 11) ? 0 : 1)' 2>/dev/null; then
    codex --version
    exit 0
fi
umask 077
# The official plugin sources this file in non-interactive sessions. Wait
# briefly for an atomic install so the first workspace operation can use Node.
cat >> "$HOME/.profile" <<'PROFILE'

darkroom_wait=0
while [ ! -x "$HOME/.darkroom-node/bin/node" ] && [ "$darkroom_wait" -lt 22 ]; do
    sleep 1
    darkroom_wait=$((darkroom_wait + 1))
done
unset darkroom_wait
export PATH="$HOME/.darkroom-node/bin:$PATH"
PROFILE
case "$(uname -m)" in
    x86_64) arch=x64; checksum=4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb ;;
    aarch64) arch=arm64; checksum=6e51a2ada00f0011cc266f65d98922b403d7ad88f809ca2aa615a5fe1ce6e86c ;;
    *) exit 1 ;;
esac
cd "$(mktemp -d "$HOME/.node-bootstrap.XXXXXXXX")"
archive="node-v24.22.3-linux-$arch"
curl -fsS --max-time 18 "https://nodejs.org/dist/v24.22.3/$archive.tar.xz" -o node.tar.xz
echo "$checksum  node.tar.xz" | sha256sum -c -
tar -xJf node.tar.xz
mv "$archive" "$HOME/.darkroom-node"
rm node.tar.xz
"$HOME/.darkroom-node/bin/node" --version
codex --version
