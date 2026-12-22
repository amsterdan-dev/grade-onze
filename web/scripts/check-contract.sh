#!/bin/sh
set -eu
temp="$(mktemp -d)"
trap 'rm -rf "$temp"' EXIT
mkdir -p "$temp/web/src/api" "$temp/contracts"
cp ../contracts/openapi.json "$temp/contracts/"
cp package.json tsconfig.json orval.config.ts "$temp/web/"
cp src/api/transport.ts src/api/session.ts "$temp/web/src/api/"
ln -s "$PWD/node_modules" "$temp/web/node_modules"
(cd "$temp/web" && node_modules/.bin/orval --config orval.config.ts)
diff -ru src/api/generated "$temp/web/src/api/generated"
