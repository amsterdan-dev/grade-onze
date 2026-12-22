#!/bin/sh
# Value on the trusted channel, then value reported by the candidate.
require_same() {
  if [ "$1" != "$2" ] || [ -z "$1" ]; then
    echo "Entrega recusada. Divergência em $3." >&2
    exit 1
  fi
}

# The worker and migration must use the approved API image.
require_images() {
  require_same "$1" "$3" api
  require_same "$2" "$4" web
  require_same "$1" "$5" worker
}

# Retry only the observed transient registry error with the same local tag.
push_image() {
  attempt=1
  while ! docker push "$1" > "$2" 2>&1; do
    if [ "$attempt" -ge 3 ] || ! grep -Fxq 'unknown blob' "$2"; then
      cat "$2" >&2
      return 1
    fi
    echo "GHCR indisponível para uma camada. Repetindo envio $attempt de 2." >&2
    sleep "$((attempt * 5))"
    attempt=$((attempt + 1))
  done
  cat "$2"
}
