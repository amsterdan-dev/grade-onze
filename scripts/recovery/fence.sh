#!/bin/sh
# I4. Ensaio local descartável. O controle da rede fica fora das duas máquinas.
set -eu

image=python:3.15.3-slim-bookworm@sha256:d774b04182cb28e408cc2857045ca7de23fcd4e813e901ea7c7038c0f43c8017
script="$(cd "$(dirname "$0")" && pwd)/fence.py"
live= held= old= chosen= witness=
cleanup() {
    result=$?
    trap - EXIT
    for id in "$old" "$chosen" "$witness"; do
        if test -n "$id"; then docker rm -f "$id" >/dev/null || result=1; fi
    done
    for id in "$held" "$live"; do
        if test -n "$id"; then docker network rm "$id" >/dev/null || result=1; fi
    done
    if test "$result" != 0; then
        echo 'I4 · Evidência insuficiente. Retomada bloqueada.' >&2
        exit 1
    fi
    echo 'I4 · Isolamento comprovado. Somente o destino recebeu escrita e alcançou os simuladores.'
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

machine() {
    docker create --pull=never --init --network "$live" --user 65534:65534 \
        --cap-drop=ALL --security-opt no-new-privileges --pids-limit=32 --memory=96m \
        --mount "type=bind,src=$script,dst=/fence.py,readonly" \
        "$image" python -I -B /fence.py serve
}
probe() {
    machine_id=$1
    shift
    docker exec "$machine_id" python -I -B /fence.py "$@"
}
address() {
    docker inspect --type container -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$1"
}
attachment() {
    docker inspect --type container -f \
        '{{.State.Running}} {{len .HostConfig.PortBindings}} {{len .NetworkSettings.Networks}} {{range .NetworkSettings.Networks}}{{.NetworkID}} {{.IPAddress}}{{end}}' "$1"
}
verified() {
    # A evidência vem do Docker. Exigir uma única rede por instalação, sem
    # portas publicadas nem um quarto participante que interligue as redes.
    test -n "$1" && test "$1" = "$held" && test "$live" != "$held" &&
        test "$(docker network inspect -f '{{.Internal}} {{len .Containers}}' "$live")" = 'true 2' &&
        test "$(docker network inspect -f '{{.Internal}} {{len .Containers}}' "$held")" = 'true 1' &&
        test "$(attachment "$old")" = "true 0 1 $held $old_ip" &&
        test "$(attachment "$chosen")" = "true 0 1 $live $chosen_ip" &&
        test "$(attachment "$witness")" = "true 0 1 $live $witness_ip"
}
resume() {
    verified "$1" || return 40
    test "$(probe "$witness" write "$chosen_ip")" = '1 0' || return 1
    test "$(probe "$chosen" work "$witness_ip")" = '8 0 0' || return 1
}
blocked() {
    if resume "$1"; then
        echo 'I4 · Escrita liberada sem isolamento.' >&2
        exit 1
    else
        test "$?" = 40
    fi
    test "$(probe "$chosen" counts "$witness_ip")" = "$empty"
    test "$(probe "$witness" counts "$chosen_ip")" = "$empty"
}

docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image" >/dev/null
run=$(docker run --pull=never --rm --network none "$image" python -I -c 'import secrets;print(secrets.token_hex(8))')
live=$(docker network create --internal \
    ${FENCE_LIVE_SUBNET:+--subnet="$FENCE_LIVE_SUBNET"} "grade-i4-$run-live")
held=$(docker network create --internal \
    ${FENCE_HELD_SUBNET:+--subnet="$FENCE_HELD_SUBNET"} "grade-i4-$run-held")
old=$(machine)
chosen=$(machine)
witness=$(machine)
docker start "$old" "$chosen" "$witness" >/dev/null
old_ip=$(address "$old")
chosen_ip=$(address "$chosen")
witness_ip=$(address "$witness")
# As duas cópias têm a mesma tarefa. O marcador sobrevive ao reinício.
probe "$old" seed
probe "$chosen" seed
# Ordem dos contadores: escrita, armazenamento, fila, pagamento, e-mail,
# pedidos de origem inesperada, efeitos únicos.
empty='0 0 0 0 0 0 0'
blocked "$held"

docker network connect "$held" "$old"
docker network disconnect "$live" "$old"
docker restart -t 2 "$old" >/dev/null
old_ip=$(address "$old")
blocked ''
verified "$held"
echo 'I4 · Origem ainda ligada à rede ativa ou sem prova de isolamento. Zero gravações ou envios.'

# A máquina voltou e tenta executar o trabalho que tinha antes da interrupção.
# Os dois processos são idênticos e desconhecem qual lado deve vencer.
test "$(probe "$witness" write "$old_ip")" = '1 1'
test "$(probe "$old" write "$chosen_ip")" = '1 1'
test "$(probe "$old" work "$witness_ip")" = '8 8 1'
test "$(probe "$old" counts "$witness_ip")" = "$empty"
test "$(probe "$witness" counts "$chosen_ip")" = "$empty"
echo 'I4 · Origem anterior. Escrita bloqueada nas duas direções, oito acessos recusados e uma tarefa pendente.'

resume "$held"
test "$(probe "$chosen" counts "$witness_ip")" = '1 0 0 0 0 0 1'
test "$(probe "$witness" counts "$chosen_ip")" = '0 2 2 2 2 0 4'
test "$(probe "$old" counts "$witness_ip")" = "$empty"
echo 'I4 · Destino. Uma gravação, dois acessos por serviço, um efeito por serviço e zero origens inesperadas.'
