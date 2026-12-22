#!/bin/sh
set -eu
revision=${GITHUB_SHA:-${GIT_SHA:-$(git rev-parse HEAD)}}
echo "$revision" | grep -Eq '^[0-9a-f]{40}$'
bundle=${BUNDLE:-.local/images}
mkdir -p "$bundle"
digest() {
  if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi
}
. ./scripts/guard.sh
inspect() {
  docker image inspect -f '{{.Id}} {{.Os}}/{{.Architecture}} {{index .Config.Labels "org.opencontainers.image.revision"}} {{.Config.User}}' "$1"
}
identity() {
  observed=$(inspect "$1")
  user=app
  if [ "$2" = web ]; then user=node; fi
  expected="$(cat "$bundle/$2.id") linux/amd64 $revision $user"
  require_same "$observed" "$expected" "$2"
}
metadata() {
  docker run --rm --network none "$API_IMAGE" alembic heads | awk '/\(head\)/ { print $1 }' > "$bundle/schema"
  test "$(wc -l < "$bundle/schema")" -eq 1
  digest contracts/openapi.json > "$bundle/contract"
  docker run --rm --network none -i "$API_IMAGE" python -c 'import sys,json;print(json.load(sys.stdin)["info"]["version"])' < contracts/openapi.json > "$bundle/version"
  echo "$revision" > "$bundle/revision"
}
inventory() {
  for service in api web; do
    docker run --rm --network none -e SYFT_CHECK_FOR_APP_UPDATE=false -v "$PWD/$bundle:/input:ro" anchore/syft:v1.58.0@sha256:1be4f32a53fdf0e20751603b88a26853044648089a017cc5cad7f5778a9fda03 \
      "docker-archive:/input/$service.tar" -o syft-json > "$bundle/$service.sbom.json"
  done
  cache=$(docker volume create)
  trap 'docker volume rm "$cache" >/dev/null' EXIT
  for service in api web; do
    docker run --rm --user 0:0 --cap-drop ALL --security-opt no-new-privileges -e GRYPE_CHECK_FOR_APP_UPDATE=false -e GRYPE_DB_CACHE_DIR=/db -v "$cache:/db" \
      -v "$PWD/$bundle:/input:ro" anchore/grype:v0.124.0@sha256:4a04a5aa499cf7b31034a7a64adc098d642ab35b76535db878503dfacf8e9a77 \
      "sbom:/input/$service.sbom.json" --fail-on critical -o table > "$bundle/$service.findings"
    head -12 "$bundle/$service.findings"
  done
}
sums() {
  for f in api.tar web.tar tag api.id web.id schema contract version revision; do
    digest "$bundle/$f"
  done
}
load_images() {
  require_same "$(sums)" "$(cat "$bundle/checksums")" transporte
  require_same "$(cat "$bundle/revision")" "$revision" SHA
  require_same "$(digest contracts/openapi.json)" "$(cat "$bundle/contract")" OpenAPI
  for service in api web; do
    docker load -i "$bundle/$service.tar"
    identity "grade-$service:$label" "$service"
  done
}
export API_IMAGE WEB_IMAGE SCHEMA_HEAD
case "$1" in
  build)
    unique=$(mktemp -d "$bundle/run.XXXXXX")
    label="$revision-$(basename "$unique" | tr '[:upper:]' '[:lower:]')"
    rmdir "$unique"
    echo "$label" > "$bundle/tag"
    for service in api web; do
      image="grade-$service:$label"
      docker build -q --platform linux/amd64 --provenance=false --target runtime \
        --label "org.opencontainers.image.source=https://github.com/caranguejo-mg/grade-onze" \
        --label "org.opencontainers.image.revision=$revision" -t "$image" -f "$service/Dockerfile" .
      docker image inspect -f '{{.Id}}' "$image" > "$bundle/$service.id"
      identity "$image" "$service"
      docker save -o "$bundle/$service.tar" "$image"
      docker image rm "$image"
    done
    API_IMAGE=grade-api:$label
    WEB_IMAGE=grade-web:$label
    for service in api web; do
      docker load -i "$bundle/$service.tar"
      identity "grade-$service:$label" "$service"
    done
    metadata
    sums > "$bundle/checksums"
    SCHEMA_HEAD=$(cat "$bundle/schema")
    sh scripts/smoke.sh
    sh scripts/images.sh probe
    ;;
  probe)
    # Check the same rejection paths on a disposable copy, before docker load or migration.
    temp=$(mktemp -d)
    trap 'rm -rf "$temp"' EXIT
    cp "$bundle"/*.id "$bundle"/tag "$bundle"/schema "$bundle"/revision "$bundle"/contract \
      "$bundle"/version "$temp/"
    cp "$bundle/api.tar" "$temp/api.tar"
    cp "$bundle/web.tar" "$temp/web.tar"
    bundle=$temp
    sums > "$temp/checksums"
    label=$(cat "$temp/tag")
    # Export the same API configuration under a second tag, as a different transport.
    docker tag "grade-api:$label" "grade-api:probe-$label"
    docker save -o "$temp/api.tar" "grade-api:probe-$label"
    docker image rm "grade-api:probe-$label" >/dev/null
    if (load_images) 2>"$temp/error"; then exit 1; fi
    grep -F 'Divergência em transporte' "$temp/error"
    if (require_same "$revision" "obsolete" SHA); then exit 1; fi
    if (require_same "authorized" "replacement" manifesto); then exit 1; fi
    ;;
  load)
    require_same "$EXPECTED" "$(digest "$bundle/seal" | cut -d' ' -f1)" seal
    sha256sum --check "$bundle/seal"
    label=$(cat "$bundle/tag")
    load_images
    ;;
  inspect)
    identity "$API_IMAGE" api
    identity "$WEB_IMAGE" web
    SCHEMA_HEAD=$(cat "$bundle/schema")
    sh scripts/smoke.sh
    ;;
  scan)
    inventory
    for file in api web; do
      test -s "$bundle/$file.sbom.json"
      test -f "$bundle/$file.findings"
    done
    digest "$bundle/checksums" > "$bundle/seal"
    for file in "$bundle"/*.sbom.json "$bundle"/*.findings; do digest "$file" >> "$bundle/seal"; done
    ;;
  *) exit 2 ;;
esac
