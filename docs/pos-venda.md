# Da entrega ao acerto com a loja

Uma camisa foi paga, a cliente retirou o pacote e a loja recebeu o repasse. Dias depois, a cliente identificou um defeito. Onde conferir quanto ela ainda tem a receber e quanto a plataforma precisa recuperar da loja?

## Ensaio em três janelas

Use `./dev up` e os [dados locais](desenvolvimento.md). Use perfis separados do navegador para a compradora, a loja e o atendimento. Todas as quantias e movimentações do exercício são fictícias.

1. Faça uma [venda direta](pedidos.md) na Aurora com retirada. Simule emissão e captura. Anote o identificador do pedido e os códigos das linhas. No painel da loja, confira que o repasse permanece retido.
2. Na [expedição](expedicao.md), confira as peças, registre o protocolo fictício da retirada e guarde uma cópia do comprovante fora da aplicação. A titular pode avaliar a compra entregue uma única vez, mesmo sem uma reclamação.
3. Com o perfil financeiro da Aurora, confirme o [repasse](repasses.md) e anote o movimento. A mesma conta na Maré tem permissões diferentes.
4. Na [central](atendimento-web.md), entre como titular da compra da Aurora, confira o domínio e abra uma ocorrência. Na janela de atendimento, autorize o acesso a esse caso e lance um abatimento de R$ 30,00 para uma compra com pelo menos esse valor disponível. Tente encerrar antes de devolver o valor. A pendência impede o encerramento.
5. Confirme a devolução no simulador. Volte ao extrato e confira a diferença a reverter. Se o valor original era R$ 100,00, a loja recebeu R$ 95,00. Depois do abatimento, tem direito a R$ 66,50. A reversão de R$ 28,50 precisa de confirmação própria. Uma contestação em aberto exige decisão antes de liberar o saldo.
6. Retorne ao caso, responda à titular e confira o resultado na janela dela. O motivo interno do acesso continua reservado à equipe.

Para uma compra de time, use o [roteiro da goleira](expedicao.md). Uma reposição identifica a unidade anterior e não gera nova cobrança. A central desta versão atende pedidos de venda direta. A expedição e os repasses também abrangem a campanha.

```mermaid
sequenceDiagram
  participant T as Titular
  participant C as Central
  participant F as Financeiro
  participant L as Loja
  T->>C: Abrir ocorrência da compra entregue
  C->>F: Registrar abatimento A
  F-->>C: Devolução pendente para A
  C->>F: Consultar A após perda de conexão
  F-->>C: Mesma obrigação e tentativa
  C->>F: Confirmar estorno no simulador
  L->>F: Conferir o novo saldo da loja
  F-->>L: Diferença a reverter
  L->>F: Confirmar a reversão
  C-->>T: Resposta e histórico da devolução
```

## Procurar a primeira divergência

| Pergunta | Fato a conferir | Prova |
| --- | --- | --- |
| O caso pertence a qual loja? | Domínio, identificador estável da empresa, pedido, titular e autorização do caso | [B4 e D2](../api/tests/test_support_postgres.py) |
| Duas responsáveis cancelaram a última unidade? | Linha, posição, quantidade disponível sob bloqueio e ajuste aceito | [D1](../api/tests/test_support_postgres.py) e [estoque](../api/tests/test_stock_postgres.py) |
| Uma repetição virou outro estorno? | Referência da decisão e histórico das tentativas, inclusive após recusa ou perda da resposta | [D4](../web/e2e/support.spec.ts) |
| Qual parte do kit seguiu na remessa? | Identificação de cada peça, conferência, protocolo externo e vínculo da reposição | [D8](../web/e2e/fulfillment.spec.ts) |
| Por que a loja precisa devolver dinheiro? | Pagamento, entrega, comissão, contestação, transferências e saldo atual | [Repasses](../api/tests/test_settlements_postgres.py) |

Execute `./dev integration` para as disputas no PostgreSQL, `./dev ui-check` para as jornadas no Chromium e `./dev restore-test` para comparar os registros antes e depois da restauração. Na [suspensão](suspensao.md) comercial, o exercício recebe duas vezes o mesmo aviso de captura tardia. Uma obrigação de R$ 100,00 permanece vinculada à tentativa original até a devolução. A outra loja continua operando.

## Retorno da etapa 06

1. Feche as operações de escrita e os consumidores. Conserve os identificadores de versão, o ponto de recuperação, os comprovantes externos e as movimentações já registradas. Isole qualquer instalação anterior.
2. Preserve as migrações `0031_fulfillment` a `0034_case_payments`. Em cópia isolada, compare o histórico de ocorrências, remessas, devoluções e repasses com a referência anterior ao recuo. Uma divergência mantém o fluxo afetado fechado.
3. Restrinja a revisão anterior a leituras verificadas. A versão 0.17.0 desconhece o estado da expedição, as autorizações de atendimento e os novos lançamentos. Bloqueie alterações de quantidade, cancelamentos, cobrança e despacho. Se não for possível isolar escritas, mantenha a manutenção.
4. Reponha a revisão compatível, confira ambas as vitrines, o ajuste pendente, o extrato e os identificadores das peças. Confronte cada protocolo com a via externa antes de retomar qualquer fila. A entrega 07 testa a janela perdida, as revogações e o isolamento da instalação antiga em conjunto.

O simulador registra a confirmação de identidade feita pela equipe. A verificação humana por canal independente, a impressão física e a atuação de um provedor real exigem provas próprias.
