# Conferir uma venda direta

A Aurora vende uma camisa por R$ 100. Durante a confirmação, a resposta some. A cliente abre outra aba. Ela precisa reencontrar o mesmo pedido e a loja precisa saber se já pode entregar uma peça. Uma segunda solicitação de R$ 100 pode ser a repetição da primeira ou um recebimento a mais. Quem distingue os dois casos é a identidade do movimento no provedor.

O laboratório usa dados fictícios, reais brasileiros e um [simulador local](../api/src/marketplace/modules/payments/infrastructure/simulator.py). Não há tráfego para um provedor, link de cobrança externo, cartão ou transferência real. A compra de teste da etapa 02 conserva seu [histórico próprio](compra.md).

## Quem pode conferir

Em desenvolvimento, use as [contas das duas lojas](catalogo.md#duas-editoras-duas-lojas). Lia compra na Aurora e na Maré. Ela também opera o comercial da Aurora. Rita opera o comercial da Maré. O acesso a um pedido depende da loja, da sessão e do papel no instante da consulta. Um número de pedido ou de ajuste sozinho não autoriza acesso.

O checkout confirma a intenção do [carrinho](carrinho.md) em `POST /api/orders`. O registro da venda, a reserva, a obrigação financeira, a tentativa e a tarefa de saída ficam na mesma transação. Consultar `GET /api/orders` ou `GET /api/orders/{order_id}` não dispara nenhuma cobrança.

Uma ação consciente em `POST /api/orders/{order_id}/events` aciona o simulador em outra transação. O corpo combina `action` com `adjustment_id`, que fica nulo nas ações sobre a cobrança. A API exige a sessão da loja, a origem, a prova contra requisições forjadas e uma chave de operação nas escritas. Não compartilhe esses valores.

| Ação | Resultado que se pode conferir |
| --- | --- |
| `issue` | A tentativa passa de `queued` para `pending` |
| `timeout` em vez de `issue` | A resposta se perde. A tentativa continua em `uncertain` |
| `reconcile` após o timeout | A mesma tentativa volta a `pending`. O valor recebido continua em zero |
| `capture` | O recebimento entra uma vez. A entrega depende da [reserva da loja](estoque.md) |
| `expire` sem captura | A tentativa expira e libera a reserva. A expiração posterior ao recebimento não o apaga |
| `excess` após a captura | Um segundo movimento entra no extrato. O excedente gera pendência e ajuste próprio |
| `dispute` e `release_dispute` | A contestação bloqueia o saldo em disputa até a liberação |

## Repetição e excedente

O [caso B1](../api/tests/test_payments_postgres.py) usa duas conexões concorrentes para abrir uma única obrigação de R$ 100. Uma tentativa identifica uma emissão. A chave HTTP identifica a operação de quem usa a API. Uma nova chave para a mesma intenção aberta recupera a tentativa já existente. Os eventos do simulador têm assinatura, ambiente, conta e identificador próprios. Reentregar o mesmo movimento com outro identificador de evento também mantém o total.

Na segunda prova, duas capturas distintas para aquela compra somam R$ 200 recebidos. Há uma única compra de R$ 100, uma devolução devida de R$ 100 e uma única parcela comercial. A equipe financeira confere a conta e os dois movimentos, acompanha o ajuste por excesso e concilia a devolução. A segunda captura não dá direito a produzir outra peça.

A partir de [0041](../api/migrations/versions/0041_movement_identity.py), o banco compara o identificador e o valor quando chega outro aviso de uma captura, excesso, contestação ou liberação da mesma tentativa. A mesma movimentação pode chegar duas vezes. Um valor diferente exige conferência e retorna conflito antes de gravar o aviso. Reproduza uma contestação seguida de liberação e abatimento na [prova de repasse](../api/tests/test_dispute_postgres.py). A alteração preserva o histórico. Se um pedido já apresentar `movement_mismatch`, mantenha o repasse bloqueado até reconciliar os registros.

## Cancelamento e abatimento

A equipe comercial solicita o ajuste em `POST /api/orders/{order_id}/adjustments` e acompanha o protocolo no histórico. O cancelamento informa a linha e a quantidade. Um abatimento não retira peças. A alteração da quantidade e o compromisso de devolução têm a mesma unidade de trabalho. Uma recusa do provedor encerra a tentativa financeira e conserva a obrigação.

| Situação em uma compra de R$ 100 | Recebido | A devolver | Já devolvido | Disponível para outros ajustes |
| --- | ---: | ---: | ---: | ---: |
| Pedido pago | R$ 100 | R$ 0 | R$ 0 | R$ 100 |
| Peça de R$ 70 cancelada | R$ 100 | R$ 70 | R$ 0 | R$ 30 |
| Tentativa recusada por `fail_refund` | R$ 100 | R$ 70 | R$ 0 | R$ 30 |
| Retomada por `retry` do mesmo ajuste | R$ 100 | R$ 70 | R$ 0 | R$ 30 |
| Devolução confirmada por `refund` | R$ 100 | R$ 0 | R$ 70 | R$ 30 |

Em D4, se a resposta `202` se perder, consulte o pedido e localize o identificador em `payment.adjustments`. Confira motivo, linha, valor e tentativa. Se a devolução ficar em `uncertain` por `refund_timeout`, use `reconcile` com o identificador desse ajuste. Até a confirmação, o montante continua comprometido e a retomada por nova tentativa fica bloqueada.

A [regra de comissão](../api/src/marketplace/modules/payments/domain/ledger.py) usa 5% do total recebido elegível da venda, incluindo o frete cobrado, após devoluções e sem o excesso. O percentual é uma escolha do laboratório. O cálculo usa centavos inteiros e arredondamento comercial da comissão acumulada ao centavo mais próximo, com meio centavo arredondado para cima. Para R$ 30 líquidos, a comissão é R$ 1,50 e a parcela da loja é R$ 28,50. Um reembolso no dia seguinte reverte a diferença entre a comissão anterior e a recalculada.

## Suspensão e captura fora de prazo

A [suspensão D2](suspensao.md#d2--cobrança-de-pedido-anterior) retém as tarefas na mesma transação que desativa a loja. Em suspensão comercial, uma emissão anterior permanece retida para conferência. Em incidente de segurança, o estado `expiring` indica uma solicitação de expiração ainda sem confirmação. O operador deve consultar o estado efetivo antes de liberar a reserva ou admitir uma nova venda.

Reproduza com `./dev integration`. Os testes alteram o host em uma transação descartada ao final. Conferem a fila antes da emissão, a tentativa já emitida e os dois motivos de suspensão. Outro teste usa `grade_worker` por referência da loja e do pedido para conciliar sem a sessão da vitrine. Esse papel pode registrar um recebimento comunicado pelo simulador. Ele não pode iniciar uma nova cobrança.

A tentativa guarda a hora do primeiro envio em `charge_sent_at`, inclusive se a resposta se perder (`timeout`). A expiração preserva essa informação. Se a tarefa expirou na fila ou a suspensão impediu o envio, o simulador recusa uma captura posterior e mantém zerados o recebimento e a devolução.

Quando houve envio, uma captura confirmada após a perda da reserva ou durante o bloqueio registra o recebimento e abre o ajuste `undeliverable`. A venda segue em `resolution` para impedir a liberação indevida. Se o aviso de expiração chegar depois, a captura continua registrada. Reabilitar a vitrine não reativa automaticamente pagamentos interrompidos.

## Fechamento do dia

Depois de `./dev up`, execute os comandos na raiz do projeto. Sem a data, o relatório considera hoje em UTC. Substitua a data do exemplo pelo dia da venda. Uma loja sem movimentos retorna totais zerados.

```sh
./dev reconcile aurora.localhost
./dev reconcile mare.localhost 2026-12-22
```

O [comando de leitura](../api/scripts/reconcile.py) roda no contêiner do trabalhador em uma transação somente leitura. Confira primeiro a loja, o dia e a moeda. Compare os recebimentos, as devoluções, a comissão e a parcela devida à confecção. Cada pendência identifica o pedido, o motivo e a equipe responsável. Guarde o relatório em local restrito. Um saldo diário correto pode esconder dois movimentos divergentes de um centavo que se compensam.

A [conciliação](../api/src/marketplace/modules/payments/domain/settlement.py) compara as referências dos movimentos do livro com os avisos assinados do simulador, deduplica as entregas e confere o repasse por pedido antes de agregar. A parcela simulada do provedor é calculada a partir desses avisos. Diferenças de referência, valor, recebimento sem pedido ou repasse ausente exigem análise financeira. Um aviso de devolução com resposta perdida pode aparecer antes da baixa no livro. Localize o ajuste original, reconcilie a tentativa incerta e consulte novamente o relatório. O comando de leitura não altera o saldo nem reenvia pagamentos.

### Devolução na virada do dia UTC

A [regra do fechamento](../api/migrations/versions/0037_refund_day.py) compara as fontes até o fim do dia consultado. Enquanto só existir o aviso de resposta perdida, a divergência continua visível. Quando chega a primeira confirmação válida do mesmo movimento por `refund` ou `reconcile`, o relatório considera a data dessa confirmação. Reenvios posteriores preservam a data. A consulta do dia anterior mantém o alerta que existia naquele corte.

O [teste com PostgreSQL](../api/tests/test_daily_reconciliation_postgres.py) registra uma compra de R$ 100,00 e perde a resposta sobre uma devolução de R$ 33,33 no último segundo do ano UTC. Naquele fechamento, há um recebimento de R$ 100,00, comissão de R$ 5,00 e uma divergência pendente. A confirmação chega à meia-noite UTC, ainda no mesmo dia local de São Paulo. O novo fechamento registra R$ 33,33 devolvidos, comissão de −R$ 1,67 e variação de −R$ 31,66 na parcela da loja. A comissão acumulada passa a R$ 3,33 e a parcela da loja a R$ 63,34. O reenvio no terceiro dia não cria movimento.

Consulte os dois dias e o protocolo do ajuste antes de decidir se existe uma pendência atual. A parcela calculada pelo comando é uma projeção a partir do simulador. Confira os repasses efetivamente confirmados e as reversões no [extrato de repasses](repasses.md#conferir-o-extrato).

## Controles e limites

- `./dev test api` verifica centavos, rateio, recusa de assinaturas inválidas e diferenças no fechamento. `./dev integration` cobre [concorrência, revogação de acesso e isolamento](../api/tests/test_payments_postgres.py) com PostgreSQL.
- `./dev restore-test` compara contas, obrigações, tentativas, ajustes, fila, eventos e movimentos antes e depois da recuperação. A Maré conserva um abatimento de R$ 30 com resultado incerto e o mesmo protocolo. Conferir o extrato do provedor antes de retomar qualquer tarefa.
- A [migração 0021](../api/migrations/versions/0021_payments.py) impõe isolamento por loja e não permite acesso direto de aplicação ou trabalhador às relações financeiras. Só o provisionamento de desenvolvimento e teste concede as funções do simulador. Para recuar uma versão, suspenda as novas escritas, preserve o livro e o histórico das tentativas e corrija por migração posterior.
- A assinatura local usa uma chave efêmera no próprio processo. A entrega ao simulador é comandada pela pessoa no laboratório. Ainda faltam homologação com um provedor externo, verificação independente de extratos e repasses reais, canal de avisos externo e validação operacional antes de movimentar dinheiro.
