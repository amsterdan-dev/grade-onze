# Da revisão da camisa ao extrato da loja

Lia quer duas camisas azuis M. A de Ana leva o número 10 e a de Bia, o 12. A loja precisa reconhecer qual saiu do pedido mesmo que a outra tenha o mesmo código, tamanho e preço.

Use o [ambiente de desenvolvimento](desenvolvimento.md), as [contas fictícias](catalogo.md#duas-editoras-duas-lojas) e os produtos iniciais. A compra, o frete e o pagamento são simulados. A compra simplificada da [primeira vitrine](compra.md) mantém seus recibos separados.

## Concluir uma compra em cada loja

1. Abra a [Aurora](http://aurora.localhost:5173/loja) com Lia. Confira o endereço ao entrar. Use o [guia da vitrine](vitrine.md) e monte o [carrinho com duas estampas](carrinho.md). Com cupom e entrega o total inicial é R$ 284,82.
2. Selecione **Revisar pedido**. Compare o código, a cor, a grade e as duas estampas. Escolha **Centro** ou **Litoral** para a simulação de entrega. Na retirada, a loja dispensa o destino. Se o cupom vencer ou a oferta mudar antes da confirmação, volte ao carrinho e confira o novo valor.
3. Selecione **Confirmar pedido**. Confira o número, o valor e a reserva. A reserva vale por 15 minutos. O recibo já existe e o pagamento ainda está em aberto.
4. Selecione **Emitir cobrança de teste** e **Simular pagamento**. Em **Meus pedidos**, abra o mesmo número. O extrato deve mostrar o pagamento confirmado e o [estoque comprometido](estoque.md).
5. Em outra aba, abra a [Maré](http://mare.localhost:5173/loja) e entre com Lia. Use uma única camisa azul M, retirada e nenhum cupom. O preço inicial é R$ 159,90. Escolha **Simular falha na resposta** em vez de emitir normalmente. Use **Conciliar cobrança** antes de **Simular pagamento**. Confira que o número e o histórico pertencem à Maré.
6. Consulte **Vendas da loja** como Lia na Aurora e como Rita na Maré. O histórico comercial exige papel de edição na loja atual. Volte a **Meus pedidos** para ver apenas as próprias compras.

## Quando a resposta se perde

| Situação | Como agir | O que conferir |
| --- | --- | --- |
| A confirmação não devolveu o número | Selecione **Consultar pedido** na mesma loja | O número aparece em **Meus pedidos**. Se a consulta falhar, preserve a intenção e consulte de novo |
| Uma aba ainda mostrava o carrinho | Aguarde o resultado atual antes de rever as peças | Uma resposta antiga sem resultado perde a validade quando outra consulta identifica o pedido |
| O servidor ainda reconhece a intenção no carrinho | Use **Revisar carrinho** após confirmar a ausência no histórico | A pessoa precisa confirmar novamente as condições |
| A conexão voltou durante um ajuste | Selecione **Atualizar pedido** | Confira a linha, o valor e a situação do ajuste antes de uma nova ação |
| O simulador recusou a devolução | Confira a quantia ainda devida e use **Retomar estorno** | O ajuste mantém a identidade. A próxima tentativa fica vinculada a ele |
| O resultado do estorno é incerto | Use **Conciliar estorno** | O valor permanece comprometido até a resposta conclusiva |

O navegador guarda apenas a intenção opaca da confirmação pendente na origem da loja. A sessão e o servidor controlam a leitura. Ao perder o armazenamento, consulte o histórico autenticado da mesma conta. Evite compartilhar um comprovante com dados pessoais. A reconexão não autoriza escritas.

## Cancelar uma peça

Na Aurora, abra a venda paga como editora. Escolha a linha de Bia e confirme o cancelamento de uma unidade. Confira no extrato que a peça saiu e a de Ana continua. Selecione **Simular recusa** e depois **Retomar estorno**. Confira que a quantidade não voltou ao pedido e confirme a devolução no simulador. Um **Abatimento** reduz o valor sem cancelar peça alguma. Repita o fechamento com `./dev reconcile aurora.localhost` ou `dev.cmd reconcile aurora.localhost`. O [roteiro financeiro](financeiro.md) explica centavos, comissão, excedente, contestação e a data UTC opcional.

Na venda direta, o valor a devolver é o menor entre o líquido das unidades escolhidas e o saldo disponível do pedido. Uma retirada de R$ 100,00 com abatimento de R$ 30,00 deixa R$ 70,00 para o cancelamento, mesmo se o abatimento ainda aguarda confirmação. Se houver [frete a devolver](repasses.md#devolver-o-frete-depois-de-cancelar-todas-as-peças), confira o saldo depois de retirar a última peça.

Um cupom ou abatimento pode cobrir a unidade inteira. Nesse caso, confirme **R$ 0,00** apenas para retirar a peça e confira **Unidades canceladas** no pedido. Os ajustes anteriores permanecem no extrato. A operação não cria estorno de zero centavos. Enquanto houver contestação ou excedente em aberto, resolva a pendência antes de cancelar.

## O que atravessa cada fronteira

- A vitrine pública vem do servidor. O navegador carrega a conta e os dados privados após a hidratação. A rota `/loja` separa revisão, pedidos e vendas. A [integração web](../web/src/features/orders/api/orders.ts) usa o cliente do OpenAPI e desliga o reenvio automático. A loja, o acesso e o histórico atual delimitam a consulta.
- Na [aplicação comercial](../api/src/marketplace/modules/commerce/application/orders.py), a chave de operação reconhece uma repetição. A intenção identifica a compra mesmo com chaves diferentes em duas abas. O servidor trava o carrinho antes de procurar uma venda vencedora e exige as mesmas condições. Um conflito retorna 409. O desconto é rateado em centavos por linha.
- A [integração](../api/src/marketplace/integrations/orders.py) reúne as portas de carrinho, venda, estoque e pagamento em uma transação. O simulador recebe uma ação posterior. A consulta ao histórico não autoriza um recebimento. A [API de pedidos](../api/src/marketplace/modules/commerce/presentation/orders.py) separa consulta, confirmação, evento e solicitação de ajuste. Para cancelar uma unidade, envie em `amount_cents` o valor exato de `next_return_cents`. Zero indica uma unidade já coberta e `null` indica que não há proposta de cancelamento. Uma resposta 202 confirma o registro do ajuste comercial. Consulte o extrato para saber se o dinheiro foi devolvido no simulador.

## Provas e recuperação

Use `./dev unit`, `./dev integration` e `./dev ui-check`. As [provas de limites](../api/tests/test_checkout_limits_postgres.py) cobrem competição por uma linha, alteração do total e obrigação após recusa. As [provas de navegador](../web/e2e/orders.spec.ts) interrompem respostas, alternam abas e controlam a rede. Rode [T10](desenvolvimento.md#ensaio-t10) após registrar a revisão local. Na troca de branches, confira o mesmo número e os valores do pedido.

Em divergência de saldo, interrompa as escritas afetadas, preserve os registros e a revisão do banco, identifique a loja, o pedido e o ajuste. Confira a [conciliação diária](financeiro.md#fechamento-do-dia) e ensaie `./dev restore-test` em isolamento. Reabrir exige conferir pedidos, reservas e movimentos. Veja as decisões de [compatibilidade e retorno](decisoes.md#adr-036--confirmação-da-venda-direta).

Na prova de recuo de 22/12/2026, Codex preparou 0019 com a API 0.14.0 e avançou para 0023 com a 0.15.0. Uma confirmação da Aurora deixou um pedido, uma tarefa de cobrança na fila e nenhum recebimento. Sobre o banco novo, o código 0.14.0 leu a vitrine e o perfil autenticado. A rota de pedidos respondeu 404. Após novo provisionamento da 0.15.0, a tarefa continuava única. A emissão e o pagamento no simulador consumiram a pendência e registraram um único recebimento. O ensaio usou o código anterior com o mesmo lockfile Python e o PostgreSQL descartável. Não houve alteração no banco de desenvolvimento.

Ao abrir **Vendas da loja** a partir do recibo, a rota conserva a tela atual até concluir a navegação. O primeiro ensaio montava o carrinho por um instante e disparava outra consulta. Esse acesso também atualizava a sessão. A [prova de duas abas](../api/tests/test_direct_orders_postgres.py) pausa o histórico antes da atualização da sessão, conclui a consulta da outra aba e só então libera a primeira. A lista deve aparecer sem reenviar nenhum comando.
