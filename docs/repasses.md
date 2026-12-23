# Repasses e contestações

O extrato da loja responde a duas perguntas. Quanto a loja tem a receber pelas vendas entregues? Quanto o simulador já registrou como transferido? A resposta pode mudar depois do primeiro repasse, por exemplo quando a cliente recebe um abatimento por uma peça que faltou.

Este é um **laboratório sem movimentação real**. O saldo de vendas vem do [livro financeiro](financeiro.md). Os repasses e reversões exigem decisões explícitas, registradas em um livro separado. A loja não precisa abrir conta em serviço de pagamento.

## Conferir o extrato

1. Suba o ambiente com `./dev up`. Abra [Repasses da Aurora](http://aurora.localhost:5173/repasses) e entre como Lia com a senha do ensaio. A mesma pessoa na Maré não recebeu a função financeira.
2. Faça uma compra na loja, emita a cobrança e simule o pagamento. Na área de repasses, abra a compra em **Extrato por pedido**. Há um recebimento e uma parcela da loja. Essa parcela permanece retida enquanto faltar a confirmação da entrega de alguma unidade.
3. Confira a entrega ou a retirada. Clique em **Atualizar** e compare a identificação do pedido, o recebimento, a comissão e o valor liberado. Selecione **Confirmar repasse** e depois **Confirmar simulação**. Confira o movimento, sua referência e o operador.
4. Conceda um abatimento à cliente no atendimento e confirme a devolução. A comissão é recalculada e aparece uma reversão pela diferença. Confira o valor e só então confirme o movimento.
5. Se uma resposta se perder, consulte o extrato antes de repetir a decisão. Uma falha de conexão não prova que a operação foi rejeitada. A página mantém a referência da última tentativa incerta na sessão da tela enquanto o pedido, a ação, o valor e a revisão permanecem os mesmos. Reconectar não envia o comando.

No painel, **Liberado para repasse agora** acompanha o valor disponível. O quadro mostra os saldos de todos os pedidos pagos, inclusive os de time e os que aguardam uma decisão de dias anteriores. O quadro **Movimentos** mostra apenas variações na data escolhida, em UTC. Mudar a data não altera a autorização atual. O gráfico tem uma tabela com os mesmos valores. Abra a linha com Enter e siga com Tab até as decisões. O valor retido não é apresentado como confirmado.

## Conferir cada centavo

A taxa fictícia da plataforma é de 5% sobre o principal líquido confirmado. A comissão acumulada é arredondada ao centavo mais próximo, com meio centavo para cima. A diferença entre dois saldos acumulados determina a comissão do dia. Um recebimento excedente não aumenta a base comercial. A [regra em Python](../api/src/marketplace/modules/payments/domain/payouts.py) mantém todos os valores em centavos inteiros.

Exemplo com uma compra de R$ 100,00 e abatimento de R$ 30,00. Cada linha mostra a posição após o fato.

| Fato | Comissão | Parcela da loja | Repassado líquido | Decisão |
| --- | ---: | ---: | ---: | --- |
| Pagamento | R$ 5,00 | R$ 95,00 | R$ 0,00 | Aguardar entrega |
| Entrega completa | R$ 5,00 | R$ 95,00 | R$ 0,00 | Repassar R$ 95,00 |
| Repasse confirmado | R$ 5,00 | R$ 95,00 | R$ 95,00 | Conferido |
| Abatimento pendente | R$ 5,00 | R$ 95,00 | R$ 95,00 | Aguardar a conciliação |
| Abatimento confirmado | R$ 3,50 | R$ 66,50 | R$ 95,00 | Reverter R$ 28,50 |
| Reversão confirmada | R$ 3,50 | R$ 66,50 | R$ 66,50 | Conferido |

Se o abatimento e a reversão acontecerem no dia seguinte à venda, o segundo dia mostra devolução de R$ 30,00, comissão líquida de −R$ 1,50 e repasse líquido de −R$ 28,50. Em uma devolução de R$ 33,33 sobre os mesmos R$ 100,00, a redução da comissão é de R$ 1,67. A reversão da parcela da loja é de R$ 31,66.

## Devolver o frete depois de cancelar todas as peças

O cancelamento da venda direta devolve o valor líquido das unidades selecionadas, depois do rateio de eventual cupom. O frete é separado. Enquanto restar uma peça, a entrega continua por conferir. Se a última peça for cancelada, não há mais remessa a entregar. O saldo continua retido e o pedido fica sem confirmação de entrega.

Considere uma venda de R$ 100,00 em mercadorias e R$ 15,00 de frete. Depois de devolver os R$ 100,00 das peças, o extrato mostra **Frete a devolver**. O valor da cliente é R$ 15,00, incluindo a comissão reversível. A parcela retida da loja é R$ 14,25. Se houve um abatimento anterior de R$ 4,00, restam R$ 11,00 para a cliente e R$ 10,45 retidos da loja. A retirada sem frete não gera essa pendência.

1. Abra a composição da compra e confira o protocolo dos cancelamentos e abatimentos. O valor sugerido para o frete considera o total original, o valor das linhas e o saldo ainda disponível. Não aplique a tarifa de entrega de uma venda nova.
2. Na área de vendas ou no atendimento autorizado, selecione **Abatimento** na mesma compra e informe apenas o valor remanescente. A nova referência não cancela mais peças. Confira o histórico antes de confirmar a devolução no simulador.
3. Com a devolução já solicitada, acompanhe o protocolo original. Se a tentativa falhar, retome essa obrigação. Quando o saldo chegar a zero, confira que não houve repasse nem entrega fictícia.

No contrato, `shipping_refund_cents` vale `null` para vendas de time ou quando ainda há alguma unidade a entregar. Após o cancelamento integral, zero indica que não há valor livre para outro abatimento de frete. Um valor positivo gera o aviso `shipping_refund`. Os compromissos já assumidos seguem em `pending_cents` até a baixa.

## Resolver uma contestação

O simulador admite uma contestação integral do principal líquido por tentativa de cobrança, com liberação pelo mesmo valor. A abertura bloqueia nova devolução voluntária sobre o montante comprometido. Se a loja já recebeu o repasse, confira a necessidade de reversão. Se a disputa terminar sem débito definitivo à cliente, a loja volta a poder receber o saldo elegível.

| Sinal na compra | Ação da equipe financeira |
| --- | --- |
| Conferir aviso do simulador | Localizar a referência no livro e nos avisos. Se uma devolução perdeu a resposta, conciliar a tentativa original |
| Devolução pendente ou excedente | Resolver a obrigação identificada no pedido. Não enviar outro ajuste para cobrir a mesma devolução |
| Em contestação | Conferir resolução do provedor e eventual sobreposição com estorno. Preservar o valor comprometido enquanto existir dúvida |
| Aguardando entrega | Conferir as unidades no pedido e os comprovantes. Uma entrega parcial mantém a parcela retida |
| A repassar ou reversão necessária | Comparar a parcela com as transferências do pedido e registrar apenas a diferença |

Em caso de sobreposição, os repasses e reversões ficam retidos até resolver as devoluções e diferenças de referência. O simulador não decide uma perda definitiva da contestação, não envia documentos ao adquirente e não importa um extrato bancário independente. A homologação com provedor, os critérios de liberação e a política de perdas precisam ser validados antes de um piloto financeiro.

## Fronteira de acesso e consistência

A sessão e o host resolvem a loja. A [migração 0032](../api/migrations/versions/0032_settlements.py) exige a atribuição ativa em `settlement_operators`. A edição de catálogo, a administração de campanhas e a moderação não concedem acesso ao extrato. Para simular uma contestação a pessoa também precisa da autorização comercial do simulador de pagamentos. A titular acompanha sua compra no canal próprio. Uma loja suspensa continua fechada e o atendimento central conserva a autorização por compra.

- `GET /api/settlements?day=2026-12-22` lê a composição por pedido e o fechamento diário. A consulta usa a sessão da loja e `X-CSRF-Token`. Sem data, considera hoje em UTC.
- `POST /api/settlements/{order_id}/events` recebe `action`, `amount_cents` e `revision` da decisão oferecida pelo extrato. Exige também a origem da loja e uma `Idempotency-Key` UUID. As ações são `confirm`, `reverse`, `dispute` e `release_dispute`.
- A [integração](../api/src/marketplace/integrations/settlements.py) revalida o papel antes de devolver um recibo. O banco serializa a referência da intenção, bloqueia a campanha quando há adesão e bloqueia a obrigação de pagamento. A entrega usa a mesma trava. Mudanças no valor, na revisão ou na compra para a mesma chave retornam conflito. Duas chaves não podem transferir o mesmo saldo.
- A transação registra pedido, ator, instante, valor, ação, revisão e referência. Nos eventos de contestação grava também o aviso do simulador e o efeito financeiro. Uma falha desfaz o conjunto. O aplicativo não tem acesso direto às tabelas. O histórico é protegido por políticas de linha por loja.

## Provas e recuperação

`./dev test api` verifica [centavos, disputas e virada do dia](../api/src/marketplace/modules/payments/tests/test_payouts.py). `./dev integration` cobre [repasse concorrente, revogação, contestação e reversão](../api/tests/test_settlements_postgres.py). O [percurso de navegador](../web/e2e/settlements.spec.ts) cria uma compra, confirma a retirada, abre o extrato pelo teclado e confere que a reconexão não repete uma decisão.

Após restaurar, confira os vínculos de operadores, os pedidos e o histórico de repasses. Compare os comprovantes de entrega e as referências de cada confirmação e reversão com o que ocorreu na janela perdida. Use `./dev reconcile aurora.localhost` como segunda leitura dos avisos e pagamentos. Esse comando estima o repasse do provedor local. Para conferir o que de fato foi registrado no simulador de transferência, abra o extrato de repasses. Preserve a pendência se houver diferença de um centavo, aviso sem correspondência ou confirmação ausente.

## Duas abas consultando a mesma sessão

Uma leitura do extrato também atualiza a última atividade da sessão. No ensaio com duas abas, uma delas recebeu 409 antes mesmo de consultar as vendas. Com `REPEATABLE READ`, a segunda transação ainda enxergava a versão antiga da sessão quando tentou atualizá-la.

O [adaptador](../api/src/marketplace/integrations/settlements.py) usa `READ COMMITTED`. A segunda leitura aguarda a atualização da sessão, confere acesso e consulta o extrato em uma única instrução. As projeções estáveis leem os movimentos da mesma visão do banco. Separar as consultas exigiria rever essa decisão. A [prova simultânea](../api/tests/test_settlements_postgres.py) sincroniza as duas chamadas na atualização de atividade e compara os relatórios. As escritas ainda exigem o bloqueio do pedido, a revisão atual e a referência da decisão.
