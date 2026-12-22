# Execução do Grade Onze

Construir uma jornada por vez. Uma entrega começa quando suas dependências estão verificadas. Registrar a evidência no PR e manter os procedimentos que permitam reproduzi-la aqui.

| Entrega | Resultado que encerra o ciclo |
| --- | --- |
| 01 · Fundação | Vitrine e edição autenticada da loja, contrato gerado e entrega reproduzível |
| 02 · Duas lojas | Isolamento, papéis, catálogo e moderação |
| 03 · Venda direta | Carrinho, checkout, cobrança e conciliação por vendedor |
| 04 · Time | Campanha, escalação e regras por grupo |
| 05 · Fábrica | Aprovação, capacidade e ordem identificada por peça |
| 06 · Pós-venda | Expedição, correções e devoluções |
| 07 · Operação | Ensaios de atualização, perda, recuperação e suporte |
| 08 · Piloto e aceite | Evidências do piloto autorizado e limitações conhecidas |

## Fundação

- [x] 01.1 · [Vocabulário e responsabilidades](dominio.md), repositório público e proteção da base. A referência inicial é o commit vazio `60eb9d3`. A regra ativa está registrada em [ruleset-main.json](../.github/ruleset-main.json).
- [x] 01.2 · PR em rascunho, Docker, scripts, dependências fixadas, fronteiras e estudos das três interfaces.
- [x] 01.3 · Plataforma, TDD, isolamento, edição concorrente, OpenAPI e primeiro ensaio de restauração.
- [x] 01.4 · Cliente Orval, vitrine SSR, edição e demonstração do contrato nos dois lados.
- [x] 01.5 · CI obrigatória, squash e verificação do SHA integrado em ambiente isolado.
- [x] 01.6 · Repetir o fluxo protegido em toda alteração posterior.

## Proteção da base

Modo individual com um mantenedor disponível, zero aprovações humanas exigidas e nenhuma exceção ao fluxo por PR. A primeira referência foi criada sem arquivos. Antes do primeiro squash, exigir os checks reais com a origem correta, a branch atualizada e as conversas resolvidas. Os resultados precisam ser conferidos no servidor.

Em equipe, exigir uma aprovação independente, descartar aprovações antigas e exigir a revisão especializada aplicável. O primeiro PR tem revisão manual porque o arquivo de responsáveis ainda não está na base. No próximo elegível, conferir solicitação e bloqueio até aprovação. Se houver um terceiro participante, testar que uma aprovação comum não substitui a especializada. As tentativas deliberadas de falha usam repositório descartável autorizado.

## Diário de execução

A sequência aprovada é a da v017. A v018 acrescenta a [economia de minutos no GitHub Actions](entrega.md#economia-de-minutos) à 01.6. A execução começou no [PR de fundação](https://github.com/caranguejo-mg/grade-onze/pull/2). Cada PR seguinte registra a base, as verificações e a revisão incorporada.

| Item | Situação e prova |
| --- | --- |
| 01.1 | Verificado. Base sem arquivos em `60eb9d3`, regra ativa, PR obrigatório. [Mapa de contextos](dominio.md) em `06a4bc2` |
| 01.2 | Verificado em Linux x86-64 com `./dev up`, `./dev check` e `./dev down`. [Ensaio T10](desenvolvimento.md) com `./dev up` em duas branches de ensaio. Ruff 0.17.8 → 0.17.7 → 0.17.8, clsx 2.1.1 → 2.1.0 → 2.1.1 e um registro idêntico no PostgreSQL nas três passagens |
| 01.2 | `./dev arch` cobre 7 contratos Python, exemplos válidos e inválidos nas duas linguagens e seis erros de importação simultâneos no TypeScript. `./dev check` acrescenta as três contraprovas do Vite+. [Estudos da vitrine e dos painéis](interface.md) |
| 01.3 | Verificado. [Edição da loja](lojas.md) após o ambiente de `5035362`. `./dev up` e `./dev check` conferiram duas lojas ativas e a suspensão, 17 testes rápidos Python, dois no frontend e sete de integração. A disputa retornou 200 e 412, a repetição divergente retornou 409. Contrato exportado duas vezes, sem diferença |
| 01.3 | `./dev restore-test` conferiu a cópia física, o WAL até o ponto escolhido, três lojas, três recibos e a revogação de sessões. Inicialização e conferência do auxiliar em 1 s neste ensaio local. A imagem da API importou o contrato sem root ou pytest |
| 01.4 | Verificado depois de `b5d269f`. `./dev ui-check` executou o Impeccable e cinco jornadas do Playwright, incluindo SSR e hidratação das duas lojas, conflito em duas abas, as seis precondições pelo cliente gerado, logout durante consulta e duas imagens de referência. A [revisão visual](interface.md) descreve os limites |
| 01.4 | Quatro testes Vitest, tipos, imports, `vp build` e a geração do cliente em pasta temporária passaram. Em T10, duas branches alternaram as versões 0.1.0 e 0.1.1 do contrato e as dependências de 01.2. O nome Orla 10 e a revisão 2 sobreviveram a A → B → A. As verificações do contrato e do cliente não identificaram diferenças em cada revisão. A volta a A foi retomada no mesmo ambiente após interrupção do processo |
| 01.5 | [Reprodução dos nove checks](entrega.md). 19 testes rápidos da API, quatro do frontend e sete com PostgreSQL. Os dois mutantes foram detectados. `./dev smoke` interrompe a migração, compara a identidade dos processos e exercita a limpeza das sessões. `./dev scan` verifica as imagens finais |
| 01.5 · I1 e I2 | [Cópia descartável](https://github.com/caranguejo-mg/grade-onze-ensaio-015/pull/1) com base vazia, push direto recusado por GH013. A [validação pulada](https://github.com/caranguejo-mg/grade-onze-ensaio-015/actions/runs/51051561863) impediu o merge. A [reposição](https://github.com/caranguejo-mg/grade-onze-ensaio-015/actions/runs/51051657949) passou. Nove checks ativos após a [primeira CI completa](https://github.com/caranguejo-mg/grade-onze-ensaio-015/actions/runs/51053619683) |
| 01.5 · T9 | No mesmo SHA `9ac7595`, o [título inválido](https://github.com/caranguejo-mg/grade-onze-ensaio-015/actions/runs/51054523049) foi [corrigido](https://github.com/caranguejo-mg/grade-onze-ensaio-015/actions/runs/51054590647) durante o E2E. Apenas a [jornada deliberadamente incorreta](https://github.com/caranguejo-mg/grade-onze-ensaio-015/actions/runs/51054458294) e o agregador falharam. O GitHub manteve o PR bloqueado |
| 01.5 · T9 | [Nova rodada da cópia](https://github.com/caranguejo-mg/grade-onze-ensaio-015/actions/runs/51055567634) em `1739563` após corrigir a jornada e esperar a saída da recuperação do PostgreSQL. Duas execuções locais independentes de `./dev restore-test` conferiram as três lojas, os três recibos e a revogação de sessões. Resultados de título e squash no [PR de ensaio](https://github.com/caranguejo-mg/grade-onze-ensaio-015/pull/1) |
| 01.5 · I5 | Depois do squash, conferir a [CI da main](https://github.com/caranguejo-mg/grade-onze/actions/workflows/ci.yml?query=branch%3Amain) e o manifesto da execução correspondente. Registrar o SHA, os digests e o resultado do ensaio no PR de fundação. A publicação de imagens não autoriza produção |
| 01.5 · correção | Squash protegido em `27fac4e`. A [CI desse SHA](https://github.com/caranguejo-mg/grade-onze/actions/runs/51056513324) passou e o publicador interrompeu a entrega antes do ensaio por falta de sessão na atestação. [Correção e reprodução](entrega.md) em PR protegido, com nova execução completa do SHA incorporado |
| 01.5 · verificado | [PR #3](https://github.com/caranguejo-mg/grade-onze/pull/3), `68aef82`. [Ensaio I5](https://github.com/caranguejo-mg/grade-onze/actions/runs/51057962660/job/157650510838) concluído com dois digests atestados. Transporte `17547056114` reutilizado na terceira tentativa. Conferência de versão e IDs na API, trabalhador, migração e SSR |
| 01.6 · verificado em modo individual | O [PR #3](https://github.com/caranguejo-mg/grade-onze/pull/3) exercitou o fluxo após a fundação. Nove checks, revisão da base, zero conversas pendentes e squash protegido. Em 22/12/2026 havia um único mantenedor com escrita. Sem responsável independente elegível, T8 fica condicionado à entrada da equipe. Repetir o [procedimento](entrega.md) em toda mudança |
| 01.6 · I5 | `./dev quality` exercita a rejeição de conjuntos mistos e o limite de repetição do envio. Repetir com as duas versões reais assim que a segunda passar em homologação. Registrar na descrição do PR os dois SHAs, os resultados e os links do Actions |
| 01.6 · revisão | `sh scripts/quality.sh` detectou dois IDs repetidos na revisão `ba347ff`. Preservados os ADRs 008 e 009 da fundação. Identidade das imagens passou a 010 e autorização das tarefas a 014, conforme o plano. A verificação exige IDs únicos |
| 01.6 · I5 verificado | [PR #4](https://github.com/caranguejo-mg/grade-onze/pull/4), `b3b4368`. [Ensaio do conjunto](https://github.com/caranguejo-mg/grade-onze/actions/runs/51062750472/job/157665771503) concluído. Os dois conjuntos reais íntegros passaram. Em comparação com `68aef82`, trocar web, API, trabalhador ou manifesto impediu a migração |
| 02 · B3 | [Prova de isolamento das tarefas](tarefas.md) a partir de `b3b4368`. Em 22/12/2026, Codex reproduziu a recusa na conclusão, a leitura após vencimento e a fila travada. Conferir `./dev unit`, `./dev integration`, `./dev restore-test` e `./dev smoke` no PR. A conciliação é simulada |
| 02 · B3 verificado | [PR #5](https://github.com/caranguejo-mg/grade-onze/pull/5) em `f48f790`. [Ensaio](https://github.com/caranguejo-mg/grade-onze/actions/runs/51067146595/job/157680531930) concluído na primeira tentativa. 25 testes rápidos de API, quatro de frontend e 13 de integração. `./dev up` preservou o banco local e confirmou os quatro serviços e as duas limpezas |
| 02 · I7 | [Migração sob disputa](entrega.md#i7--migração-sob-disputa) a partir de `f48f790`. Em 22/12/2026, Codex reproduziu a recusa de configurar o contexto ao definir a função no banco. A função passou a preservar e restaurar o contexto da transação. `./dev restore-test` registrou seis consultas, zero erros, máximo de 187,8 ms, interrupção controlada e avanço único |
| 02 · B4 e D2 | [Política de suspensão](suspensao.md) e ADR 016. `./dev unit` para a decisão sobre links, recebimento e canal de suporte. `./dev integration` para o fechamento e a reabertura do host. Pagamento na 03, resolução com a titular na 06 |
| 02 · B4, D2 e I7 | [PR #6](https://github.com/caranguejo-mg/grade-onze/pull/6) integrado em `6b89c82`. [I7](https://github.com/caranguejo-mg/grade-onze/actions/runs/51070395270/job/157689198557) registrou máximo de 184,4 ms e nenhum erro nas seis consultas. [Verificação das imagens](https://github.com/caranguejo-mg/grade-onze/actions/runs/51070395270/job/157692866868) concluída. Verificados a política e o fechamento do host. Execução financeira e suporte seguem nas entregas próprias |
| 02 · vínculos e sessão | Base `6b89c82`, 22/12/2026, Codex. A [prova de duas lojas](lojas.md) falhou sem a leitura de sessão e após devolver uma permissão de exportação revogada. `./dev restore-test` passou com 22 testes após a revisão por vínculo. `./dev ui-check` cobre a mesma pessoa nos dois hosts e uma edição que retorna depois de outra entrada. Contrato 0.2.0 e ADR 017 |
| 02 · sessão verificada | [PR #7](https://github.com/caranguejo-mg/grade-onze/pull/7), `0c94f8e`. 29 testes rápidos Python, cinco de frontend, 23 de integração e oito jornadas de navegador. [Verificação das imagens](https://github.com/caranguejo-mg/grade-onze/actions/runs/51075080398/job/157708333086) concluída |
| 02 · entrada de vendedores | Base `0c94f8e`, 22/12/2026, Codex. Dois testes de integração falharam antes das rotas e o navegador encontrou 404 antes da tela da central. [Solicitação de loja](vendedores.md), ADR 018 e contrato 0.3.0. Provar concorrência no PostgreSQL, repetição após perda do retorno e leitura do cadastro a 320 px |
| 02 · entrada verificada | [PR #8](https://github.com/caranguejo-mg/grade-onze/pull/8), `c458320`. 46 testes rápidos Python, cinco no frontend, 25 de integração e 11 jornadas do navegador. [Imagens verificadas](https://github.com/caranguejo-mg/grade-onze/actions/runs/51082605974/job/157734310217). A central respondeu no SSR e na consulta pública. As duas lojas recusaram o acesso à consulta da central |
| 02 · confirmação de contato | Base `c458320`, 22/12/2026, Codex. A prova inicial recebeu 404 em lugar da recusa de origem e o Chromium não encontrou a ação de confirmar o e-mail. [Códigos de uso único](vendedores.md#confirmar-o-contato), ADR 019 e contrato 0.4.0. Verificar o uso concorrente, a caixa fictícia e a invalidação após recuperar a base |
| 02 · contato verificado | [PR #9](https://github.com/caranguejo-mg/grade-onze/pull/9), `9b69137`. 48 testes rápidos Python, cinco no frontend, 29 de integração e 14 jornadas. [Ensaio das imagens](https://github.com/caranguejo-mg/grade-onze/actions/runs/51088544540/job/157754813611) concluído. Caixa interna sem encaminhamento externo |
| 02 · ativação simulada | Base `9b69137`, 22/12/2026, Codex. Faltava a regra de decisão. O Chromium encontrou 404 no novo endereço. [Análise local](ativacao.md), ADR 020 e migração 0007. Provar concorrência entre propostas, vínculo inativo, recuperação e vitrine independente para a segunda Aurora |
| 02 · ativação verificada | [PR #10](https://github.com/caranguejo-mg/grade-onze/pull/10), `7203416`. 49 testes rápidos Python, cinco de frontend, 33 de integração e 16 jornadas. [Imagens verificadas](https://github.com/caranguejo-mg/grade-onze/actions/runs/51093132076/job/157771735465). Revisão 0007, duas lojas locais e vínculos novos inativos |
| 01.6 · v018 | Base `7203416`. A primeira contraprova não encontrou o classificador. ADR 021 e [política de CI](entrega.md#economia-de-minutos). Conferir em PRs separados a entrega completa e um ajuste apenas no README. O segundo deve preservar a última entrega verificada |
| 02 · em andamento | Primeiro acesso da titular, convites, administração da equipe, recuperação e acesso privilegiado precedem a moderação de homônimas F6 e T4. Comprovar a compra fictícia persistida antes de ampliar o catálogo |
