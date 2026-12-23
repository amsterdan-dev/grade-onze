# T11 · Reversão após a primeira escrita

A versão B grava uma compra de R$ 149,90, reserva a camisa e registra a cobrança na fila de saída. A API cai antes de enviar essa cobrança. O banco ainda contém o pedido da cliente. Restaurar a cópia anterior apagaria a compra e repetir o checkout poderia gerar outra cobrança.

Antes de reabrir, a equipe precisa demonstrar que a versão escolhida entende o pedido, a tarefa e o próximo estado do pagamento. A verificação de prontidão da API, sozinha, confirma apenas que o processo consegue consultar o banco.

## Ensaio local

Use Docker e um clone com o histórico até a entrega 02. Execute `./dev rollback-test`. Se a rede local precisar de uma faixa específica, use `TEST_SUBNET` com uma sub-rede privada livre como no ensaio de integração.

O [roteiro](../scripts/recovery/rollback.sh) cria um projeto Compose descartável. As credenciais são aleatórias e locais. A rede de execução é interna e não publica portas. A preparação das imagens pode precisar de acesso aos registros de dependências. O simulador de pagamentos funciona no próprio processo da API. O roteiro exclui o projeto ao sair.

| Processo | Evidência exigida |
| --- | --- |
| A, revisão `4ee31c9` da entrega 06 | O histórico inicia vazio com o esquema `0034_case_payments` |
| B, código em ensaio | A migração chega a `0041_movement_identity`. A compra e a tentativa ficam gravadas antes da interrupção forçada |
| Após a falha | Apenas o banco continua ativo. Há um pedido, uma tentativa, uma mensagem `queued` em `payment_outbox` e nenhuma captura |
| Versão incompatível, revisão `aa980bd` | O contrato da imagem não possui as operações de pedido. O teste recusa a imagem antes de entregar rede, credenciais do banco ou tráfego. A cobrança permanece intacta |
| A sobre uma cópia do banco de B | A API consulta a compra, processa a emissão pelo simulador e confirma a captura original. O banco de referência continua com a mesma tarefa pendente |
| A no banco de referência do ensaio | A decisão do operador simulado permite reativar a imagem conferida. A API reproduz a transição e o esquema continua na revisão de B |

A [sonda HTTP](../scripts/recovery/order.py) autentica a conta de demonstração, confere a compra e usa o evento `issue` da própria tentativa para simular o envio da cobrança. Repete tanto a emissão quanto a captura com a mesma chave HTTP. Depois entrega um segundo aviso de captura com outra chave para o mesmo movimento do provedor. O banco deve mostrar uma emissão, dois avisos de captura e um único movimento de R$ 149,90. A mensagem fica `closed`, a reserva fica `committed` e o saldo se divide em R$ 7,50 de comissão e R$ 142,40 para a loja.

A checagem compara a identidade da compra, as condições gravadas, a tentativa e o instante de criação da tarefa antes e depois de cada mudança. O teste falha se o histórico, o saldo, a contagem de efeitos ou a imagem em execução divergirem. Os registros não incluem sessões, credenciais ou o conteúdo do pedido.

## Correção pelo fluxo protegido

Se a versão anterior falhar no contrato, na leitura, na próxima alteração ou no consumo da mensagem, mantenha o tráfego e os consumidores suspensos. Preserve os dados de B. Prepare uma correção por PR e confira os nove checks e o CD do squash. A execução local sem argumento exercita o código em imagens de desenvolvimento. A confirmação operacional usa os artefatos assinados.

A pessoa responsável pela entrega usa o ambiente de verificação do GitHub, com Git, Bash, gh autenticado para leitura, jq, Docker e Buildx. Use o checkout limpo da ponta protegida conferida. Baixe os artefatos `release-<SHA>-<tentativa>` das duas execuções para diretórios temporários fora do Git. Use a etapa Verify de cada execução para obter a soma de manifesto em canal independente. As variáveis abaixo são nomes de diretórios e hashes públicos de artefatos.

| Variável | Conteúdo |
| --- | --- |
| `RELEASE_CURRENT` | Diretório do último manifesto publicado e verificado, incluindo `checksums`, `schema` e os dois arquivos `.digest` |
| `RELEASE_PREVIOUS` | Diretório do conjunto da revisão `4ee31c9` |
| `APPROVED_A` | SHA-256 do manifesto autorizado atual |
| `APPROVED_B` | SHA-256 do manifesto anterior verificado |

Uma alteração só de documentação pode deixar a ponta da main à frente da última publicação. Nesse caso, mantenha o checkout na ponta. O [classificador](../scripts/ci-scope.bash) confere cada commit desde a publicação. Todos precisam formar uma cadeia linear de alterações documentais aceitas pela CI. Uma mudança de código seguida de reversão também bloqueia o ensaio. Se faltar histórico, obtenha o histórico completo antes de repetir.

O [verificador de pares](../scripts/recovery/pair.sh) chama de A o manifesto autorizado e de B o que será rejeitado na troca. Na simulação cronológica T11, a aplicação A é a anterior e B é a candidata. Repita os comandos já com as quatro variáveis exportadas.

```sh
sh scripts/recovery/pair.sh "$RELEASE_CURRENT" "$RELEASE_PREVIOUS"
./dev rollback-test "$(git rev-parse HEAD)"
```

O primeiro comando verifica as duas execuções da main, os dois contratos, o trabalhador e as quatro atestações, confronta os digests com os IDs de configuração, recusa a mistura e a troca do manifesto e só então executa o par atual em redes isoladas. O segundo repete as verificações de identidade e usa os digests de API das duas versões no exercício T11. A API antiga incompatível é reconstruída apenas para a contraprova sem rede. Uma etiqueta efêmera identifica cada imagem assinada no Compose. O roteiro compara o ID do contêiner em execução com o ID local do digest verificado.

O verificador exige o mesmo HEAD limpo e a mesma ponta remota antes e depois de conferir os artefatos. Cada atestação, contrato e imagem continua vinculada ao SHA da respectiva publicação. Registre o SHA da ponta e o da imagem usada no ensaio. Se a main avançar, recomece pela escolha dos manifestos.

O ensaio integrado exige uma revisão posterior à base e o SHA completo do HEAD limpo. Verifica a correção em cópia independente antes de tentar a reversão compatível e conserva a tarefa do banco de referência até que a cópia prove o efeito esperado. A decisão e os provedores continuam simulados. A aprovação humana para operar em outro ambiente permanece separada.
