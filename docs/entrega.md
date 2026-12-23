# Da primeira contribuição ao ensaio isolado

Na etapa 01.5 o destino é um ambiente efêmero, sem tráfego externo. API, trabalhador e migração compartilham uma imagem. O servidor do TanStack Start usa outra. O caminho de produção continua fechado.

## Reproduzir uma falha

Comece em um clone limpo do SHA de interesse com Git, Docker e Compose. Mantenha a referência `origin/main` atualizada. No Windows, use `.\dev.cmd` no lugar de `./dev`. A administração do GitHub é separada. Os comandos de desenvolvimento executam as ferramentas em contêineres. Os jobs de entrega também utilizam o shell, o jq e o gh fornecidos pelo runner.

| Check | Como repetir e localizar a causa |
| --- | --- |
| PR title | No PR de ensaio, edite só o título. `editar loja` falha. `feat(loja): editar o nome da loja` passa. A descrição tem ao menos quatro caracteres e o total tem até 100. Confira o resultado mais recente do mesmo SHA |
| Scope | Classifica a árvore efetiva de integração ou o push com `scripts/ci-scope.bash`. É auxiliar dos nove checks. Conferir as contraprovas em `scripts/test-ci.bash` |
| Quality | `./dev quality` verifica Ruff, mypy, Vite+, fronteiras e exemplos inválidos, scripts, workflows e destinos dos links locais. Use `./dev arch` para isolar imports. Rode `./dev fmt` à parte e revise o diff |
| Unit | `./dev unit` exibe a cobertura de ramos da API, propriedades e testes de componentes. Para isolar use `./dev test api` ou `./dev test web`. `./dev mutation` verifica onze alterações deliberadas em uma cópia temporária. As duas primeiras cobrem revisão e precondição da loja. As demais exercitam mínimo, prazo, cancelamento, aprovação da arte, capacidade, corte, atendimento, expedição e repasse. A cobertura exclui as pastas de testes e continua abrangendo os ramos do código da aplicação |
| Contract | `./dev contract-ci` valida o esquema, compara a base, reproduz o cliente, confere a tipagem e exercita B5 e T2 no navegador. Use `CONTRACT_BASE=<sha>` para repetir com a base exata do evento. Rode `./dev contract` só para uma mudança intencional e revise a diferença |
| Integration | `./dev restore-test` recria o PostgreSQL, executa disputa, repetição, permissões e restauração com WAL. `./dev integration` isola a primeira parte |
| UI | `./dev ui-check` roda Impeccable, Playwright, axe, teclado, movimento e comparação das imagens. Antes de renovar referências, confronte a divergência com a [revisão visual](interface.md) |
| E2E | `./dev e2e` cobre as duas lojas, SSR, hidratação, concorrência e a resposta atrasada após logout. Para `ENOTFOUND`, confira os dois hosts locais em `compose.ci.yaml` e a rede compartilhada pelo navegador e pela web |
| Build and smoke | `./dev smoke` exporta, remove a referência local, recarrega e inspeciona cada imagem. A migração abortada precisa deixar zero tabelas. A segunda partida deve criar a revisão esperada uma única vez. Confira o trabalhador, os dois hosts, HTTP 401 na rota privada, IDs, reinícios e sinais de saída |
| CI required | Confira [os dois escopos](#economia-de-minutos). Falha, cancelamento, resultado ausente ou dispensa indevida bloqueiam. Na main com escopo completo, confira o ID e a soma do transporte |

Se as redes automáticas do Docker se esgotarem, escolha duas faixas privadas livres para `SMOKE_DATA_SUBNET` e `SMOKE_EDGE_SUBNET`, diferentes das [redes de desenvolvimento e teste](desenvolvimento.md). A aplicação recebe TERM antes do PostgreSQL. O Uvicorn pode finalizar com 143 após o encerramento gracioso. Uma falha causa a remoção apenas dos recursos da simulação. O build usa um estágio intermediário para excluir a suíte Python porque o BuildKit do runner rejeitou `COPY --exclude`.

A primeira base não tem contrato ou revisão anterior. A comparação com o contrato passa a ocorrer a partir do segundo PR. Na restauração, o [PostgreSQL pode aceitar leituras durante a recuperação](https://www.postgresql.org/docs/current/hot-standby.html). Quando a inicialização passar e a conferência seguinte falhar, reproduza com `./dev restore-test` e confira a saída de `pg_is_in_recovery()`. O auxiliar tem até 50 tentativas para sair da recuperação antes da comparação das lojas, dos recibos e da revogação das sessões. O primeiro esquema é `0001_platform`. Ao introduzir a segunda revisão, acrescentar o ensaio com dados da primeira. Compras, lançamentos financeiros e sua recuperação começam com os módulos correspondentes.

## Proteção da main

Conferir o [ruleset versionado](../.github/ruleset-main.json) com a regra efetiva. A regra exige PR atualizado, os nove checks vindos do GitHub Actions, conversas resolvidas e squash. Não há exceção administrativa. A base vazia ainda não contém CODEOWNERS. Na fundação individual, a conferência de workflows, scripts e responsáveis é manual, com zero aprovações independentes. A mudança para equipe segue o [plano](plano.md).

No PR há apenas leitura, runners descartáveis e dados fictícios. O título entra em uma variável de ambiente. Cada workflow tem seu próprio grupo por PR. Editar o título não cancela o E2E. `PR title` verifica a conclusão explícita da validação interna. `CI required` valida os resultados do escopo selecionado. Antes de integrar, confira o SHA atual, a base, as conversas e os checks mais recentes. O squash precisa corresponder ao SHA revisado.

## Paralelismo e duração

A [decisão 027](decisoes.md#adr-027--paralelismo-e-medição-da-ci) orienta o paralelismo e a medição. Tarefas independentes podem usar cópias e sub-redes distintas. Antes do envio, reúna as alterações, atualize o cliente gerado e repita os testes afetados. A [decisão 034](decisoes.md#adr-034--agrupamento-de-prs-por-etapa) atualiza a unidade de integração.

O teste de [inventário](../web/tests/browser-partition.test.ts) descobre as três listas no próprio Playwright. Em CI, `GRADE_CI_PARTITION=ui ./dev ui-check` executa Impeccable e as comparações de `visual.spec.ts`. `GRADE_CI_PARTITION=e2e ./dev e2e` cobre as demais jornadas, inclusive as asserções de acessibilidade nas páginas. Usar uma partição com o comando errado interrompe o ensaio. Sem variável, cada comando local mantém a execução integral do Playwright. A prova de B5 e T2 também faz parte do contrato por decisão explícita.

No ambiente de manutenção com GitHub CLI e jq, use o ID de uma execução **concluída** de Verificação. Para o desenvolvimento do aplicativo, continuam suficientes Git e Docker.

```bash
mise exec -- gh api 'repos/caranguejo-mg/grade-onze/actions/runs/51132472832/jobs?per_page=100' | jq -er -f scripts/ci-timing.jq
```

O [relatório](../scripts/ci-timing.jq) recusa dados parciais, resultado misto ou falha. Admite a estrutura anterior à separação de Scope para medir a referência histórica. Registre o ID, o escopo, a duração do primeiro início ao último término e a soma dos segundos de execução. A duração inclui as esperas entre jobs e exclui a fila inicial. A soma de runners inclui simultaneidade. Nenhuma delas equivale à fatura. Na [main de referência](https://github.com/caranguejo-mg/grade-onze/actions/runs/51132472832), foram 434 s de duração e 858 s de runners. No [PR correspondente](https://github.com/caranguejo-mg/grade-onze/actions/runs/51131292399), foram 275 s e 656 s. O título é um workflow independente.

## Economia de minutos

O [GitHub contabiliza o uso do Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions) conforme o plano e o tipo de runner. Os runners padrão hospedados pelo GitHub são gratuitos neste repositório público. Em um repositório privado, a franquia mensal da conta pode acabar mesmo num plano pago. A equipe usa o mesmo fluxo nos dois casos.

| Diff efetivo | O que roda | O que fica de fora |
| --- | --- | --- |
| Só `README.md` da raiz e/ou arquivos simples como `docs/entrega.md` | `Scope` classifica. `Quality` executa `git diff --check` e `./dev docs`. O agregador confirma as provas. O título continua obrigatório no PR | Unit, Contract, Integration, UI, E2E e Build and smoke. Sem imagens, upload, atestação ou CD |
| README com uma linha em `api/`, workflow, dependência, contrato, design, script ou qualquer outra mudança | `Scope` libera `Quality` e os seis jobs em paralelo. O agregador exige a mesma classificação em `Quality` e todas as provas | A publicação é exclusiva da main protegida |

O [classificador](../scripts/ci-scope.bash) compara o SHA da base com o merge em teste e, após o squash, o SHA anterior da main com o novo. A lista vem do Git, separada por NUL, sem truncar o número de arquivos. Só entram criações e edições comuns de modo `100644`. Em `docs/`, o nome antes de `.md` admite letras ASCII, algarismos, hífen e sublinhado, sem subdiretório. Uma exclusão, inclusive o caminho de origem de um arquivo movido, uma base inválida ou um diff vazio exigem a bateria completa. Se o classificador quebrar, a validação falha.

Reproduza com `./dev docs`. A imagem Python fixada por digest valida UTF-8, links locais, ADRs, modelo de PR e marcadores de testes em volume de leitura e sem rede. Nenhum serviço da aplicação é iniciado. Para conferir a decisão do Git, use `bash scripts/ci-scope.bash "$(git rev-parse origin/main)" "$(git rev-parse HEAD)"` em um branch atualizado. O resumo do job informa `docs` ou `full`. As [contraprovas do runner](../scripts/test-ci.bash) exercitam o classificador e a [política do agregador](../scripts/ci-required.jq) com Git, Bash e jq.

Evite [pular o workflow obrigatório](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs). A proteção pode ficar aguardando um resultado. Os [jobs condicionais](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions) dispensados precisam coincidir exatamente com o conjunto previsto. Em documentação isolada, confirme na main a ausência de artefatos. Para recuperar uma versão, consulte o último manifesto efetivamente verificado. Um SHA só de documentação não tem imagem própria. O [ensaio de recuperação](reversao.md) aceita o conjunto assinado anterior quando a ponta está limpa e cada revisão posterior passou apenas por caminhos documentais permitidos. Um commit de código seguido de reversão impede esse uso.

### Registrar a entrega sem repetir a validação de título

No [PR #15](https://github.com/caranguejo-mg/grade-onze/pull/15), a edição da descrição para registrar o ensaio depois do squash acionou [mais dois jobs de título](https://github.com/caranguejo-mg/grade-onze/actions/runs/51121123416). O SHA e o título já haviam sido [validados antes da integração](https://github.com/caranguejo-mg/grade-onze/actions/runs/51118023182). Mantenha os resultados locais e os critérios na descrição original. Acrescente a prova do squash em um único comentário técnico no próprio PR integrado, identificado pelo SHA completo. Confira se o registro já existe antes de gravar e confirme o vínculo com a execução ao final.

O GitHub distingue o [evento de comentário](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment) da edição do PR. Os workflows atuais não escutam comentários. Confira se a lista de execuções do SHA da contribuição permanece a mesma após o registro. Se aparecer outra execução, investigue o evento e a revisão. A validação de título em `edited` continua obrigatória, inclusive ao corrigir o título sem outro commit.

### Acompanhar a franquia

- Semanalmente, o mantenedor consulta o uso de Actions na conta. Separe minutos de runner, armazenamento e gastos. Projete o consumo até o fim do ciclo e investigue primeiro os jobs com mais tempo acumulado ou repetições. Compare a soma das durações por job entre PRs equivalentes. A cobrança efetiva vem da conta.
- Em conta privada, confira a franquia do plano e, se autorizado, [configure alertas de orçamento](https://docs.github.com/en/billing/how-tos/set-up-budgets). Acompanhe minutos incluídos separadamente dos gastos excedentes. Antes de autorizar custo adicional, reproduza falhas localmente e corrija a causa. Sem cota, os checks continuam obrigatórios.
- Cancele execuções substituídas do mesmo PR. O título tem grupo próprio e dispensa uma nova rodada só por sair de rascunho. Mantenha o teste de mutação semanal ou manual, os limites de duração e a retenção curta. Ao reexecutar um job falho, confira se o resultado pertence ao SHA atual.

## Transporte e verificação

1. Após o squash, um push com escopo completo na main executa novamente os sete jobs. Use `./dev smoke` seguido de `./dev scan` para inspecionar os arquivos em `.local/images`. Syft gera os inventários e Grype examina os dois conjuntos. Um crítico interrompe o envio. Para cada achado, verificar o componente distribuído, impacto, correção publicada e revisão do inventário. O mantenedor de plataforma registra no PR qualquer risco residual, prazo e responsável. Não há exceção automática. O primeiro download da base do Grype usa um volume temporário.
2. O job de publicação recebe o ID e a soma de integridade do transporte da própria execução. Verifica o selo, os hashes de cada arquivo, o contrato, a plataforma, o usuário, os IDs das imagens e a revisão de origem. A contraprova de `./dev smoke` substitui o arquivo da API por outra exportação da mesma imagem e testa as recusas por SHA e manifesto divergentes. Se a main avançou, interromper e acompanhar a nova CI.
3. Apenas o publicador da main protegida no repositório oficial pode escrever pacotes e atestar digests. O [workflow reutilizável](../.github/workflows/cd.yml) publica no GHCR, conserva o manifesto e os relatórios por sete dias e o transporte por um dia. Nenhum job reconstrói a imagem recebida. Conservar no registro os digests necessários à recuperação.
4. Outro runner confere o hash do manifesto, repositório, SHA, referência, assinante e arquitetura. Baixa pelos digests, confere o Alembic e compara os IDs dos processos com os do build. O ensaio rejeita registros divergentes antes da migração. O resumo do job registra o manifesto ensaiado. Quando existir uma segunda versão legítima, misturar API e web das duas versões em ambiente descartável e confirmar a recusa antes de mudar dados ou tráfego.

O [Compose de execução](../compose.prod.yaml) complementa a base e recebe imagens por digest e configuração externa. Os dados de exemplo e a conta de preparação ficam no complemento de ensaio. Não há porta pública ou instalação em servidor. Um destino real exige provisionamento separado dos papéis, entrada HTTPS que preserve o host e direcione `/api/` à API, revisão operacional do manifesto, restauração validada e autorização própria. Em falha, preservar a versão atual. A primeira migração exige restauração ou correção pelo fluxo de PR. Nunca enviar credenciais, configuração expandida ou sessões para logs ou artefatos.

## Registro de risco da fundação

Em 22 de dezembro de 2026, as primeiras imagens incluíam achados críticos em pacotes Debian e dependências altas em ferramentas sem uso no servidor web. Após a troca das bases, a atualização dos pacotes Alpine e a retirada do npm, a varredura local registrou zero críticos e zero altos nas duas imagens. A API manteve seis médios, dois baixos e um desprezível no Python e na biblioteca SQLite. O projeto usa PostgreSQL. A web ficou sem achados nessa execução. Conferir o relatório do SHA publicado, pois a base do scanner evolui.

O mantenedor de plataforma deve rever esses nove registros até 5 de janeiro de 2027 ou antes de expor qualquer serviço, o que ocorrer primeiro. Testar correções estáveis em PR e reabrir o risco se a aplicação passar a aceitar arquivos ou consultas SQLite. A varredura não concede autorização para produção.

## Atestação sem acesso ao registro

A [primeira execução da main](https://github.com/caranguejo-mg/grade-onze/actions/runs/51056513324) publicou as imagens, mas parou na primeira atestação. O script encerrava a sessão do Docker ao sair. O [publicador de atestações](https://github.com/actions/attest) ainda precisava acessar o GHCR no mesmo job. Para reproduzir a falha, confira a revisão `27fac4e` e compare a ordem do logout com os dois passos de assinatura. Não use credenciais reais em um PR de teste.

A correção mantém a sessão apenas no runner de publicação até as duas atestações. O passo de logout executa inclusive em falha. O verificador usa outra sessão somente de leitura, encerrada no próprio script. Exigir as duas assinaturas, manifesto e ensaio aprovados no novo SHA. As imagens da tentativa sem atestação não estão homologadas.

## Agrupamento por etapa

A meta da v020 é um PR para o trabalho compatível restante da etapa. Aceitamos uma revisão maior para acelerar a entrega e reduzir esperas repetidas. Comece pelo diário e liste as jornadas, sua ordem, as dependências, os critérios e como recuar. Comprove cada comportamento em commits pequenos e mantenha um único PR com as provas de cada jornada. Inclua as decisões e a atualização do diário nesse conjunto.

Uma dependência interna pode ser verificada localmente se o plano permitir. Se houver exigência de prova prévia na main, autorização distinta, risco que exija retorno ou implantação independente ou trabalho sem relação com o conjunto, registre o motivo da divisão. Nunca atravesse a fronteira entre etapas antes de verificar a anterior. Todo conjunto com código segue a CI completa. Documentação isolada continua seguindo as [regras de escopo](#economia-de-minutos).

## Fluxo de cada PR a partir de 01.6

1. Confira as dependências no [diário](plano.md) e atualize a base por avanço rápido. Parta de uma branch curta. Preencha o [modelo](../.github/pull_request_template.md) com a etapa, jornadas e commits relevantes, critérios, pré-requisitos, resultados e documentos. Registre o que falhava, a correção, a revisão testada, responsável, data, comandos, limitações e como recuperar. Preserve evidências e marque explicitamente os simuladores.
2. Confira o diff e rode os comandos em um clone limpo. `./dev quality` também confere o modelo e testa o envio com um registro simulado. Atualize o diário no PR. Na revisão, compare a descrição com os resultados dos jobs. Corrija as falhas e repita antes de marcar o item como verificado.
3. Depois de sair do rascunho, confira `CODEOWNERS` na base, as pessoas com acesso de escrita e as solicitações no servidor. O PR #3 alterou arquivos cobertos. Somente a própria autoria tinha escrita e não houve solicitação automática. Com um único mantenedor, registrar revisão manual e zero aprovações independentes. Em equipe, exigir a revisão especializada no ruleset e testar a solicitação e o bloqueio na cópia autorizada. Com três participantes, provar também que uma aprovação genérica não libera o merge. Nunca aprovar o próprio PR.
4. Confira no GitHub os nove checks, a origem dos resultados, a base atual, o SHA exato, as conversas e as aprovações aplicáveis. Use squash protegido com `--match-head-commit`. No SHA incorporado, acompanhe CI e ensaio até o fim, registre a prova no PR e confira a identidade do conjunto antes de avançar.

### Se o GHCR responder `unknown blob`

Na [entrega de 68aef82](https://github.com/caranguejo-mg/grade-onze/actions/runs/51057962660), os envios da API e da web falharam em tentativas diferentes. Repetir o mesmo transporte funcionou. O publicador agora espera 5 e 10 segundos entre até três envios da mesma referência somente para essa mensagem. Outro erro, inclusive recusa de acesso, interrompe imediatamente. Persistindo a falha, confira o SHA da main e a validade do transporte. Use `gh run rerun ID --failed` no mesmo fluxo se a revisão ainda for corrente e o artefato estiver disponível. Não aprove imagem sem as duas atestações. O ambiente em serviço fica intacto.

### Prova com dois conjuntos homologados

Guarde os dois relatórios de entrega e confira as respectivas somas do manifesto registradas nos PRs. Na cópia descartável, carregue `. ./scripts/guard.sh`. Use os valores `api` e `web` do manifesto A como os dois primeiros argumentos de `require_images`. Os três seguintes representam API, web e trabalhador do candidato. Cada chamada de recusa precisa de um subshell porque a função encerra o processo em divergência.

```sh
(require_images "$api_a" "$web_a" "$api_a" "$web_b" "$api_a")
(require_images "$api_a" "$web_a" "$api_a" "$web_a" "$api_b")
(require_same "$hash_a" "$hash_b" manifesto)
(require_images "$api_b" "$web_b" "$api_b" "$web_b" "$api_b")
```

Exigir falha nas três primeiras e sucesso na última. O verificador real compara os arquivos de digest com o manifesto selado antes do download e da migração. Verifica ainda as atestações e os IDs de configuração em execução. Essas verificações não autorizam tráfego real.

## I7 · Migração sob disputa

A primeira alteração da estrutura de uma tabela existente é a adição do motivo de suspensão na revisão `0003_suspension`. Para repetir a disputa, execute `./dev restore-test` no clone com histórico. Se o Git não contiver `f48f790` em um clone raso, use `git fetch --unshallow origin`. A CI do job Integration obtém o histórico. A construção da versão anterior usa o Dockerfile e os arquivos do Git desse commit, com as dependências fixadas. Nenhuma porta é publicada.

1. Preparar `0002_tasks` com dados fictícios e iniciar a API anterior. Aquecer as duas vitrines. Conferir que não existe API candidata recebendo tráfego.
2. Manter `ACCESS SHARE` em `store_hosts` e iniciar a migração em processo separado. Esperar pelo pedido de `AccessExclusiveLock` ainda não concedido em `pg_locks`. Disparar seis consultas HTTP distribuídas entre Aurora e Maré.
3. Esperar código 75 e conferir que nem a revisão nem a coluna mudaram. A meta deste ensaio local é zero erro e menos de 400 ms **em cada consulta**. É uma verificação curta do bloqueio. O ensaio de capacidade com catálogo e a janela operacional da entrega 07 continuam pendentes.
4. Liberar a transação, executar a correção e repetir a mesma migração. Conferir o identificador da versão e a transação que gravou a linha de `alembic_version`. A segunda passagem não deve gravar outra versão. Consultar ambas as lojas com o processo anterior. Só depois seguir com a integração e a restauração.

O lançador de migração limita a operação a 20 s no contêiner Linux. Na transação, o PostgreSQL limita a espera por bloqueio a 180 ms, uma instrução a 5 s e a transação a 15 s. São limites do ensaio inicial, sujeitos à medição em dados representativos. Consulte os [tempos do PostgreSQL](https://www.postgresql.org/docs/current/runtime-config-client.html) e os [bloqueios de tabela](https://www.postgresql.org/docs/current/explicit-locking.html).

Em caso de disputa, manter o conjunto anterior sem promover os novos processos. Verificar a revisão e identificar o responsável pela transação em andamento. Não encerrar sessões alheias. Repetir após a liberação. Um timeout durante o commit exige verificar o estado persistido antes de agir. Se já houver uma suspensão, preservar o motivo e as revogações na volta da aplicação. Suspender novas decisões de moderação até a confirmação da versão compatível.

## Entrega 07 e recuperação

A verificação do conjunto inclui a [contraprova I5 e a reversão após a primeira escrita](reversao.md#correção-pelo-fluxo-protegido). A API pode conservar a mesma versão de contrato e receber outra revisão de banco. Use o SHA do squash, o manifesto selado, a revisão do Alembic e os digests dos processos para identificar cada entrega.

O job Integration mantém os ensaios de migração e recuperação no mesmo banco descartável. A [carga de trinta minutos](carga.md) e o ensaio de duas entregas assinadas ficam fora do gatilho a cada PR. O ensaio de carga consome uma janela e uma máquina controladas. A comparação de versões assinadas também exige que o CD da nova revisão esteja concluído. Os nove checks protegidos continuam obrigatórios. Mantenha as evidências operacionais com a revisão verificada.

Uma falha de disponibilidade pode não produzir erro no banco. Consulte [diagnóstico e alertas](operacao.md#diagnóstico-de-uma-loja), [isolamento](isolamento.md) e [reparação seletiva](operacao.md#recuperar-uma-campanha-sem-desfazer-uma-venda) antes de liberar qualquer fluxo.
