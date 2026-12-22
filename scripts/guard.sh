#!/bin/sh
# Value on the trusted channel, then value reported by the candidate.
require_same() {
  if [ "$1" != "$2" ] || [ -z "$1" ]; then
    echo "Entrega recusada. Divergência em $3." >&2
    exit 1
  fi
}
