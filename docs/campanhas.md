# Da proposta à conferência do time

Uma campanha pertence a uma confecção e a um elenco. A camisa titular e a reserva podem usar o mesmo número da atleta. A editora define o que conta para o mínimo. A capitã abre as adesões ao aceitar uma revisão da proposta.

## Experimente com três contas

Na raiz do projeto, execute `./dev up`. Abra [Meu time na Aurora](http://aurora.localhost:5173/time) em perfis de navegador separados. Duas abas do mesmo perfil compartilham a sessão da loja. Use a senha de demonstração de `DEMO_PASSWORD` do `.env` local. As contas e os valores abaixo são fictícios.

| Conta | O que fazer |
| --- | --- |
| `lia@example.test` | Em **Nova proposta**, informe a capitã Ana, o nome do time e o modelo. Escolha camisas, mínimo de uma por grupo, numeração exclusiva e um prazo futuro. Dê um nome à arte de cada cor e use R$ 100,00 na azul e R$ 110,00 na branca. Confira antes de criar. |
| `ana@example.test` | Selecione o time. Confira as artes, os preços e o prazo. Ao aceitar, você também se inscreve. Convide `bia@example.test` e mantenha o formulário da camisa aberto. |
| `bia@example.test` | Abra a campanha pelo diretório desta loja ou pelo mesmo endereço. Entre no time e salve a 10 azul M e a branca P. |
| Ana | Tente salvar a 10. Confira se a página preserva o que você digitou e indica outro número disponível. |
| Bia | Revise as duas camisas, confirme o pedido, emita a cobrança fictícia e simule o pagamento. Confira R$ 210,00 no extrato. |
| Lia | Atualize a campanha e confira a grade. O time atingiu o mínimo das duas cores. Ao revisar o encerramento, confira a consequência antes de confirmar. |

O convite fica disponível na conta destinatária. O endereço da campanha sozinho não concede acesso. O aceite fixa a revisão que a capitã leu. Se a editora mudar os termos antes do aceite, a capitã precisa conferir a nova versão. A troca de capitã exige uma nova proposta. A data informada usa o fuso do dispositivo. A tela mostra o vencimento em horário de Brasília. O relógio do banco decide a validade.

Repita na [Maré](http://mare.localhost:5173/time) com `rita@example.test` como editora. Para o kit, escolha a função de goleira e tamanhos diferentes de camisa, calção e meião. O verde da goleira altera a cor que a confecção deve produzir. O mínimo continua por conjunto. Veja [escolhas e rascunhos](elenco-web.md), [grade de peças](elenco.md) e [venda individual](vendas-de-time.md).

## Pendências que a capitã pode acompanhar

Na conta de Ana, abra **Pendências do time** abaixo da meta da campanha. Atualize a escalação depois de uma mudança. Cada linha informa a inscrição, o número ativo quando houver e o próximo passo. Os convites ainda sem aceite ficam fora dessa lista.

| O que ocorreu | Quem precisa agir |
| --- | --- |
| A pessoa entrou no time e ainda não escolheu um uniforme ou liberou o número | A atleta escolhe número, função e tamanhos |
| A escolha está salva e ainda não há pedido | A atleta revisa e confirma o pedido |
| A confirmação da inscrição continua pendente | A atleta confere o próprio pedido e segue as orientações na sua conta |
| A loja tem uma pendência ou o prazo acabou com uma inscrição em aberto | A loja confere a inscrição antes de avançar a campanha |

Para testar, acompanhe a inscrição de Bia desde o aceite até a confirmação. Uma etapa resolvida deixa de pedir ação. A capitã não confirma compras de colegas. Depois do prazo, a tela para de orientar a atleta a escolher ou confirmar. Se uma confirmação chegar depois da liberação do número, a pendência fica com a loja e conserva a referência da inscrição original. Consulte também as metas por grupo, pois o time pode estar abaixo do mínimo mesmo sem ações individuais pendentes.

A referência é a posição na lista completa de adesões da campanha. A consulta ordena por data e hora de entrada e desempata pelo identificador interno antes de filtrar as pendências. Duas camisas 10 continuam distinguíveis quando a proposta permite repetir números. A resposta de acompanhamento não envia identificadores internos, nomes, contatos, endereços, preços, comprovantes ou situação financeira. A editora e as demais atletas recebem essa lista vazia. Permissões específicas para consultar a própria compra ou atender uma venda continuam separadas.

Veja as [provas das regras](../api/src/marketplace/modules/campaigns/tests/test_follow_up.py), a [verificação HTTP com duas inscrições no mesmo instante](../api/tests/test_campaign_follow_up_postgres.py) e a [verificação da tela](../web/tests/roster-follow-up.test.ts).

## Quando o time fica abaixo do mínimo

Para reproduzir o insucesso, use uma nova proposta com mínimo de duas por cor e só uma compra paga. Antes do prazo, a editora não pode encerrar essa campanha. Ao chegar ao prazo, as escolhas e novas cobranças são bloqueadas. Cabe à editora abrir **Revisar encerramento** e confirmar a conferência. No simulador, essa decisão é explícita.

1. A loja encerra cobranças pendentes. O sistema recalcula o mínimo de cada grupo usando as peças pagas ainda devidas.
2. Se o conjunto é inviável, a loja solicita a devolução dos saldos. A operação desconta abatimentos já comprometidos e preserva valores em disputa. Uma contestação pode exigir uma decisão posterior no extrato.
3. Simule uma recusa de estorno. O extrato conserva a dívida e a campanha aguarda a resolução. Retome a tentativa e confirme cada estorno. O sistema só encerra o cancelamento após resolver as obrigações.
4. Consulte o histórico e o extrato. Reenviar a mesma confirmação não cancela a peça duas vezes. Ao perder a resposta, atualize a campanha antes de decidir o próximo passo. Uma troca de campanha preserva a chave de uma operação incerta na visita autenticada. Após recarregar a página, sair da conta ou fechar a aba, consulte o extrato antes de repetir um ajuste.

```mermaid
stateDiagram-v2
    state "Proposta" as draft
    state "Adesões" as open
    state "Conferência" as review
    state "Ordem emitida" as released
    state "Devoluções" as refunding
    state "Cancelada" as cancelled
    [*] --> draft
    draft --> draft: revisão da editora
    draft --> open: aceite da capitã
    open --> review: encerramento com mínimo
    open --> refunding: prazo e grupo incompleto
    review --> released: aprovação e reserva da bancada
    released --> refunding: mínimo inviável e bancada conferida
    review --> refunding: nova conferência com mínimo inviável
    refunding --> refunding: pendência ou disputa
    refunding --> cancelled: obrigações resolvidas
```

Ao encerrar as adesões, a equipe passa à [fábrica](fabrica.md). O acordo de entrega conjunta continua valendo mesmo quando a capitã pode aprovar as artes separadamente. Uma ordem emitida pode ficar suspensa. A fila da bancada informa se a revisão está autorizada para corte.

## Como conferir a mudança

- `./dev test api` cobre os cálculos de mínimo por grupo, os tamanhos e as regras da janela de adesão. `./dev test web` verifica a validade do rascunho ao sair de A e voltar, a ordem de respostas e as chaves de confirmação.
- `./dev mutation` injeta três erros em cópias temporárias. Somar cores, aceitar uma adesão no instante do prazo e manter uma peça cancelada devem fazer os respectivos testes falhar.
- `./dev integration` inclui a [disputa por número](../api/tests/test_roster_postgres.py), [proposta e compensação](../api/tests/test_campaigns_postgres.py), [expiração](../api/tests/test_campaign_expiration_postgres.py) e [competição pela última unidade](../api/tests/test_team_flow_postgres.py).
- `./dev ui-check` inclui o [convite da goleira](../web/e2e/team-access-campaign.spec.ts), a [resposta atrasada](../web/e2e/roster.spec.ts) e o [estorno de uma só cor](../web/e2e/team-payment.spec.ts). O [contrato](../contracts/openapi.json) gera as chamadas usadas pelo frontend.
- `./dev restore-test` preserva os vínculos, as revisões, os recebimentos e as devoluções. Confira também as permissões do aplicativo e a invalidação das sessões.

## Retorno da etapa 04

Aplique juntas as migrações [0024](../api/migrations/versions/0024_campaigns.py), [0025](../api/migrations/versions/0025_roster.py) e [0026](../api/migrations/versions/0026_team_sales.py) antes de abrir as campanhas. O conjunto anterior aceita a estrutura aditiva, mas desconhece as regras do elenco. Para recuar, interrompa adesões e operações sobre pedidos, pause os consumidores e registre os saldos e as tarefas pendentes. Preserve o banco e o histórico. Reponha os serviços anteriores juntos. Confira a disponibilidade e revalide a venda direta em isolamento. Corrija o esquema por migração posterior. Antes de reabrir, reconcilie cada pendência e compare os números ativos com as peças devidas. O ensaio local não autoriza alteração em produção.
