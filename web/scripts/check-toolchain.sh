#!/bin/sh
# Run inside an ephemeral web container. A failure for the wrong reason is a failure here.
set -eu
probe="$(mktemp -d)"
trap 'rm -rf "$probe"' EXIT
cp package.json tsconfig.json vite.config.ts "$probe/"
ln -s "$PWD/node_modules" "$probe/node_modules"
mkdir "$probe/src"
cd "$probe"

reject() {
  printf '%s\n' "$1" > src/probe.ts
  if vp check --continue-on-error > "$probe/result.log" 2>&1; then
    echo "O Vite+ aceitou a infração $2" >&2
    exit 1
  fi
  grep -F "src/probe.ts" result.log >/dev/null && grep -Ei "$2" result.log >/dev/null || {
    cat result.log >&2
    exit 1
  }
  echo "Rejeição confirmada ($2)"
}

reject 'export const a=1' 'formatting issues'
reject 'debugger;' 'no-debugger'
reject 'export const value: number = "texto";' 'TS2322|not assignable'
