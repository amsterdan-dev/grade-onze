# Conferir a entrega peça por peça

A goleira comprou um kit. A camisa verde e o meião chegaram, mas faltou o calção. A loja precisa conseguir provar o que despachou, separar a unidade que faltou e acompanhar a solução sem cobrar outra vez. O kit ocupa uma linha na venda e três posições na expedição.

No [ambiente local](desenvolvimento.md), entre na conta da loja e abra a expedição a partir do pedido ou da campanha. A compradora acompanha apenas as suas peças. Uma capitã sem compra própria não recebe o rastreio das colegas. A editora vê as compras da campanha e pode conferir ou despachar várias de uma vez. Use uma conta diferente em outro navegador para comparar a visão da compradora. A identificação da conta vem da sessão da loja.

## Do balcão à transportadora

1. Abra **Identificar peça**. Compare a peça em mãos com a linha, a estampa, o tamanho e o identificador da unidade. Para uma encomenda de time, confira também a [ordem da fábrica](bancada-web.md), a revisão de origem e a prova aprovada.
2. Selecione as peças efetivamente conferidas. Use **Conferir peças** e confira a relação inteira no diálogo. Uma peça ainda em produção ou suspensa fica indisponível para despacho. Na venda direta, o estoque precisa estar comprometido.
3. Obtenha o comprovante de entrega à transportadora ou o recibo assinado do balcão. Registre **Registrar despacho** ou **Registrar retirada** de acordo com a modalidade contratada. A campanha admite uma remessa conjunta ou retiradas individuais. O código externo deve ser único na loja, com 3 a 48 caracteres entre letras latinas sem acentos, números, pontos e hífens. Use o protocolo do documento. Não digite dados pessoais no código.
4. Em **Rastreio das peças**, use **Imprimir comprovante**. Guarde o documento externo e a via de conferência em local controlado, fora da instalação do banco. A via relaciona o protocolo, o identificador da remessa, a data e hora de São Paulo, o pedido e as peças. A via da editora também identifica a responsável. A impressão é monocromática e não depende de uma cor para indicar a operação.
5. No recebimento de uma remessa, selecione apenas as peças recebidas no mesmo pacote e use **Registrar recebimento**. Na retirada, o registro do recibo assinado já confirma o recebimento. Acompanhe as pendentes até que cada ocorrência seja resolvida.

Se a rede cair ou outra estação confirmar primeiro, pare o envio. Confira o protocolo externo e use **Atualizar rastreio**. Compare os identificadores das peças. Um recibo recuperado não autoriza um segundo envio. Toda ação exige confirmação explícita.

## Entrega incompleta, troca e devolução

| Situação | Operação | Efeito esperado |
| --- | --- | --- |
| O calção não veio | Selecione a peça em transporte e use **Informar peça ausente** | Duas de três peças recebidas. A pendência impede o encerramento. |
| O calção chegou depois | Antes de abrir uma reposição, confira a etiqueta e a remessa original. Selecione a peça ausente e use **Registrar recebimento** | A ausência e o recebimento permanecem no rastreio. Se era a última pendência, a equipe financeira pode conferir o [repasse](repasses.md). |
| A costura veio aberta | Use **Informar defeito** e informe o motivo | A peça fica em conferência até a devolução física. |
| O tamanho não serviu | Use **Solicitar devolução** e indique o tamanho desejado | A loja recebe a solicitação e orienta o retorno. |
| A peça voltou à loja | A editora inspeciona o item e usa **Conferir devolução** com o protocolo de retorno | O registro preserva o despacho anterior. O estorno, se devido, é uma operação financeira separada. |
| O extravio foi confirmado ou a peça devolvida será substituída | Use **Abrir reposição**, descreva o motivo e registre o custo em reais | A nova peça aponta para a anterior. A obrigação de entrega continua em aberto. |
| A loja aceita a troca de tamanho | Após a devolução conferida, use **Trocar tamanho**, escolha outra medida e registre o custo | A peça original permanece no histórico. A nova precisa de conferência antes de outra remessa. |

Se a loja já abriu reposição e a peça original chegou, avise a equipe e guarde o comprovante. O rastreio conserva a primeira peça como substituída. Confirmar o recebimento daquela unidade no lugar da reposição é bloqueado. Se duas pessoas tentarem resolver a mesma ausência ao mesmo tempo, use **Atualizar rastreio** para conferir a decisão registrada.

O custo é interno. A reposição preserva o lote, a prova e a compra original. Ela não gera cobrança, conversão de carrinho nem autorização de corte. A operação registra uma peça de assistência que precisa ser providenciada e conferida pela equipe antes do despacho. A equipe verifica disponibilidade e custo dessa peça separadamente. O simulador não contrata transportadora, não emite documento fiscal e não valida o conteúdo do recibo externo.

Uma unidade em transporte, recebida, em falta ou aguardando devolução bloqueia seu cancelamento comercial. Uma devolução inspecionada pode seguir para decisão financeira. Para cancelar um kit, todas as partes já entregues precisam voltar. O retorno de apenas um calção não libera também a camisa e o meião.

## Identidades e decisões concorrentes

O [contrato HTTP](../api/src/marketplace/modules/fulfillment/presentation/http.py) expõe `GET` e `POST /api/fulfillment/{kind}/{id}`. Use `order` com a venda direta ou `campaign` com a campanha. As duas operações exigem sessão e `X-CSRF-Token`. A escrita também exige origem válida, `Idempotency-Key`, revisão e identificadores exatos das peças. O [cliente gerado](../web/src/features/fulfillment/api/shipping.ts) usa a mesma origem e evita cache HTTP. A interface mantém a chave de uma resposta incerta em memória durante essa visita.

- Uma compra direta preserva a identidade de cada unidade pelo pedido, linha e posição na quantidade comprada. Em uma linha de duas camisas, cancelar a segunda e devolver a primeira depois deixa a segunda cancelada. A [migração 0031](../api/migrations/versions/0031_fulfillment.py) guarda as posições canceladas. Cancelamentos da versão anterior, sem posições físicas registradas, ocupam as últimas posições da linha.
- Na campanha, a identidade vem da peça produzida. A expedição usa a linha comercial da própria campanha, inclusive quando o kit tem componentes com tamanhos diferentes. A indicação de ordem emitida por si só não confirma a conclusão da peça.
- O [domínio](../api/src/marketplace/modules/fulfillment/domain/shipping.py) verifica a seleção como um conjunto. Uma peça duplicada, cancelada ou inelegível impede o movimento inteiro. A [aplicação](../api/src/marketplace/modules/fulfillment/application/service.py) procura o recibo anterior antes de avaliar uma nova revisão. Mesma chave e conteúdo diferente produzem conflito. O registro da remessa e das peças ocorre na mesma transação.
- O banco serializa a decisão com os pedidos de pagamento e o pedido direto ou a campanha. `fulfillment_shipped` conta as unidades comerciais que ainda impedem cancelar. `fulfillment_delivered` exige o recebimento de todos os componentes devidos. O financeiro continua responsável por conferir saldos, contestações e valores efetivamente devolvidos.

## Ensaio D8 e recuperação

Ensaie com uma compra fictícia. Guarde o comprovante de um despacho registrado depois do ponto de recuperação. Numa instalação recuperada e isolada, identifique a remessa pelo recibo, compare cada peça com a ordem impressa e com o histórico disponível. Se o banco ainda indicar que uma peça entregue aguarda envio, retenha a peça ou o lote afetado. Registre a divergência, a responsável e a decisão antes de retomar. Repita sem o comprovante de uma peça e mantenha a dúvida bloqueada. A comparação conjunta da instalação, do corte e da expedição pertence ao ensaio de recuperação da etapa 07.

- `./dev test api` e `./dev test web` verificam o [domínio](../api/src/marketplace/modules/fulfillment/tests/test_shipping.py) e as [ações da interface](../web/tests/fulfillment.test.ts).
- `./dev integration` exercita [duas estações, cancelamentos, vínculos da fábrica e trocas](../api/tests/test_fulfillment_postgres.py) no PostgreSQL descartável.
- `./dev ui-check` inclui a [jornada de entrega incompleta](../web/e2e/fulfillment.spec.ts). A prova confere os dados destinados à impressão. Antes da operação real, confira na impressora da loja a legibilidade do protocolo, das assinaturas e dos identificadores de todas as peças.
