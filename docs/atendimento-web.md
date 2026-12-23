# Atendimento de pedidos

Uma cliente fez duas compras com o número 42, uma na Aurora e outra na Maré. Ela precisa devolver a camisa da Aurora, que está temporariamente fora do ar. A [central de atendimento](http://central.localhost:5173/atendimento) permite acompanhar a compra anterior sem reabrir a vitrine.

## Como localizar a compra

1. No [ambiente local](desenvolvimento.md), selecione **Titular** e informe o endereço que consta na compra, como `aurora.localhost`. Use o e-mail e a senha da conta que fez o pedido nessa loja. A central cria uma sessão própria.
2. Localize o pedido pelo número e pelo endereço. Pressione Enter para abrir o detalhe. O foco vai ao título do pedido. O botão **Fila** volta ao item escolhido.
3. Confira o nome da loja, o domínio, o código da empresa, as peças e o pagamento. Escolha o assunto, descreva o problema em 8 a 240 caracteres e use **Abrir ocorrência**. Evite senhas, dados pessoais e informações bancárias no relato.
4. Use **Atualizar pedido** para consultar uma resposta. Após a entrega confirmada, a titular pode dar uma nota de uma a cinco estrelas, mesmo sem ocorrência.
5. Ao terminar, use **Sair do atendimento**. Se a conexão cair durante a saída, reconecte, recarregue e confira se a sessão foi encerrada.

A central atende a titular durante uma suspensão comercial. Em incidentes de segurança, a equipe precisa verificar a identidade por um canal independente. O acesso normal da titular fica restrito. A central nunca fornece um link para uma nova cobrança. Se um pagamento chegar enquanto a expiração está em conferência e a entrega estiver impedida, acompanhe a devolução no mesmo pedido.

## Quem pode consultar a ocorrência

Para o ensaio local, o perfil **Atendimento** usa `atendimento@example.test` e a senha gerada em `SUPPORT_PASSWORD` no `.env` local. Mantenha o valor fora de relatos, capturas de tela e comentários de PR. A designação inicial abrange Aurora e Maré.

O perfil **Atendimento** lista as ocorrências atribuídas à responsável. Ela confere a loja e o pedido, registra o motivo e confirma a própria senha. Durante um incidente de segurança, também precisa atestar que realizou a verificação independente. A consulta vale por até cinco minutos e termina antes disso se a sessão expirar. A resposta à titular é separada do motivo interno de acesso.

### Primeiro contato durante um incidente de segurança

Se a titular ainda não conseguiu abrir uma ocorrência, a responsável usa **Primeiro atendimento de segurança** na fila. Confirme a identidade da titular por um canal independente. Informe o domínio e o número enviados por ela, como `aurora.localhost` e `42`. Escolha o assunto, registre o motivo interno sem dados pessoais, marque a verificação e confirme sua própria senha. Digitar esses dados não consulta compras nem sugere pedidos. Ao alterar o domínio ou o número, confirme a verificação para o novo pedido e redigite a senha.

Após a autorização, a central atualiza a fila e confere a loja, o pedido e a ocorrência antes de abrir o detalhe. O motivo interno fica restrito à equipe autorizada. Se a ocorrência já existir ou a resposta se perder, feche o formulário e atualize a fila antes de tentar novamente.

A sessão da central dura até quinze minutos. Recarregar a página conserva o vencimento definido pelo servidor. Trocar de sessão ou sair em outra aba retira o detalhe da tela. A rota só abre em `central.localhost` e as consultas privadas começam após a verificação da sessão. O [adaptador da central](../web/src/features/support/api/support.ts) usa o cliente gerado a partir do OpenAPI. Ele confere o pedido, a loja e, para a responsável, a ocorrência autorizada. Senhas e identificadores de sessão ficam fora das chaves de consulta.

## Como interpretar o extrato

No teclado, percorra as devoluções com Tab. Cada ajuste informa motivo, quantia, situação, referência e tentativa. Se houver uma peça cancelada, o código da linha distingue duas camisas de mesmo modelo e tamanho.

| Decisão | Efeito e conferência |
| --- | --- |
| Cancelar uma unidade | Confira a linha e o valor indicado pelo servidor. Uma peça de R$ 70 em uma compra de R$ 100 pode deixar R$ 70 pendentes e R$ 30 livres para outros ajustes. Uma recusa financeira mantém a unidade cancelada. |
| Retomar estorno | Após recusa, inicia outra tentativa para a mesma obrigação. O código do ajuste permanece. A tentativa muda. |
| Conciliar estorno | Se o simulador atrasar a confirmação, confira o resultado da tentativa anterior. |
| Novo abatimento | Informe o valor em reais, por exemplo `30,00`. Cada confirmação cria uma referência própria e conserva as quantidades. Dois abatimentos autorizados de R$ 30 numa compra de R$ 100 deixam R$ 40 líquidos depois dos dois estornos. |
| Resolver ocorrência | Aguarde a baixa da cobrança e confira que os valores pendentes e em disputa chegaram a zero antes de registrar a resposta. A responsável ainda pode consultar o caso encerrado após autorização. |

### Quando a conexão falha

Se o navegador já estava offline, o formulário informa que a ação não foi enviada. A reconexão por si só não executa a decisão. Se a requisição saiu e a resposta se perdeu, use **Conferir pedido**. A tela conserva a referência do ajuste em memória durante a visita e aguarda sua presença no extrato. Depois de recarregar, localize o pedido e confira o histórico autorizado. Se persistir dúvida sobre a operação, aguarde a conciliação antes de assumir outro compromisso.

```mermaid
sequenceDiagram
  participant A as Responsável
  participant C as Central
  participant S as Simulador
  A->>C: Confirmar abatimento de R$ 30 com referência A
  Note over A,C: O servidor registra A e a resposta se perde
  A->>C: Consultar o pedido da Aurora
  C-->>A: A está pendente, R$ 70 livres
  A->>S: Confirmar o estorno A
  S-->>C: Devolução A concluída
  A->>C: Autorizar outro abatimento de R$ 30 com referência B
  A->>S: Confirmar o estorno B
  C-->>A: R$ 60 devolvidos e R$ 40 líquidos
```

## Como verificar

- `./dev test web` inclui as [regras de conferência](../web/tests/support.test.ts) para identidade, prazos, valores, quantidades, cobrança e retomada.
- `./dev ui-check` inclui as [jornadas da central](../web/e2e/support.spec.ts). As compras, sessões, ocorrências, ajustes, retiradas e avaliações usam a API do laboratório e o simulador. O teste desconecta o navegador e, separadamente, descarta uma resposta `202` depois do aceite. A [amostra visual](../web/e2e/support-view.mjs) usa respostas controladas para dois pedidos 42, verificação independente, vencimento do acesso e captura tardia. Essas amostras não alteram lojas nem movimentam dinheiro.
