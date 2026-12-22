#!/usr/bin/env bash
# Executado apenas pelo workflow reutilizável em runner hospedado pelo GitHub.
set -euo pipefail
. ./scripts/guard.sh
repo=caranguejo-mg/grade-onze
[[ "$GITHUB_REPOSITORY" == "$repo" && "$GITHUB_REF" == refs/heads/main ]]
[[ "$GITHUB_EVENT_NAME" == push && "$GITHUB_REF_PROTECTED" == true ]]
[[ "$(git rev-parse HEAD)" == "$GITHUB_SHA" ]]
current() {
  remote=$(gh api "repos/$repo/commits/main" --jq .sha)
  require_same "$remote" "$GITHUB_SHA" SHA
}
current
printf '%s' "$GH_TOKEN" | docker login ghcr.io -u "$GITHUB_ACTOR" --password-stdin
manifest=release/manifest.json
if [[ "$1" == publish ]]; then
  mkdir release
  cp .local/images/{*.sbom.json,*.findings,seal,checksums,*.id,schema,contract,version} release/
  tag=$(cat .local/images/tag)
  for service in api web; do
    target="ghcr.io/$repo-$service:$GITHUB_SHA-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
    docker tag "grade-$service:$tag" "$target"
    push_image "$target" "$RUNNER_TEMP/push"
    digest=$(awk '/digest: sha256:/ {print $3}' "$RUNNER_TEMP/push")
    [[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]
    echo "$service=$digest" >> "$GITHUB_OUTPUT"
    echo "ghcr.io/$repo-$service@$digest" > "release/$service.digest"
  done
  jq -n --arg sha "$GITHUB_SHA" --arg run "$GITHUB_RUN_ID" \
    --arg api "$(cat release/api.digest)" --arg web "$(cat release/web.digest)" \
    --arg apiId "$(cat release/api.id)" --arg webId "$(cat release/web.id)" \
    --arg contract "$(cut -d' ' -f1 release/contract)" --arg version "$(cat release/version)" \
    --arg schema "$(cat release/schema)" --arg files "$(sha256sum release/checksums | cut -d' ' -f1)" \
    '{sha:$sha,run:$run,api:$api,worker:$api,web:$web,apiId:$apiId,webId:$webId,
      contract:$contract,version:$version,schema:$schema,files:$files,
      platform:"linux/amd64",ci:"CI required: success"}' > "$manifest"
elif [[ "$1" == verify ]]; then
  trap 'docker logout ghcr.io >/dev/null' EXIT
  require_same "$EXPECTED_MANIFEST" "$(sha256sum "$manifest" | cut -d' ' -f1)" manifesto
  test "$(sha256sum release/checksums | cut -d' ' -f1)" = "$(jq -r .files "$manifest")"
  jq -e --arg sha "$GITHUB_SHA" --arg run "$GITHUB_RUN_ID" \
    --arg contract "$(sha256sum contracts/openapi.json | cut -d' ' -f1)" \
    --arg version "$(jq -r .info.version contracts/openapi.json)" \
    --arg schema "$(cat release/schema)" --arg api "$(cat release/api.id)" --arg web "$(cat release/web.id)" \
    '.sha == $sha and .run == $run and .contract == $contract and .version == $version and
     .schema == $schema and .apiId == $api and .webId == $web and .platform == "linux/amd64" and
     .api == .worker' "$manifest"
  API_IMAGE=$(cat release/api.digest)
  WEB_IMAGE=$(cat release/web.digest)
  require_images "$(jq -r .api "$manifest")" "$(jq -r .web "$manifest")" \
    "$API_IMAGE" "$WEB_IMAGE" "$(jq -r .worker "$manifest")"
  for service in api web; do
    image=$(jq -r ".$service" "$manifest")
    [[ "$image" =~ ^ghcr\.io/caranguejo-mg/grade-onze-${service}@sha256:[a-f0-9]{64}$ ]]
    gh attestation verify "oci://$image" --repo "$repo" --source-ref refs/heads/main \
      --source-digest "$GITHUB_SHA" --signer-workflow "$repo/.github/workflows/cd.yml" \
      --deny-self-hosted-runners
    docker pull --platform linux/amd64 "$image"
  done
  export API_IMAGE WEB_IMAGE BUNDLE=release
  test "$(docker run --rm --network none "$API_IMAGE" alembic heads)" = "$(cat release/schema) (head)"
  current
  sh scripts/images.sh inspect
  echo "Ensaio isolado concluído para $EXPECTED_MANIFEST" >> "$GITHUB_STEP_SUMMARY"
  cat "$manifest"
else
  exit 2
fi
