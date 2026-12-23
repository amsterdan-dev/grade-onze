#!/bin/sh
# Run on a trusted checkout. The CD job publishes the pins independently
# from the release artifacts. A is the authorized revision, B is older.
set -eu
. ./scripts/guard.sh
a=$1
b=$2
case "$#:${3:-}" in 2:|3:rollback) ;; *) exit 2 ;; esac
pin() { sha256sum "$1/manifest.json" | cut -d' ' -f1; }
field() { jq -er ".$2" "$1/manifest.json"; }
require_same "${APPROVED_A:?}" "$(pin "$a")" manifesto
require_same "${APPROVED_B:?}" "$(pin "$b")" manifesto
test "$APPROVED_A" != "$APPROVED_B"
repo=caranguejo-mg/grade-onze
revision=$(git rev-parse HEAD)
require_tip "$revision" "$repo"
current=$(field "$a" sha)
previous=$(field "$b" sha)
for sha in "$current" "$previous"; do
    test "${#sha}" = 40 && echo "$sha" | grep -Eq '^[a-f0-9]{40}$' || exit 1
done
test "$previous" != "$current"
git merge-base --is-ancestor "$previous" "$current"
if [ "$current" != "$revision" ]; then
    scope=$(bash scripts/ci-scope.bash "$current" "$revision" release)
    require_same docs "$scope" origem
    echo "I5 · Imagens de $current. Até $revision, apenas documentação."
fi
verify_bundle() (
    bundle=$1
    sha=$(field "$bundle" sha)
    run=$(field "$bundle" run)
    echo "$sha" | grep -Eq '^[a-f0-9]{40}$'
    echo "$run" | grep -Eq '^[0-9]+$'
    gh api "repos/$repo/actions/runs/$run" | jq -e --arg sha "$sha" '
        .head_sha==$sha and .head_branch=="main" and .event=="push"
        and .path==".github/workflows/ci.yml" and .conclusion=="success"' >/dev/null
    require_same 'CI required: success' "$(field "$bundle" ci)" CI
    require_same linux/amd64 "$(field "$bundle" platform)" plataforma
    require_same "$(git show "$sha:contracts/openapi.json" | sha256sum | cut -d' ' -f1)" \
        "$(field "$bundle" contract)" contrato
    require_same "$(git show "$sha:contracts/openapi.json" | jq -er .info.version)" \
        "$(field "$bundle" version)" versão
    require_same "$(cat "$bundle/schema")" "$(field "$bundle" schema)" banco
    require_same "$(sha256sum "$bundle/checksums" | cut -d' ' -f1)" "$(field "$bundle" files)" arquivos
    require_images "$(field "$bundle" api)" "$(field "$bundle" web)" "$(cat "$bundle/api.digest")" \
        "$(cat "$bundle/web.digest")" "$(field "$bundle" worker)"
    for service in api web; do
        image=$(field "$bundle" "$service")
        test "${image%@*}" = "ghcr.io/$repo-$service"
        echo "${image##*@}" | grep -Eq '^sha256:[0-9a-f]{64}$'
        gh attestation verify "oci://$image" --repo "$repo" --source-ref refs/heads/main \
            --source-digest "$sha" --signer-workflow "$repo/.github/workflows/cd.yml" \
            --deny-self-hosted-runners
        docker pull --platform linux/amd64 "$image" >/dev/null
        config=$(docker buildx imagetools inspect --raw "$image" | jq -er '.config.digest')
        require_same "$(field "$bundle" "${service}Id")" "$config" configuração
        # Engines can report either the image manifest ID or configuration ID.
        actual=$(docker image inspect --format '{{.Id}}' "$image")
        case "$actual" in "$config"|"${image##*@}") ;; *) exit 1 ;; esac
        require_same "$sha linux/amd64" "$(docker image inspect -f \
            '{{index .Config.Labels "org.opencontainers.image.revision"}} {{.Os}}/{{.Architecture}}' "$image")" origem
        echo "I5 · $service em $sha, assinatura e identidade conferidas."
    done
    require_same "$(field "$bundle" schema) (head)" \
        "$(docker run --rm --network none "$(field "$bundle" api)" alembic heads)" banco
)
verify_bundle "$b"
verify_bundle "$a"
api=$(field "$a" api)
web=$(field "$a" web)
worker=$(field "$a" worker)
other=$(field "$b" web)
test "$web" != "$other"
if (require_images "$api" "$web" "$api" "$other" "$worker"); then exit 1; fi
if (require_same "$APPROVED_A" "$(pin "$b")" manifesto); then exit 1; fi
echo 'I5 · mistura e troca de manifesto bloqueadas antes da migração.'
require_images "$api" "$web" "$(cat "$a/api.digest")" "$(cat "$a/web.digest")" "$worker"
require_tip "$revision" "$repo"
if [ "${3:-}" = rollback ]; then exit 0; fi
API_IMAGE=$api WEB_IMAGE=$web SCHEMA_HEAD=$(field "$a" schema)
export API_IMAGE WEB_IMAGE SCHEMA_HEAD
sh scripts/smoke.sh
