# Material e agenda da bancada

Cada loja trabalha com uma bancada de dez unidades por hora. Uma unidade é uma peça física. A camisa titular e a reserva de uma atleta usam duas unidades. Um kit de camisa, calção e par de meiões usa três. A venda do kit continua contando como uma unidade para o [mínimo da campanha](elenco.md#dez-kits-com-uma-goleira).

Para o ensaio local, cada loja começa com 500 unidades de cada tipo de material. As chaves são `blue`, `white` e `green` para as camisas, `shorts` para os calções e `socks` para os pares de meiões. O saldo é independente do [estoque de venda direta](estoque.md). As quantidades e a capacidade são hipóteses do laboratório. Antes de aceitar uma encomenda real, a confecção precisa conferir esses limites e o consumo por modelo.

## Duas campanhas no mesmo horário

A editora informa uma hora cheia futura e a duração de 1 a 72 horas consecutivas. A agenda usa o horário de São Paulo, UTC−3. Um pedido das 8h às 10h ocupa as horas que começam às 8h e às 9h. Às 10h a bancada está livre para outra campanha.

A [carga da bancada](../api/src/marketplace/modules/inventory/domain/capacity.py) divide a quantidade total pelo número de horas e arredonda para cima. O lote compromete a mesma carga em todas as horas. Uma encomenda de nove peças em duas horas reserva cinco unidades por hora. A folga de uma unidade no período faz parte da margem de planejamento.

No exemplo, a primeira campanha pede doze peças das 8h às 10h. A tabela mostra três ensaios independentes. Na disputa, as duas solicitações chegam juntas.

| Segunda campanha | Das 8h às 9h | Das 9h às 10h | Das 10h às 11h | Das 11h às 12h | Resultado |
| --- | ---: | ---: | ---: | ---: | --- |
| Doze peças das 9h às 11h | 6 | 12 | 6 | 0 | B6. Uma vence. A outra não ocupa nenhuma hora nem retém material |
| Doze peças das 10h às 12h | 6 | 6 | 6 | 6 | B6. As duas cabem |
| Oito peças das 9h às 11h | 6 | 10 | 4 | 0 | T3. As duas cabem e não sobra vaga das 9h às 10h |

Os valores nas colunas de horário representam a demanda conjunta antes da decisão. No primeiro caso, a vencedora ocupa seis unidades nas duas horas solicitadas. A outra pode apresentar uma nova proposta de horário.

## Confirmar e ajustar uma ordem

A [porta de inventário](../api/src/marketplace/modules/inventory/public.py) recebe a mesma conexão usada na liberação da ordem. Uma editora autorizada pode conferir o início, a duração, a quantidade física total, o material comprometido, o saldo por hora do intervalo e o estoque livre da loja. Essa consulta não garante uma vaga.

Na gravação, a [migração 0027](../api/migrations/versions/0027_capacity.py) bloqueia a campanha e depois todos os materiais e horários afetados em ordem estável. As travas incluem horários ainda sem reserva. Depois da espera, o banco confere o relógio, cada material e cada hora. A transação da produção precisa confirmar juntos a reserva, a ordem e a revisão aprovada. Uma recusa conserva o compromisso anterior.

O início e a duração ficam fixos enquanto existir a reserva. A confecção informa a nova composição completa após conferir a situação física de cada peça. Para uma ordem de quinze azuis e dez brancas em três horas, a carga é de nove por hora. Se uma azul foi cancelada antes do corte e o material puder voltar, a nova composição terá quatorze azuis e dez brancas. Volta uma azul ao saldo e a carga cai para oito por hora. Repetir a confirmação conserva esses valores.

Uma refação precisa incluir o material já consumido na peça original. Se uma branca já cortada exigir substituição, a nova composição compromete quatorze azuis e onze brancas. O financeiro não deve cobrar a cliente novamente por essa operação. Em cancelamento conjunto, a produção deve impedir novos inícios e conferir se algum corte já começou antes de devolver recursos. Em caso de dúvida, mantenha os recursos comprometidos até a conferência física.

## Reproduzir e recuperar

- Execute `./dev test api` para verificar a [contagem de unidades](../api/src/marketplace/modules/inventory/tests/test_capacity.py), os limites de horário e os materiais aceitos.
- Execute `./dev integration` para disputar as vagas em [duas conexões de aplicação](../api/tests/test_capacity_postgres.py). A prova separa a disputa de horário da disputa de material em dias diferentes. Também verifica o isolamento das lojas e uma revisão recusada sem perda da reserva anterior.
- A mesma bateria força as duas ordens de chegada de uma suspensão e de um início de corte. Uma conexão registra a primeira decisão e espera o PostgreSQL confirmar que a segunda está bloqueada. Se a suspensão chegou primeiro, a peça continua pendente. Se o início chegou primeiro, a peça fica retida até a conferência física. Reenviar o comprovante antigo nunca autoriza outro corte.
- Antes de retomar o trabalho após uma restauração, compare a ordem, a grade, os registros de início na bancada e a reserva atual. O histórico `capacity_history` guarda pessoa, instante, revisão, intervalo e material antes e depois de cada mudança de consumo. Uma repetição idêntica não cria outro movimento. Se os dados divergirem do que está na bancada, suspenda novos cortes até reconciliar cada peça.

### Como reduzimos o tempo da bateria

As verificações de cancelamento de uma camisa passaram para os [cenários com emissão real da ordem](../api/tests/test_factory_compensation_postgres.py). Cada cenário monta quinze compras uma vez. A mesma ordem cobre o ajuste, o reenvio da intenção, o aviso repetido de estorno, a revisão da grade e a recusa de reabrir as adesões. Essa mudança evita repetir trinta compras no simulador e dispensa forçar a fase Liberada diretamente no banco.

Nos dois cenários, a reserva inicial de 25 peças dura quatro horas. Com 14 azuis e 10 brancas, a nova aprovação e a conferência física permitem devolver uma azul e reduzir a carga de sete para seis por hora. Com 15 azuis e 9 brancas, a ordem continua suspensa. Após confirmar que não houve corte, a confecção devolve os recursos uma vez. Dos R$ 2.500,00 recebidos, R$ 100,00 já foram devolvidos e outros R$ 2.400,00 precisam ser conciliados antes do cancelamento. Uma [prova isolada](../api/tests/test_released_postgres.py) mantém a verificação de que o fim do prazo comercial por si só não permite compensar uma ordem suspensa.
