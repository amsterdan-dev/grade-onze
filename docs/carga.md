# Ensaio HTTP da compra

A pergunta é quanto tempo uma pessoa espera para consultar o catálogo ou registrar uma compra local enquanto outras pessoas fazem o mesmo. Os alvos provisórios são **400 ms para o catálogo** e **900 ms para a criação do pedido**, ambos no percentil 95. A criação termina no recibo com reserva e obrigação de cobrança registrada na fila.

## Executar localmente

No [ambiente de desenvolvimento](desenvolvimento.md), reserve a sub-rede privada `10.253.114.96/28`. Execute uma rodada de cada vez. Se a faixa estiver ocupada, escolha outra rede IPv4 privada livre com pelo menos 16 endereços. No terminal, use por exemplo `LOAD_SUBNET=10.253.115.96/28 ./dev load pilot`. Na raiz do projeto, use `./dev load pilot` para uma conferência de 45 segundos ou `./dev load` para a medição de 30 minutos. Construir as imagens, migrar o banco, criar as lojas e autenticar as contas leva tempo adicional.

O [comando de carga](../scripts/load.sh) usa um projeto Compose descartável, com rede interna, nenhum serviço publicado e credenciais efêmeras. O cliente só conversa com a API desse projeto. A [preparação](../api/scripts/load_fixture.py) exige um banco vazio, cria as lojas `carga01.localhost` a `carga10.localhost` e habilita individualmente cada par de loja e domínio no simulador. A conexão da API conserva os controles de autorização e isolamento. O gerador não recebe acesso ao banco.

## Mistura e relógio

Cada loja tem 1.000 ofertas ativas de camisa e dez contas compradoras. Os 100 clientes mantêm sessões distintas. A cada quatro segundos, cada cliente inicia uma operação. Os inícios são escalonados em 40 ms. Assim, a demanda planejada é de 25 requisições por segundo. Uma sessão aguarda a resposta antes de emitir a próxima requisição. A carga representa pessoas navegando, sem pressupor que as 100 tenham uma requisição em voo simultaneamente.

O [gerador](../api/scripts/load_http.py) alterna páginas por cursor e buscas por SKU. Cada cliente percorre uma sequência própria dentro da loja. A primeira compra começa após uma a seis consultas, conforme a sessão. A partir daí, há seis leituras de catálogo, uma leitura de carrinho, uma inclusão de camisa e uma confirmação de pedido por ciclo. A primeira confirmação de cada sessão é reenviada uma única vez com o mesmo corpo e a mesma chave. As 100 repetições formam uma categoria separada.

O cronômetro monotônico mede o intervalo antes do envio até a leitura do último byte HTTP. A amostra inclui a rede interna, o processamento da API, os sinais em saída padrão e o acesso ao PostgreSQL. O banco usa memória temporária. O tempo de serviço externo é zero porque o simulador local registra uma cobrança pendente e a medição termina antes de qualquer chamada de pagamento.

O p95 é a observação na posição `ceil(0,95 × N)` em ordem crescente, contando a partir de um. Os informes por minuto acumulam amostras desde o início. Use o informe final para comparar os alvos. Fazer média de percentis por minuto pode ocultar os períodos de lentidão.

## Como reconhecer uma rodada válida

A contagem é exata. No piloto, 25 sessões fazem 12 requisições cada e 75 fazem 11, totalizando 1.125. Na medição completa, cada sessão faz 450 requisições, totalizando 45.000. O gerador compara os horários planejados com o início real de cada requisição e informa o atraso máximo e o p95 desse atraso. Uma resposta tardia ainda entra no cálculo. Se faltar uma operação, a rodada falha mesmo que os tempos pareçam bons.

| Operação | Piloto de 45 s | Medição de 30 min |
| --- | ---: | ---: |
| Catálogo | 720 | 29.916 |
| Leitura do carrinho | 105 | 5.000 |
| Inclusão de camisa | 100 | 5.000 |
| Novo pedido | 100 | 4.984 |
| Reenvio de confirmação | 100 | 100 |

O primeiro erro interrompe a carga. O cliente confere a loja, o SKU, a quantidade, o preço, a intenção e a referência da cobrança. Uma repetição deve devolver o mesmo pedido. No fim, o banco confirma por loja a correspondência dos pedidos, intenções, operações, reservas, obrigações, tentativas e entradas na fila. A quantidade total precisa coincidir com os recibos distintos que o gerador aceitou.

Os [testes rápidos](../api/tests/test_load_http.py) cobrem os totais por sessão e por operação, a distribuição dos SKUs, o cálculo do percentil, os dois limites e a rejeição de um recibo trocado. Uma medição válida de 30 minutos ainda deixa em aberto a disponibilidade mensal, a latência de um provedor externo, o uso de armazenamento persistente e o comportamento sob picos maiores.

## Registro do laboratório

Em 23 de dezembro de 2026, o primeiro piloto registrou 100 respostas `409` na criação do pedido. Os domínios novos ainda estavam fora das duas lojas autorizadas pelo simulador. O [registro de lojas de ensaio](../api/migrations/versions/0036_payment_labs.py) passou a exigir o par exato de domínio de laboratório e identificador da loja. A preparação insere o vínculo apenas no banco de carga.

No segundo piloto, com emissão de sinais em `stdout`, passaram 1.125 requisições em 45 segundos de carga programada. Houve 100 pedidos e 100 repetições deliberadas. A conferência do PostgreSQL encontrou uma reserva e uma obrigação por pedido. O p95 foi de 35,29 ms nas 720 consultas ao catálogo e de 85,06 ms nas 100 criações de pedido.

A medição completa começou às 03:25:05 UTC. O Docker relatou Linux x86-64 7.2.15-76070215-generic, Intel Core i5-1235U, 12 CPUs lógicas visíveis e 7.842.476 KiB de memória visível. O host também executava outros trabalhos. A API usou Python 3.15.3 e um processo Uvicorn. O banco foi PostgreSQL 19. O serviço da API recebeu limites de duas CPUs e 1.024 MiB, o banco de duas CPUs e 1.600 MiB e o gerador de uma CPU e 512 MiB. Os dados do PostgreSQL ficaram em `tmpfs` de 1.024 MiB. A rede interna não inclui o proxy público, TLS nem o navegador.

### Resultado de 30 minutos

A carga completou **45.000 requisições em 1.800,3 segundos**, com vazão média de **25,00 req/s** e **zero erros**. Até o informe do minuto 11, os clientes já tinham consultado os 10.000 SKUs. O PostgreSQL confirmou 4.984 pedidos distintos, cada qual com uma única reserva e uma única obrigação de cobrança. Os 100 reenvios devolveram os recibos originais. O tempo externo foi de 0 ms.

| Operação | Respostas | Participação | p95 HTTP (ms) | Máximo HTTP (ms) |
| --- | ---: | ---: | ---: | ---: |
| Catálogo | 29.916 | 66,48% | **159,04** | 3.507,40 |
| Leitura do carrinho | 5.000 | 11,11% | 179,15 | 3.376,67 |
| Inclusão de camisa | 5.000 | 11,11% | 318,63 | 4.148,92 |
| Novo pedido | 4.984 | 11,08% | **513,72** | 3.964,14 |
| Reenvio de confirmação | 100 | 0,22% | 36,88 | 134,87 |

Os dois p95 finais atenderam aos alvos provisórios. Os [sinais da API](../api/src/marketplace/observability.py) registraram médias internas de 41,242 ms em 29.916 consultas ao catálogo e 110,406 ms em 5.084 confirmações. Essa segunda média inclui os 100 reenvios. As médias medem o processamento no servidor. Os percentis e máximos da tabela incluem também o tempo observado pelo cliente na rede interna.

**Variações durante a medição.** No minuto 3, após 4.507 respostas, o p95 acumulado do catálogo atingiu 361,37 ms e o de criação do pedido atingiu 942,95 ms. O pedido ultrapassou 900 ms outra vez nos informes dos minutos 16 a 18. Esses períodos coincidiram com outros trabalhos no mesmo host. O Linux indicou carga média de um minuto de 26,15 no entorno do minuto 16, com 12 CPUs lógicas visíveis. A concorrência por recursos limita a comparação com uma máquina dedicada. Todas as respostas entraram nos resultados, inclusive as que levaram mais de três segundos.

**Validação dos totais.** O gerador usado nessa rodada limitava cada sessão a 450 operações, com uma requisição por intervalo. As 45.000 respostas exigem que as 100 sessões tenham completado todos os intervalos. A verificação posterior do relatório em Docker também confirmou a contagem exata de cada uma das cinco operações. A versão executada ainda não registrava a média HTTP no cliente nem o atraso individual do gerador. O comando atual imprime ambos e verifica diretamente as quantidades por sessão.

<details>
<summary>Resultados acumulados a cada minuto</summary>

| Minuto | Respostas | Req/s | p95 catálogo (ms) | p95 pedido (ms) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1.514 | 24,98 | 68,49 | 213,13 |
| 2 | 3.016 | 25,00 | 168,67 | 390,76 |
| 3 | 4.507 | 24,94 | 361,37 | 942,95 |
| 4 | 6.018 | 25,00 | 316,05 | 825,82 |
| 5 | 7.518 | 25,00 | 303,52 | 864,95 |
| 6 | 9.019 | 25,00 | 264,74 | 765,44 |
| 7 | 10.519 | 25,00 | 230,96 | 677,26 |
| 8 | 12.019 | 25,00 | 207,74 | 612,60 |
| 9 | 13.475 | 24,92 | 210,08 | 622,16 |
| 10 | 15.020 | 25,00 | 232,12 | 717,03 |
| 11 | 16.520 | 25,00 | 249,00 | 686,15 |
| 12 | 18.022 | 25,00 | 227,81 | 646,92 |
| 13 | 19.522 | 25,00 | 210,77 | 609,63 |
| 14 | 21.021 | 25,00 | 192,76 | 568,92 |
| 15 | 22.523 | 25,00 | 182,06 | 540,42 |
| 16 | 23.994 | 24,97 | 302,30 | 916,17 |
| 17 | 25.500 | 25,00 | 316,82 | 942,95 |
| 18 | 27.001 | 25,00 | 299,00 | 904,99 |
| 19 | 28.502 | 25,00 | 276,74 | 869,77 |
| 20 | 30.002 | 25,00 | 261,17 | 825,82 |
| 21 | 31.504 | 25,00 | 251,26 | 765,44 |
| 22 | 33.004 | 25,00 | 236,55 | 717,03 |
| 23 | 34.504 | 25,00 | 223,92 | 674,21 |
| 24 | 36.005 | 25,00 | 213,95 | 640,03 |
| 25 | 37.505 | 25,00 | 202,23 | 612,60 |
| 26 | 39.006 | 25,00 | 192,76 | 599,75 |
| 27 | 40.506 | 25,00 | 183,23 | 568,92 |
| 28 | 42.006 | 25,00 | 175,23 | 557,22 |
| 29 | 43.507 | 25,00 | 166,58 | 535,49 |
| 30 | 45.000 | 25,00 | 159,04 | 513,72 |

</details>
