# Quanto custa um pedido?

**Planilha de simulação da etapa 08.** A base técnica é a revisão `87ca6fd`, ensaiada em 23/12/2026. O exemplo pergunta se a comissão de duas lojas cobre a operação da plataforma e se a produção cobre a operação de uma delas. A hipótese é cobrar comissão sem mensalidade da confecção.

| Resultado no mês fictício | Plataforma, duas lojas | Confecção Aurora |
| --- | ---: | ---: |
| Pedidos pagos distintos | 200 | 100 |
| Comissão da plataforma ou parcela da loja | R$ 1.520,00 | R$ 13.955,00 |
| Custos fixos mais variáveis | R$ 1.360,00 | R$ 12.500,00 |
| Custo médio por pedido | R$ 6,80 | R$ 125,00 |
| Resultado por pedido depois dos fixos | R$ 0,80 | R$ 14,55 |
| Resultado do mês | R$ 160,00 | R$ 1.455,00 |

**Todos os volumes comerciais, tempos de equipe e valores de custo são inventados para testar a conta.** Os preços iniciais e a comissão vêm do laboratório. As medições da integração contínua aparecem em separado. Nenhum valor representa cotação, tarifa contratada, carga tributária apurada ou resultado de piloto. A autorização comercial e a indicação das pessoas responsáveis continuam pendentes.

## 1. Do pedido à comissão

Considere um mês em UTC, sem saldo anterior. Cada pedido tem uma camisa `ORLA-27`, retirada sem frete, uma captura e entrega concluída. Em cada loja, 90 vendas permanecem integrais e 10 recebem um abatimento confirmado de R$ 30,00. Não há excedentes, disputas em aberto, vendas de períodos anteriores ou repasses pendentes no exemplo. O abatimento é uma hipótese inspirada no [ensaio de recuperação da Maré](recuperacao-financeira.md).

Use uma linha por loja e pedido. Uma compra de time conta por venda individual. Uma nova notificação, tentativa, unidade ou entrega parcial não cria outra venda. Conte os pedidos pagos uma vez, mesmo quando houver devolução posterior. Lance o ajuste no período do movimento. Ao comparar períodos, separe ajustes de vendas de meses anteriores e identifique quais pedidos estão no denominador.

A [regra em centavos](../api/src/marketplace/modules/payments/domain/ledger.py) calcula o principal líquido depois das devoluções confirmadas, excluindo o excedente ainda devido. Para principal não negativo, a comissão acumulada é a parte inteira de `(principal_em_centavos × 5 + 50) ÷ 100`. A parcela da loja é o principal menos a comissão. Para cada pedido, a variação do mês é o saldo final menos o inicial. Recalcule a comissão depois de cada ajuste.

| [Preço inicial](catalogo.md#duas-editoras-duas-lojas) e ajuste | Pedidos | Principal por pedido | Comissão por pedido | Loja por pedido | Comissão do grupo | Loja no grupo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Aurora, R$ 149,90 | 90 | 149,90 | 7,50 | 142,40 | 675,00 | 12.816,00 |
| Aurora, menos R$ 30,00 | 10 | 119,90 | 6,00 | 113,90 | 60,00 | 1.139,00 |
| Maré, R$ 159,90 | 90 | 159,90 | 8,00 | 151,90 | 720,00 | 13.671,00 |
| Maré, menos R$ 30,00 | 10 | 129,90 | 6,50 | 123,40 | 65,00 | 1.234,00 |
| **Total em reais** | **200** | | | | **1.520,00** | **28.860,00** |

Conferência do dinheiro em reais. As capturas somam `100 × 149,90 + 100 × 159,90 = 30.980,00`. As devoluções somam `20 × 30 = 600,00`. Restam `30.380,00 = 1.520,00 + 13.955,00 + 14.905,00`. Aplicar 5% diretamente ao principal do mês daria R$ 1.519,00. A diferença de R$ 1,00 vem dos meios centavos de cada pedido.

Em uma venda de R$ 1.000,00 sem frete, a mesma regra dá R$ 50,00 à plataforma e R$ 950,00 à loja. Uma devolução de R$ 200,00 reduz as parcelas para R$ 40,00 e R$ 760,00. Se o repasse anterior já saiu, confira a reversão de R$ 190,00. Os 5% são uma escolha do simulador. A taxa comercial depende de aprovação.

## 2. Custos da plataforma

O exemplo atribui a tarifa de pagamento à plataforma, inclusive nas compras com abatimento. O suporte de prontidão é um custo fixo. As horas de atendimento por chamado são adicionais. Os valores estão em reais.

| Item | Cálculo do mês | Fixo | Variável |
| --- | --- | ---: | ---: |
| Servidor, banco e rede básica | 1 × 160 | 160,00 | |
| Cópias externas, arquivos e recuperação | 1 × 36 | 36,00 | |
| Domínio, DNS e certificados | 144 por ano ÷ 12 | 12,00 | |
| Monitoramento e alertas | 1 × 32 | 32,00 | |
| CI e registro de imagens | verba mensal fictícia | 20,00 | |
| Manutenção técnica | 6 h × 40 | 240,00 | |
| Prontidão de suporte | 2 h × 30 | 60,00 | |
| Administração e conferência financeira | 1 h × 40 | 40,00 | |
| Processamento de pagamento | 200 × 2 | | 400,00 |
| Atendimento de primeiro nível | 40 chamados × 10 min ÷ 60 × 30 por hora | | 200,00 |
| Tratamento de contestações encerradas | 4 × 12,50 de despesa adicional | | 50,00 |
| Tráfego além da rede básica | 200 × 0,10 | | 20,00 |
| Mensagens | 200 × 5 × 0,02 | | 20,00 |
| Provisão fiscal fictícia | 200 × 0,35 | | 70,00 |
| **Total** | | **600,00** | **760,00** |

A receita média é `1.520 ÷ 200 = 7,60`. A contribuição por pedido é `7,60 − 760 ÷ 200 = 3,80`. O custo médio é `(600 + 760) ÷ 200 = 6,80`. Sobram `200 × 3,80 − 600 = 160,00`.

## 3. Custos da confecção

A Aurora parte de R$ 13.955,00 após comissão e abatimentos. Descontar outra vez a comissão, a devolução ou a tarifa já assumida pela plataforma duplicaria a despesa. A Maré precisa substituir os custos pelos de sua própria produção.

| Item | Cálculo do mês | Fixo | Variável |
| --- | --- | ---: | ---: |
| Espaço e equipamentos | parcela atribuída às vendas da plataforma | 1.200,00 | |
| Manutenção | parcela mensal | 300,00 | |
| Administração | 15 h × 40 | 600,00 | |
| Arte e preparação | 10 h × 40 | 400,00 | |
| Tecido e insumos | 100 × 52 | | 5.200,00 |
| Mão de obra direta | 100 × 45 min ÷ 60 × 40 por hora | | 3.000,00 |
| Embalagem | 100 × 4 | | 400,00 |
| Provisão fiscal fictícia | 100 × 9 | | 900,00 |
| Suporte da confecção | 20 ocorrências × 10 min ÷ 60 × 30 por hora | | 100,00 |
| Refação, material e tempo adicionais | 5 × 80 | | 400,00 |
| Frete subsidiado | 100 retiradas × 0 | | 0,00 |
| **Total** | | **2.500,00** | **10.000,00** |

A parcela média é `13.955 ÷ 100 = 139,55`. A contribuição por pedido é `139,55 − 10.000 ÷ 100 = 39,55`. O custo médio é `(2.500 + 10.000) ÷ 100 = 125,00`. Sobram `100 × 39,55 − 2.500 = 1.455,00`.

## 4. Ponto de equilíbrio e sensibilidade

Com contribuição média positiva, arredonde para cima `fixos mensais ÷ contribuição por pedido`. A projeção mantém a mesma composição média de vendas e os mesmos custos unitários até o limite de capacidade. Confirme os degraus de custo de um novo turno, máquina ou plantão antes de extrapolar.

| Operação | Último volume abaixo do equilíbrio | Primeiro volume projetado sem perda |
| --- | ---: | ---: |
| Plataforma | 157 × 3,80 − 600 = −3,40 | 158 × 3,80 − 600 = 0,40 |
| Aurora | 63 × 39,55 − 2.500 = −8,35 | 64 × 39,55 − 2.500 = 31,20 |

- Se a tarifa fictícia subir de R$ 2,00 para R$ 6,00, a contribuição da plataforma cai a −R$ 0,20. Com 200 pedidos, o resultado passa a −R$ 640,00. Cada venda adicional amplia a perda. Com contribuição zero, o volume também não cobre fixos positivos.
- Se a Aurora passar a oferecer entrega gratuita por R$ 8,00 em todas as 100 vendas, o resultado cai a R$ 655,00. Se houver frete pago pelo cliente, confira se já entrou no principal e desconte o custo efetivo da transportadora uma única vez.
- Sem pedidos, registre os custos fixos e deixe as médias por pedido em branco. Registre separadamente eventuais devoluções, refações e suporte de vendas anteriores.

## 5. O que o laboratório mediu

O Compose usa serviços locais, caixa de teste e pagamento simulado. O roteiro não exige contratar gateway ou serviço de e-mail. Equipamento, energia, conectividade, tempo de equipe e as condições de uso da distribuição do Docker precisam de avaliação própria. A [prova de carga](carga.md) mede tráfego de teste, sem definir pedidos mensais nem capacidade comercial garantida.

| Integração da etapa 07 | Tempo decorrido | Tempo somado dos executores |
| --- | ---: | ---: |
| [PR 31](https://github.com/caranguejo-mg/grade-onze/actions/runs/51242343048) | 272 s | 946 s |
| [Main](https://github.com/caranguejo-mg/grade-onze/actions/runs/51243468940) | 429 s | 1.191 s |
| **Par aprovado** | **701 s** | **2.137 s** |

A execução do PR não publicou artefatos. Na main, o pacote de lançamento ocupou 304.289 bytes com retenção configurada de sete dias. O arquivo de imagens ocupou 124.246.247 bytes por um dia. Com retenção integral, a conta é `304.289 × 7 + 124.246.247 = 126.376.270 bytes-dia` por par. O registro das imagens fica separado.

Para simular oito pares idênticos, use `8 × 2.137 = 17.096 segundos` de executores e `8 × 126.376.270 = 1.011.010.160 bytes-dia` durante a retenção. Some também reexecuções e outras rotinas do período. Verifique a fatura da conta, a franquia, os tipos de executor e a retenção efetiva. A verba de R$ 20,00 na planilha é arbitrária. Os 701 segundos de relógio incluem trabalho em paralelo e não determinam o consumo faturado.

## 6. Fechar a conta antes de decidir

O financeiro confere [movimentos e devoluções por loja e dia UTC](financeiro.md#fechamento-do-dia). O comando `./dev reconcile aurora.localhost` compara os lançamentos com o simulador e calcula a parcela esperada. Confira separadamente os [repasses confirmados e revertidos](repasses.md#conferir-cada-centavo). Mantenha diferenças, contestações e pagamentos incertos em análise até localizar as referências corretas.

Se uma devolução atravessar a [virada do dia UTC](financeiro.md#devolução-na-virada-do-dia-utc), atribua a variação à primeira confirmação efetiva. Uma venda de R$ 100,00 em dezembro seguida de devolução confirmada de R$ 33,33 em janeiro gera R$ 5,00 de comissão em dezembro e −R$ 1,67 em janeiro. Preserve o alerta histórico da resposta perdida. A [revisão de banco 0037](../api/migrations/versions/0037_refund_day.py) corrige a data de referência no relatório da etapa 08. Um reenvio em fevereiro não altera os custos nem a comissão de janeiro, salvo tarifa adicional contratada.

| Responsável proposto | O que substituir antes do aceite |
| --- | --- |
| Operação da plataforma | Cotar hospedagem, rede, domínio, licenças, cópia fora da máquina, restauração, monitoramento, mensagens, CI e registro. Medir uso de armazenamento, tráfego e plantão. |
| Financeiro da plataforma | Obter condições do provedor por meio de pagamento, repasse, estorno e disputa. Definir com a loja quem paga cada tarifa e conferir a comissão efetivamente retida. |
| Coordenação de suporte | Dimensionar atendimento inicial, escalonamento técnico e disponibilidade durante suspensões. Registrar chamados por pedido, minutos por nível e custo completo por hora, sem duplicar prontidão. |
| Responsável pela confecção | Cotar insumos, capacidade, arte, mão de obra, frete e logística reversa. Medir tempo e material extra de cada refação e suporte local. |
| Contabilidade de cada parte | Validar bases, tributos, emissão fiscal, custos de pessoal e critério de rateio dos fixos compartilhados. |
| Produto e operação | Registrar nomes, data, versão, fonte, moeda, validade e premissas de cada orçamento. Recalcular os dois resultados com os custos completos e documentar a decisão de continuidade. |
