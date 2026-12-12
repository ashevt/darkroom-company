#!/bin/bash
set -eu
cd "$(dirname "$0")"
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
cp Dockerfile package.json check-ui session.py "$dir/"
cp -L /usr/local/bin/codex "$dir/codex"
cp -L /usr/local/bin/codex-code-mode-host "$dir/"
mkdir "$dir/npm"
curl -fsSL https://registry.npmjs.org/npm/-/npm-11.11.0.tgz | tar xz -C "$dir/npm" --strip-components=1
docker build -t darkroom-studio:pilot "$dir"
