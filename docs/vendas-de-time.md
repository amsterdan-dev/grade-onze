# Vendas de time

Cada inscrição tem uma compra e uma pessoa pagadora. A proposta define o preço em centavos por grupo. Na campanha de camisas, uma atleta pode comprar a azul, a branca ou as duas. Na de kits, uma unidade inclui a camisa, o calção e as meias. A cor da goleira não abre outro grupo de cobrança.

## Conferir a adesão

1. Confira a proposta e a [atribuição do número](elenco.md). A compra exige a revisão atual da inscrição, o número ainda reservado e os preços de todos os grupos escolhidos.
2. Confirme uma vez. A identidade da venda vem da loja, da campanha e da inscrição. Outra aba recupera a mesma venda. A criação da venda, das linhas, da obrigação e da tarefa de cobrança usa uma transação.
3. Depois da confirmação, emita a cobrança no [simulador financeiro](financeiro.md) e registre a captura. Só entra na grade uma peça paga dentro do prazo e ainda devida. Cada linha identifica uma unidade. Avisos repetidos preservam a composição.
4. Se a emissão perdeu a resposta, concilie a tentativa original. No fechamento, a editora pode expirar as cobranças pendentes. Uma captura tardia de uma tentativa enviada abre uma devolução por impossibilidade de entrega. Ela não inclui peças na grade. Uma cobrança que expirou ainda na fila não admite captura.

O [adaptador](../api/src/marketplace/integrations/team_sales.py) usa a conexão e a trava da campanha. A [migração 0026](../api/migrations/versions/0026_team_sales.py) verifica o prazo no banco ao admitir a captura. Vendas diretas continuam sob a [regra da reserva de estoque](estoque.md). A campanha ainda depende de conferência da grade, aceite da arte, material e capacidade antes de autorizar produção.

## O efeito de devolver R$ 100

Considere quinze azuis e dez brancas pagas. Uma atleta comprou uma de cada, por R$ 100 a unidade. O mínimo é dez por cor e arte. Cada linha da tabela começa na mesma situação inicial.

| Decisão comercial | Azuis | Brancas | Líquido da atleta após o estorno | Mínimo |
| --- | ---: | ---: | ---: | --- |
| Cancelar a azul | 14 | 10 | R$ 100 | Atendido |
| Cancelar a branca | 15 | 9 | R$ 100 | Bloqueado |
| Conceder abatimento | 15 | 10 | R$ 100 | Atendido |

O [domínio da venda](../api/src/marketplace/modules/commerce/domain/team_sales.py) rejeita outra solicitação para retirar a mesma unidade. O cancelamento e a reserva financeira do valor são gravados juntos. Enquanto o dinheiro está pendente, a peça já saiu da composição. Uma falha do estorno mantém o valor comprometido. Retome pelo ajuste anterior e confira o recebimento. O aviso financeiro não altera a grade novamente.

## Quando a campanha conjunta falha

Se o prazo termina abaixo do mínimo, a editora inicia as devoluções conjuntas. Para cada venda, o [caso de uso](../api/src/marketplace/modules/commerce/application/team_sales.py) conserva os créditos comprometidos e distribui o saldo disponível entre as linhas restantes, na ordem dos grupos. Cada nova obrigação fica vinculada a uma linha e recebe uma referência estável derivada da compra e dessa unidade. Se um abatimento anterior já cobriu uma unidade por inteiro, o cancelamento conjunto registra a retirada sem emitir um estorno de zero centavos.

Por exemplo, em uma compra de R$ 200, a loja concedeu R$ 30 de abatimento e cancelou a branca de R$ 100. O banco recusou a tentativa de devolver os R$ 100. No fechamento, apenas R$ 70 ainda estão disponíveis para a azul. A loja deve retomar o ajuste de R$ 100 e acompanhar os outros dois até a confirmação. A repetição do fechamento não cria outra obrigação.

Uma contestação pendente bloqueia a compensação daquela compra. Após a solução da disputa, confira o extrato e reaplique o fechamento enquanto a campanha aguarda devoluções. Só encerre após conferir linhas, pendências e movimentos.

## Privacidade e recuperação

O extrato individual pertence à compradora e à editora autorizada da loja. A capitã acompanha o grupo. Na projeção que sustenta a grade, as linhas de colegas recebem identificadores opacos e os valores e identificadores financeiros ficam ocultos. Cada leitura privada revalida a permissão no financeiro.

Execute `./dev test api` para os [exemplos de domínio](../api/src/marketplace/modules/commerce/tests/test_team_sales.py) e `./dev integration` para as [provas com PostgreSQL](../api/tests/test_team_sales_postgres.py). O banco do ensaio usa identidades locais e pagamentos fictícios. O simulador não transfere dinheiro.

O comando `./dev restore-test` confere vínculos entre vendas, inscrições, números, recebimentos e estornos. Compara também o conteúdo das nove tabelas de campanha, elenco e venda antes e depois da restauração. Em um recuo de versão, suspenda as escritas, preserve o banco e mantenha o processamento afetado parado até conferir o histórico. Corrija por migração posterior ou restaure em ambiente isolado. O esquema não oferece downgrade destrutivo.

## Reabrir a revisão pelo teclado

Na conta da atleta, abra **Revisar pedido do time**, escolha **Voltar sem alterar** e pressione Enter assim que o foco retornar. Confira novamente o nome, as peças e o valor. Voltar deve manter a compra sem confirmação. Somente **Confirmar pedido do time** cria a venda.

O [teste de pagamento](../web/e2e/team-payment.spec.ts) verifica o retorno do foco e reabre o diálogo também no mesmo instante do fechamento, antes de o navegador entregar o evento `close`. A revisão de BIA deve permanecer visível com R$ 210,00. O teste continua pela emissão, perda da resposta, conciliação e estorno de uma das duas peças.
