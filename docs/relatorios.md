# Relatórios de vendas e custos

Na loja Aurora do laboratório, entre com Lia e abra **Repasses → Relatório de vendas e custos**. A consulta reúne vendas individuais da loja e de campanhas. Use **Consultar período** para conferir os dados antes de escolher **Exportar CSV**. O arquivo só é montado após nova autorização da loja.

## Como conferir os números

1. Selecione de 1 a 31 dias consecutivos, incluindo início e fim. O relógio de referência é UTC. Para conferir uma virada de mês, consulte cada mês separadamente. Compare um único dia com [o fechamento do extrato](repasses.md).
2. Informe em reais o custo médio estimado por venda. Use, por exemplo, `12,03` para simular 1.203 centavos por pedido pago. O valor inicial zero deixa apenas os custos extras registrados. O limite do laboratório é R$ 1.000.000,00 por pedido. O valor serve para esta consulta e não altera preços ou pedidos.
3. Abra **Parcela da loja por pedido**. Confira a referência curta no extrato e o identificador completo no CSV. Uma compra de time conta por adesão paga. Um pedido com várias peças conta uma vez.
4. Consulte **Custos extras no período** para identificar refação, reaproveitamento, reposição ou troca, com motivo, data UTC, valor e referência. Confira o registro de origem ao investigar uma perda.
5. Verifique **Atrasos de produção agora**. A lista é atual, independente do intervalo contábil. Uma ordem de campanha aparece se terminou a reserva da bancada e restam peças pendentes, iniciadas ou retidas. Ordens compensadas ficam fora. Esse sinal mede o atraso da bancada. Não há previsão de trânsito da transportadora nem alerta de atraso de entrega ao cliente nesta lista.

| Medida | Regra em centavos |
| --- | --- |
| Vendas | Uma captura principal por pedido. Tentativas, avisos repetidos, excedentes e estornos não criam venda |
| Recebido e devolvido | Movimentos confirmados no intervalo, incluindo entrada e devolução de excedente |
| Comissão e parcela da loja | Diferença entre os saldos acumulados ao fim e imediatamente antes do início, calculada por pedido. O excedente não participa |
| Repasse líquido | Confirmações menos reversões. A liberação, retenção e disputa atuais ficam no extrato |
| Custo de base | Quantidade de vendas novas multiplicada pelo custo médio informado |
| Custo extra | Soma dos registros de fábrica e expedição no período. Um evento de várias peças conta uma vez |
| Margem estimada | Parcela da loja menos custo de base e custos extras. Não descontar o repasse de novo |

Por exemplo, uma venda fictícia de R$ 100,00 gera R$ 5,00 de comissão. Um estorno confirmado de R$ 33,33 reduz o principal para R$ 66,67 e a comissão para R$ 3,33. A loja fica com R$ 63,34. Com R$ 12,03 de custo médio e R$ 1,23 de refação, a margem estimada é R$ 50,08.

Se a venda ocorreu no mês anterior e só o estorno e a refação caíram neste mês, o relatório deste mês mostra zero vendas novas, comissão de −R$ 1,67, parcela da loja de −R$ 31,66 e margem de −R$ 32,89. A hipótese de custo por venda não é aplicada uma segunda vez.

A margem é uma simulação operacional. Os custos fixos, tributos, tarifas, fretes e hipóteses de mão de obra dependem do modelo de cada confecção. Veja [a planilha de custos](custos.md) antes de interpretar a margem como resultado da operação. Desconte do custo médio as despesas já lançadas como custos extras para evitar duplicação.

## Arquivo e rastreabilidade

Ao receber a resposta, o painel reconcilia os valores em centavos e compara as linhas, os custos extras e os atrasos com a consulta anterior. Se mudar até uma referência de pedido sem alterar o valor, o navegador interrompe o download. Consulte novamente o período antes de tentar exportar.

O CSV é UTF-8 com marcador inicial e ponto e vírgula como separador. Os inteiros monetários representam centavos de BRL. Importe referências como texto. Some cada coluna sem acrescentar uma linha de totais. Há uma linha de movimentos por pedido com atividade no período e uma linha por custo extra. A referência de um custo indica o pedido ou a campanha. Atrasos atuais e textos livres, incluindo motivos e comentários, ficam fora da planilha.

- A requisição `GET /api/settlements/report` lê os movimentos, os custos e a situação da bancada em uma única consulta. A loja vem do host e da sessão. A função exige autorização financeira ativa em `settlement_operators`. Publicar catálogo, moderar a plataforma ou despachar tarefas não confere essa permissão.
- A ação `POST /api/settlements/exports` envia o intervalo, a hipótese de custo, a revisão consultada, o token de proteção da sessão e a chave da operação. O servidor confere de novo a autorização e relê os dados. Uma atualização detectada exige nova consulta. A mesma chave não aceita outro conteúdo.
- A [migração 0038](../api/migrations/versions/0038_reports.py) registra loja, pessoa, chave, intervalo, custo médio, resumo criptográfico da revisão, total de linhas e horário em `sales_exports`. A tabela usa RLS forçada, sem acesso direto dos papéis da aplicação. Uma repetição autorizada da mesma operação não duplica o recibo. A auditoria comprova a autorização do conteúdo, sem afirmar que o navegador salvou o arquivo.
- Só a resposta autorizada do comando gera o CSV. O navegador verifica loja, revisão, período e custo, monta o arquivo localmente e revoga a URL temporária. O servidor não guarda planilha nem link de download. Se a resposta se perder, repita a operação no painel aberto. Se o papel tiver sido removido, a repetição também será recusada. A revogação não apaga cópias já salvas pelo usuário.

### Relação com B3

Esta exportação é síncrona e limitada a 31 dias. Ela não enfileira uma tarefa delegada. A revalidação ocorre na transação que efetivamente autoriza a entrega. Uma solicitação que ultrapasse o tempo de consulta deve ser dividida em períodos menores. Não há entrega parcial silenciosa.

A fila interna de ensaio continua exercitando o caminho assíncrono de B3 em separado. Se uma exportação longa passar a usar a fila, o despachante deverá receber somente os dados da posse. O executor deverá abrir outra transação, conferir a posse, restabelecer a loja a partir do vínculo persistido e revalidar o papel antes da geração. Qualquer entrega posterior exigirá nova autorização. O recibo atual não dá acesso ao arquivo.

## Provas do laboratório

- [Domínio](../api/src/marketplace/modules/payments/tests/test_reports.py) cobre virada de mês, arredondamento por pedido, excedente e limites.
- [PostgreSQL e HTTP](../api/tests/test_reports_postgres.py) cobre sessão e origem, recusa após revogação, revisão desatualizada, repetição, RLS, troca de loja com rollback na mesma conexão, vendas de campanha, refação e bancada vencida.
- [Cliente](../web/tests/settlements-reports.test.ts) cobre custo decimal, revisão, loja, centavos negativos e exclusão de texto livre do arquivo.
- [Navegador](../web/e2e/settlements-reports.spec.ts) verifica consulta e download por teclado em 320 px e a reação a uma recusa de autorização. A revogação real no banco é exercitada na prova HTTP.
