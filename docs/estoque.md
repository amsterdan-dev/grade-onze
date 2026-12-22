# Reservar uma peça para venda direta

A estampa identifica o destino da camisa. O estoque, por sua vez, conta camisas da mesma loja, variante e tamanho. **ANA 10** e **BIA 12** podem ocupar duas linhas distintas do [carrinho](carrinho.md) e disputar as duas últimas camisas azuis M. A Maré pode continuar oferecendo a mesma cor e o mesmo tamanho quando a Aurora já esgotou sua grade.

O ensaio parte de 30 unidades por variante e tamanho disponível na loja. Não há reposição automática. A publicação e a disponibilidade da variante continuam sendo requisitos separados. Um saldo positivo não libera uma oferta retida pela plataforma.

## Conferir a contagem

Considere uma variante sem outros pedidos e um pedido com três unidades. Duas levam a mesma estampa e a terceira leva outra estampa.

| Momento | Unidades livres | Explicação |
| --- | ---: | --- |
| A cliente adiciona as peças | 30 | A escolha ainda não garante a disponibilidade |
| O pedido é aceito | 27 | As três unidades ficam reservadas por 15 minutos |
| O pagamento é capturado no prazo | 27 | A reserva se torna um compromisso de entrega. A captura conserva a contagem |
| A loja cancela uma das duas peças da primeira linha | 28 | Só a unidade cancelada volta ao saldo livre |
| O reembolso falha e a loja precisa retomá-lo | 28 | A pendência financeira preserva a decisão comercial |

Se o prazo vencer enquanto o pagamento ainda estiver pendente, o saldo volta a 30. O mesmo vale quando o simulador confirma a expiração da cobrança antes da captura. Uma captura posterior precisa de conciliação financeira. Ela não volta a tomar uma unidade que outra cliente já pode ter reservado.

O gatilho de captura também verifica a suspensão da loja. Se a entrega estiver impedida, a reserva é liberada e o pagamento requer resolução. Uma captura que já havia sido confirmada no prazo conserva o compromisso se chegar um aviso de expiração antigo.

## O que o servidor garante

A [operação de estoque](../api/src/marketplace/modules/inventory/public.py) recebe a identidade de quem compra e a referência do pedido na transação já aberta pelo checkout. O PostgreSQL revalida a sessão e a loja. O identificador do pedido sozinho não dá acesso. A quantidade e as linhas vêm do pedido gravado. A reserva, a confirmação do carrinho e a solicitação inicial de cobrança são confirmadas juntas.

A [migração 0023](../api/migrations/versions/0023_stock.py) registra uma alocação por loja, pedido e linha. Antes de reservar, agrupa as quantidades de todas as linhas com o mesmo SKU e tamanho. As transações adquirem os bloqueios desses pares em ordem estável. Esse cuidado cobre também a primeira venda, quando ainda não existe uma linha de saldo para bloquear. Se faltar qualquer peça, o checkout deve reverter a transação inteira e pedir nova conferência à cliente.

| Estado na API | Regra |
| --- | --- |
| `reserved` | Há unidades aguardando confirmação e o prazo de reserva continua vigente |
| `committed` | A confirmação ocorreu no prazo e resta ao menos uma unidade a entregar |
| `released` | A reserva foi liberada, o prazo venceu sem captura válida ou todas as peças foram canceladas |

O saldo exclui reservas vencidas mesmo se o simulador ou o processo de tarefas estiver indisponível. As contagens consideram separadamente a quantidade cancelada de cada linha. Um abatimento sem cancelamento não altera o estoque.

## Reproduzir uma disputa

Execute `./dev test api` para as [transições do domínio](../api/src/marketplace/modules/inventory/tests/test_stock.py) e `./dev integration` para as [provas em PostgreSQL](../api/tests/test_stock_postgres.py). A integração usa dados fictícios em banco descartável.

1. Duas sessões autorizadas disputam 30 unidades verdes GG da Aurora. Cada pedido contém três linhas de dez. Apenas uma reserva deve passar. A busca por verde GG deixa de oferecer esse modelo.
2. Outra prova reserva três unidades, repete a solicitação, confirma o pagamento e cancela uma unidade. O saldo deve seguir a primeira tabela.
3. O ensaio repete a captura após o prazo de reserva, após a expiração da cobrança e durante uma suspensão. Nos três casos, o saldo volta ao original.
4. Em outra prova, a primeira conexão bloqueia o saldo da variante. A segunda tenta confirmar a captura. O teste observa o bloqueio no PostgreSQL e só então desloca o vencimento do pedido para o passado. Ao liberar a primeira conexão, a segunda precisa reler o prazo. O pagamento deve entrar em resolução, com o valor a devolver, e a reserva deve ficar liberada.
5. Uma tentativa sem sessão, mesmo conhecendo os identificadores da loja e da pessoa, deve falhar. A conta da aplicação não pode ler a tabela de alocações diretamente.

Execute `./dev restore-test` para verificar a recuperação. O [ensaio](../scripts/restore.sh) confere a proteção das tabelas, as permissões de execução e os gatilhos de pagamento e cancelamento. Cruza cada linha do pedido com uma alocação e compara a quantidade cancelada com as solicitações efetivamente gravadas. A comparação de integridade usa os dados persistidos. Uma reserva que vence durante a recuperação pode mudar de estado na consulta sem que os registros tenham se perdido.

Antes de reabrir a venda após uma recuperação, compare os pedidos, as linhas de estoque, os cancelamentos e a situação financeira. Se houver divergência, interrompa a confirmação de pedidos e a liberação de peças da loja afetada. Preserve o histórico e investigue o prazo e a ordem dos avisos. Repetir uma cobrança para corrigir a contagem pode causar uma segunda cobrança indevida.
