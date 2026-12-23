# Piloto do Grade Onze

**Rodada técnica de 23/12/2026.** A entrega 08 usa agentes em ambientes descartáveis. A rodada com pessoas foi cancelada. Todas as lojas, identidades, encomendas, cobranças e remessas são de laboratório. As [provas de carga](carga.md) e o [aceite técnico](aceite.md) têm objetivos distintos.

## Simulação automatizada

Parta de um clone completo da revisão `9ff512a`, com Git e Docker. Confira o [ambiente local](desenvolvimento.md), incluindo as redes disponíveis. Execute `./dev doctor`, `./dev up` e `./dev probe`. A sonda deve confirmar a API e as duas lojas. Pare os serviços com `./dev down`. Esse comando preserva o banco de desenvolvimento.

1. Rode `./dev restore-test`. O comando prepara uma base descartável, ensaia o aceite, testa as integrações e verifica a retomada. Se só precisar demonstrar a disputa pela última peça e a jornada dos doze kits, use `./dev acceptance`.
2. Rode `./dev e2e` para os percursos de navegador da revisão. Rode `./dev ui-check` para as verificações de interface. Em estações pequenas, execute as baterias pesadas uma de cada vez. Confira as falhas antes de repetir.
3. Para ampliar a prova, use os roteiros abaixo em cópias independentes da mesma revisão. Confira a abertura inicial em [Coleções](../web/e2e/marketplace.spec.ts) antes de iniciar as cinco compras. Os casos complementares dos agentes foram preparados separadamente da suíte da main. Cada agente controla um navegador de teste ou chama a API. Uma etapa feita pela API comprova os efeitos no servidor. Uma etapa com resposta substituída avalia somente a tela.

| Perfil | Tarefa complementar | Prova de referência no projeto |
| --- | --- | --- |
| Compradora | Distribuir cinco sessões com tela móvel entre Aurora e Maré. Comparar as ofertas, personalizar, perder a resposta de confirmação e recuperar o recibo na loja correta. | [Busca](../web/e2e/marketplace.spec.ts) e [perda de resposta](../web/e2e/demo-purchase.spec.ts) |
| Capitã e atleta | Disputar a 10 e recuperar a inscrição com a 11. Conferir peças, pagamento e acesso ao recibo em duas campanhas. | [Kit](../web/e2e/team-access-campaign.spec.ts), [pagamento](../web/e2e/team-payment.spec.ts) e [pendências](../web/e2e/campaign-follow-up.spec.ts) |
| Operadora | Conferir a revisão da arte e a ordem, identificar a peça errada e retomar a reposição sem duplicar o trabalho. | [Arte](../web/e2e/artwork.spec.ts), [fábrica](../web/e2e/factory.spec.ts), [expedição](../web/e2e/fulfillment.spec.ts) e [saldo](../web/e2e/settlements-reports.spec.ts) |

Registre separadamente a condição inicial, a falha, o que persistiu, a ação de recuperação e a contagem final. Confira o [diário da entrega](plano.md#diário-de-execução) para os resultados. Sessões simuladas não medem autonomia de pessoas, tempo economizado na confecção, uso em celular físico, satisfação ou intenção de contratar.

## Roteiro reservado a uma futura rodada com pessoas

Só use o restante deste documento se o responsável pelo produto autorizar outra rodada. O objetivo é observar se alguém consegue fechar uma encomenda, corrigir um erro e explicar o que aconteceu.

### Antes do convite

- Produto e operação identificam a revisão com `git rev-parse HEAD`, conferem [evidências e riscos](plano.md) e registram a decisão de iniciar ou interromper. Exija autorização específica para convidar e participação voluntária de pessoas adultas. Combine duração, direito de parar, acesso às notas e data de descarte. Não grave a sessão.
- Na primeira conversa, ouça duas confecções, duas pessoas que organizam times e duas atletas. Pergunte onde mudou o último pedido, quem percebeu e quanto custou refazer. Como resolveram dois números iguais ou uma desistência após pagar? Como a atleta conferiu as medidas e soube que havia pago? Peça um exemplo sem identificação. Registre tempo e correções de uma encomenda comparável por equipe.
- Em uma cópia descartável do [ambiente local](desenvolvimento.md), execute `./dev doctor`, `./dev up` e `./dev probe`. Confira a porta indicada. Os links abaixo usam 5173. A equipe prepara perfis de navegador separados para as [contas de campanha](campanhas.md), [moderação](suspensao.md#moderação-na-central) e [atendimento](atendimento-web.md). Duas abas da mesma loja compartilham a sessão. Use somente dados inventados e uma chave de acesso de teste para a moderação.
- Para cada pessoa, prepare uma campanha nova e uma sessão sem atividade anterior de terceiros. Reserve dois percursos completos para a medição. Na [Aurora](http://aurora.localhost:5173/time), proponha azul a R$ 100 e branca a R$ 110, com aprovação conjunta. Na [Maré](http://mare.localhost:5173/time), proponha kit a R$ 199,90 com aprovação por grupo. Use mínimo de uma unidade por grupo, números exclusivos e prazo futuro. A mesma atleta fará também uma compra avulsa na Aurora.

### Percurso por perfil

Leia apenas a tarefa à pessoa. Guarde as instruções de conferência para quem observa. Cronometre sem ensinar o caminho. Se precisar orientar, marque a intervenção antes de ajudar. A ordem das linhas permite alternar os perfis.

| Perfil e tarefa | O que observar e como recuperar |
| --- | --- |
| Compradora · personalize uma camisa e encontre o recibo | Na [central](http://central.localhost:5173/colecoes), busque `ORLA-27`, compare os dois domínios e abra a oferta da Aurora. Na [vitrine](http://aurora.localhost:5173/), **Todas as coleções** volta à central. Confira cor, guia, tamanho e estampa na prévia. Adicione ao carrinho e escolha retirada. Revise e confirme o pedido. Use **Emitir cobrança de teste** e **Simular pagamento**. Em **Meus pedidos**, confira loja, preço e pagamento. Sem resposta, use **Consultar pedido**. Se perdeu a resposta da emissão, use **Conciliar cobrança** antes de pagar. [Pedido](pedidos.md) |
| Operadora da confecção · prepare as duas campanhas | Em `/painel`, confira a loja em **Gerenciar catálogo**. Compare o rascunho com a oferta pública e saia da revisão com Escape. Em `/time`, abra **Nova proposta** na conta editora de cada loja. Confira capitã, modelo, arte, preços, aprovação e prazo em **Revisar proposta**. Crie e abra a proposta. Se a resposta faltar, atualize a lista antes de criar outra. |
| Capitã · convide a atleta e resolva a disputa pela 10 | Confira o acordo no time correto e aceite a revisão exibida. Use **Convidar atleta**. Deixe a 10 preenchida sem salvar. Após a atleta salvar a 10, tente salvar a sua. Confira se o conflito preserva tamanhos e estampa. Escolha a 11 livre. Compare campo e lista. Uma proposta alterada exige nova leitura. [Elenco](elenco-web.md) |
| Compradora · monte o uniforme e localize o pedido no celular | Em **Entrar no time**, escolha a 10 nas duas camisas da Aurora, com tamanhos diferentes. Na Maré escolha goleira, camisa G, calção GG e meião P. Confira o verde por texto. Use **Salvar uniforme**, **Revisar pedido do time** e **Confirmar pedido do time**. Emita e simule o pagamento em cada campanha. Saia e localize o recibo em `/time`. Se o pagamento reaparecer ao **Atualizar campanha**, confira a referência sem pagar de novo. |
| Capitã · descubra quem ainda precisa agir | Inclua duas inscrições com a mesma camisa em um time sem exclusividade. Use a [referência de inscrição](campanhas.md) para localizar a próxima ação. Confira a mesma campanha com uma atleta e uma editora sem delegação de capitã. A lista deve ficar reservada à capitã. |
| Criação · revise uma prova criada pela capitã | Em uma campanha fictícia em que a capitã também publicou a proposta, tente aceitar a própria arte. Na conta de criação, abra o [estúdio](arte-web.md#quando-a-capitã-criou-a-arte), confira o grupo e republique a revisão. Verifique a política de aceite conjunto e a de aceite por cor em campanhas separadas. |
| Operadora e capitã · fechem a lista e aprovem a prova | A operadora soma as peças pagas por grupo e tamanho. Um kit exige três peças. Se faltar o mínimo, investigue o grupo. Use **Revisar encerramento** e **Confirmar conferência**. A capitã compara frente, costas, patrocinador, grade e revisão em **Provas de arte**. Confira também **Ver descrição**. Não aprove imagens incompletas ou descrição de outra revisão. [Arte](arte-web.md) |
| Operadora · troque o patrocinador depois da primeira peça | Em **Materiais e agenda**, selecione uma hora cheia futura disponível e libere a ordem. Imprima, inicie e conclua uma peça de ensaio. Pare a bancada, recolha as vias e use **Publicar arte** com outro patrocinador. Exija bloqueio do corte. Após novo aceite da capitã, confira a origem e registre reaproveitamento ou refação com custo. Use **Retomar ordem** e confira a nova revisão. Se perdeu a resposta ao iniciar, use **Consultar fila** e recupere o registro antes de qualquer ação física. [Bancada](bancada-web.md) |
| Operadora e compradora · resolvam uma entrega incompleta | Conclua as peças e abra `/expedicao` pelo pedido ou campanha. Confira os identificadores e simule a retirada da camisa avulsa. Despache o kit com protocolo fictício. Registre duas peças recebidas e use **Informar peça ausente** no calção. Quando ele chegar, registre o recebimento e um defeito. Confira a devolução e abra reposição. Interrompa a aba durante a correção. Ao voltar, use **Atualizar rastreio** e reconcilie a peça de origem antes de continuar. Termine a entrega uma só vez, sem nova cobrança. [Expedição](expedicao.md) |
| Financeiro da confecção · confira o acerto | Com a atribuição financeira da [Aurora](http://aurora.localhost:5173/repasses), confira a retirada e o valor liberado em **Extrato por pedido**. Simule o repasse. Após o abatimento do suporte, confira comissão e reversão antes de confirmar a diferença. Se a resposta se perder, atualize o extrato. O papel de editora sozinho não concede acesso. [Repasses](repasses.md) |
| Compradora e suporte · resolvam um abatimento | Na [central](http://central.localhost:5173/atendimento), use **Titular** e abra uma ocorrência da compra avulsa. Na sessão **Atendimento**, confira domínio, empresa e pedido. Justifique e reautentique o acesso ao caso por até cinco minutos. Simule **Novo abatimento** de R$ 30. Sem resposta, use **Conferir pedido**. Retome o estorno recusado pela referência original. Só resolva a ocorrência após baixa e sem disputa ou pendência. A titular confere a resposta e avalia a entrega. O motivo interno deve permanecer privado. Problemas de kit seguem pela expedição. |
| Plataforma · diferencie duas lojas de mesmo nome | Na [moderação](http://central.localhost:5173/moderacao), compare os domínios de Campo FC, abra a suspensão e cancele. O foco volta à mesma loja. Em **Moderar catálogo**, compare a mesma referência nas duas confecções e cancele a retenção. Se houver decisão incerta, consulte a fila. Reserve a suspensão efetiva para o [ensaio isolado](suspensao.md). Em incidente de segurança, o suporte exige verificação independente antes do acesso. |
| Compradora e moderação · decida sobre a nota | Use duas entregas concluídas. Mantenha uma nota privada e autorize a outra. Confira a [média da loja](avaliacoes.md) antes da decisão, depois da publicação e após a retenção. Repita a leitura na loja vizinha. |
| Financeiro · feche o período | No [relatório](relatorios.md), confira um intervalo com venda, estorno e custo extra. Exporte os dados fictícios, compare o total em centavos e remova o arquivo local ao terminar. A operadora de criação deve ficar sem acesso ao relatório. |

Ao final, a responsável pela loja repete sem ajuda a conferência, a identificação da revisão autorizada e a recuperação de uma pendência. Uma aba interrompida testa a retomada da tela. Para comprovar queda de processo e perda de dados, consulte separadamente os [ensaios de operação](operacao.md) e a [recuperação física](recuperacao-fisica.md).

### Conferência visual e assistiva

1. Compare cada tela com o [inventário](interface.md). Confira qual loja, peça, próximo passo e estado a pessoa identifica sem ajuda. Use as duas lojas em 320, 360, 768 e 1440 px, toque, zoom de 200%, contraste reforçado, textos longos, tela vazia e falha de imagem. Teste também entrada, convite, recuperação, diálogos e saída. Exija leitura sem depender da cor.
2. Com teclado e leitor de tela, percorra a disputa pela 10, a prova textual, os dois últimos cortes em **Pendentes** e o estorno. Repita com movimento completo e reduzido. Verifique foco visível, Escape, retorno ao comando e um anúncio por mudança. Ao retirar a penúltima peça, o foco vai à próxima. Ao retirar a última, vai a **Fila de corte**. No estorno, ouça quantia, situação e referência.
3. Confira ordem e comprovante impressos em preto e branco. Identifique revisão e peça até em uma via vencida. Reserve `./dev ui-check` para a revisão automatizada. Registre separadamente o uso de leitor real, impressão e celular físico. Os endereços locais do computador não abrem o laboratório no telefone. Sem ambiente privado validado para o aparelho, deixe essa prova pendente.

### Ficha privada e decisão

Copie apenas o modelo para um registro restrito fora do repositório. Use uma linha por tarefa. Não anexe telas de sessão, nomes, contatos, credenciais, códigos de acesso ou identificadores de pedidos.

| Data e versão | Rodada e perfil | Aparelho, leitor e movimento | Situação inicial e tarefa | Decisão esperada | Observado, tempo e ajuda | Recuperação e nova prova | Risco, função responsável e prazo |
| --- | --- | --- | --- | --- | --- | --- | --- |
| — | — | — | — | — | — | — | — |

As metas abaixo precisam ser negociadas antes da rodada. Preserve os resultados das duas campanhas separadamente.

- **Conferência.** Meça da última resposta à lista pronta. Compare campanhas de tamanho e composição próximos. Calcule `100 × (tempo anterior − tempo atual) / tempo anterior` com base positiva. Busque redução de 30% sem aumentar correções.
- **Autonomia.** Cinco pessoas distintas devem tentar escolher o kit, preencher os dados e reencontrar o pedido pelo celular. Busque quatro das cinco concluindo as três tarefas sem ajuda. Repita após ajustes.
- **Integridade.** Conte personalizações erradas, diferenças financeiras, acessos indevidos e conflitos abertos. Exija zero divergências críticas abertas.
- **Continuidade.** Apresente comissão, tarifas, suporte e custos mensais e por pedido. Compare com a solução atual. Registre se ao menos uma loja decidiu continuar nessas condições. Se o fechamento já for rápido e o retrabalho barato, reavalie o benefício.

**Interrompa imediatamente** diante de exposição entre lojas, risco de cobrança ou trabalho duplicado, saldo sem explicação, fabricação incorreta ou retomada insegura. Pare também se a pessoa pedir ou não conseguir prosseguir com segurança. Preserve as evidências mínimas em privado, contenha o risco, corrija e repita a prova. Produto e operação registram juntos se é seguro retomar e quais riscos permanecem.

Encerre as sessões e use `./dev down`. O banco permanece. Aplique o descarte combinado. Para o aceite, reúna versão, cobertura, resultados de carga e restauração, custos, suporte, pendências e decisão do piloto autorizado. Produção e cobrança real continuam sujeitas a autorização separada.
