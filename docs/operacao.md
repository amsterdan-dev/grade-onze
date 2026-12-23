# Operação da Grade Onze

## Critérios fixados antes do ensaio

A equipe técnica usa pessoas, horários de negócio e lojas fictícias. O objetivo da simulação é encontrar impedimentos à recuperação. A confecção e a pessoa que autoriza a operação ainda precisam validar as jornadas, as exceções, os tempos e o custo antes de qualquer piloto. O ambiente de demonstração tem pagamentos locais, saída de e-mail isolada e nenhum acesso a uma conta comercial.

| Marco no cronômetro | Quem confere | Evidência para seguir |
| --- | --- | --- |
| Interrupção | Operação | Iniciar contagem, bloquear escrita, filas e envios. Só avançar depois de isolar a origem e comprovar versão, arquivos e WAL |
| Retomada parcial | Atendimento e segurança | Reautenticação de controle, vínculo removido sem poder de edição, suspensão efetiva e troca do canal confirmada. Atendimento interno pode ler os recibos conferidos |
| Jornadas essenciais | Confecção e financeiro | Catálogo, pedido, estoque, ajustes e repasses conferidos. Compra sintética sem cobrança em ambiente isolado. A bancada pode avançar a peça sem dúvida de origem, uma peça sem recibo continua retida sem novo envio |
| Normalização | Expedição e operador | Exigir comprovante, conferir resultado sem segundo corte ou despacho e repetir o comando. Nenhuma pendência pode ser liberada por tempo decorrido |

A perda de dados considera o último ponto verificável comum. A contagem do tempo de recuperação inclui espera pelo operador, isolamento, reconstrução, conciliação e conferência das jornadas. Os tempos de máquina medem somente as partes executadas. Nenhum ensaio isolado substitui o aceite ou mede a disponibilidade de um mês. Se faltar uma prova, o fluxo afetado continua fechado e o operador registra o desvio.

## Como decidir o que pode voltar

```mermaid
flowchart TD
    incident["Identificar a perda e marcar a hora"] --> loss{"Uma campanha ou a instalação?"}
    loss -->|Campanha| aux["Abrir cópia auxiliar e comparar uma loja"]
    aux --> match{"Versão e dependências conferem?"}
    match -->|Sim| repair["Aplicar reparo auditado e confirmar a venda posterior"]
    loss -->|Instalação| isolate["Isolar origem, pausar tráfego e saídas"]
    isolate --> common{"Isolamento e ponto comum comprovados?"}
    common -->|Sim| restore["Restaurar em rede fechada"]
    restore --> reconcile["Revalidar acessos, pagamentos, bancada e despacho"]
    reconcile --> ready{"Jornada conferida e autorizada?"}
    ready -->|Sim| release["Liberar gradualmente e monitorar"]
    match -->|Não| hold["Conter a operação afetada e acionar o responsável"]
    common -->|Não| hold
    ready -->|Não| hold
```

## Diagnóstico de uma loja

O ponto de partida é um clone limpo, com Git e Docker Compose conforme [desenvolvimento](desenvolvimento.md). No Windows, troque `./dev` por `.\dev.cmd`. Use a primeira sequência no ambiente local do projeto.

```sh
./dev doctor
./dev up
./dev probe
./dev signals
```

Depois que o Compose confirma os serviços, `./dev up` aguarda até 60 segundos pela API e pelas duas vitrines. A sonda parte de um contêiner separado. Exige HTTP 200 em `/ready` e na página inicial de cada loja. Na vitrine, confere se o atributo `data-store` do elemento `main` renderizado contém o host esperado. Renomear a loja preserva essa identificação.

Cada rodada imprime o resultado dos três destinos, com intervalo de um segundo antes de repetir e cinco segundos de espera por operação de rede. A inicialização só anuncia os endereços quando todos passam na mesma rodada. Se o prazo terminar, preserve a saída desde a primeira falha, examine os serviços e use `./dev probe` para repetir uma única rodada. A sonda avulsa devolve código 1 se algum destino falhar.

Para conferir a experiência completa, execute [as jornadas no navegador](entrega.md#reproduzir-uma-falha) e a compra de controle. Para um serviço real, mantenha também uma sonda em infraestrutura independente, responsável por TLS, DNS e ausência de resposta mesmo sem pedidos. Uma pane na máquina pode derrubar as três sondas locais de uma vez.

`./dev signals` lê os dois minutos anteriores dos processos de API e trabalhador. Use após o primeiro pulso da fila. O comando devolve código 1 e indica a área responsável se houver alerta. O relatório só aceita operações e desfechos definidos no código. Um intervalo sem vendas aparece como **sem amostra**. Compare os sinais com a revisão em uso, o período de tráfego e o histórico da ocorrência.

| Sinal ou alerta | Impacto e responsável | Primeira ação e condição de retorno |
| --- | --- | --- |
| Compra abaixo de 99,9% ou concentração de recusas | Produto e API. Uma loja pode estar recusando pedidos válidos | Confira host, sessão, estoque e elegibilidade do simulador. Repita a intenção original no laboratório. Se pelo menos dez pedidos forem recusados e as recusas representarem metade ou mais das tentativas, investigue também a configuração |
| p95 acima de 400 ms no catálogo ou 900 ms no pedido | API. O cliente pode repetir uma operação lenta | Compare conexões, contenção e plano de consulta. Preserve a chave original. Confronte o tempo interno com o [ensaio HTTP](carga.md) |
| Pulso ausente, falha de leitura ou tarefa vencida há mais de 120 s | Operação. Uma fila parada pode esconder entregas | Confira saúde do trabalhador, revisão, permissão da rotina e conexão. Só repita depois de examinar a [posse da tarefa](tarefas.md) |
| Tarefa retida ou tentativas esgotadas | Suporte e operação. Há risco de repetir efeito fora do banco | Localize o recibo e a autorização atual. Liberar uma nova tentativa exige decisão do responsável pela obrigação |
| Falha no provedor, pagamento incerto, retenção financeira ou aviso atrasado | Financeiro. Um lançamento pode existir fora da loja | Suspenda novo envio, compare conta, pedido, tentativa, valor e movimento. Siga a [conciliação](recuperacao-financeira.md) até explicar a diferença |
| Ponto comum com mais de 15 min ou desconhecido | Operação. Pedidos e decisões recentes podem se perder juntos | Suspenda a promoção e o fluxo afetado, inspecione a cadeia e as versões, registre a última posição confiável. Acione o responsável se a transferência ameaçar a margem antes do limite |

O [instrumento de diagnóstico](../api/src/marketplace/observability.py) cria spans de OpenTelemetry e projeta eventos JSON em saída padrão. O traço relaciona serviço e integração. Uma referência restrita derivada de UUID interno permite investigar repetições da mesma tarefa ou tentativa. Ela não é um rótulo de métrica. Os agrupamentos usam operação e desfecho. O caminho bruto, o texto da exceção, a URL, os identificadores da loja e da pessoa, cabeçalhos, arquivos e corpos de mensagens não vão para o evento. Restrinja o acesso ao canal de logs e trate referências derivadas como dados operacionais privados. A configuração local dispensa coletor e assinatura paga.

O denominador da compra exclui recusas comerciais presumidas. Limitação de taxa, tempo esgotado e falhas de servidor contam como falha. Um conflito de configuração pode parecer recusa comercial. Por isso há um alarme separado para recusas em massa. O p95 do relatório usa a amostra de respostas elegíveis no servidor, pelo posto inteiro imediatamente acima de 95% do tamanho. No ensaio de carga o relógio parte do cliente e mede a requisição HTTP.

O trabalhador observa a fila antes de drená-la. A rotina financeira conta saídas incertas e retidas em separado. Uma falha na coleta encerra apenas a consulta de diagnóstico. Os avisos do simulador são aplicados na transação do próprio comando. O alerta observa erro de aplicação ou menos de 99% concluídos em 120 s. Um aviso externo durável ainda exigirá comparar a hora do recebimento persistido com a confirmação da aplicação. A duração de um span isolado não comprova o commit. O fechamento do dia continua em [financeiro](financeiro.md#fechamento-do-dia).

## Disponibilidade e perda tolerável

Em dez mil tentativas válidas por mês, 99,9% permitem dez falhas. Se uma pane afetar uma tentativa por minuto, duas horas sem serviço podem gerar 120 falhas. Isso excede o orçamento em 110 tentativas. Com esse fluxo e sem falha anterior, o orçamento acaba em dez minutos. Em uma final de campeonato, use a curva real por minuto e inclua os clientes que sequer conseguem conectar. A medição da compra precisa da sonda externa para distinguir ausência de procura de uma loja fora do ar.

As referências de 15 minutos de perda de dados e duas horas de retomada são metas de recuperação. Antes de oferecer um compromisso mensal, a confecção precisa informar os picos e estimar a perda por pedido. A operação deve cotar um destino de espera independente, ensaiar uma troca mais rápida ou renegociar os objetivos. Uma medição de trinta minutos não permite afirmar disponibilidade de trinta dias.

## Preparar a cópia e recuperar

1. Separe por ambiente o repositório de cópias, o inventário de versões e a autorização de leitura. Preserve a revisão do banco, o par de imagens, os digests do contrato, políticas de rede, configuração por nome e instruções de recuperação das chaves. Guarde os valores em cofre separado. A operação de cópia só precisa gravar novos objetos. A recuperação precisa de leitura autorizada e auditável.
2. Como política inicial para cotação, faça base diária, retenha 30 dias de bases, WAL contínuo e versões de cada arte ligada a um ponto retido. Conserve também os segmentos necessários desde o início da base mais antiga. Só expire uma cadeia depois de ensaiar a base seguinte e conferir as obrigações de retenção com a loja. Proteja cópias e trânsito. Na rotação, escreva com a chave nova, prove a leitura das duas gerações em ambiente isolado e retenha a anterior enquanto uma cópia depender dela.
3. Meça a idade do ponto mais recente já confirmado **fora** do servidor. Um exemplo de orçamento é reservar até cinco minutos para fechar o segmento em baixo volume, cinco para enviar e verificar e cinco para detectar falha e agir. Ensaie `archive_timeout` e meça armazenamento e transferência antes de fixá-lo. Avise ao chegar a dez minutos sem avanço. Uma data de alteração recente no destino não comprova a continuidade.
4. Durante a perda, abra um registro de incidente, marque o horário UTC e contenha tráfego, escrita, trabalhadores e saída. Confira primeiro o [isolamento da origem](isolamento.md). Em falha de apenas uma loja, preserve as demais em funcionamento e use o procedimento seletivo abaixo.
5. Em instalação descartável, confira a base com `pg_verifybackup`, a sequência de WAL, as versões das artes e os recibos externos. Recupere o último ponto comum e compare chaves, revisões, permissões, estoque, obrigações e saldos. O [guia de recuperação pontual do PostgreSQL](https://www.postgresql.org/docs/current/continuous-archiving.html) orienta os parâmetros do servidor auxiliar.
6. Antes de liberar, revalide [acessos e canais](recuperacao-acessos.md), [pagamentos](recuperacao-financeira.md) e [peças e remessas](recuperacao-fisica.md). Faça uma compra sintética sem serviço externo. Registre o resultado de cada jornada, hora de liberação parcial, tempo até as essenciais, pendências e normalização. Exija a decisão do operador autorizado. Repita a prova a cada trimestre e depois de alterações no banco, arquivos, identidade ou integração.

## Reproduzir a perda sem usar um cliente real

`./dev restore-test` exige o histórico de Git da fundação. Ele prepara um PostgreSQL descartável, mede o [bloqueio da migração](entrega.md#i7--migração-sob-disputa), cria uma base física e usa um ponto anterior aos dados da integração. No relógio fictício são 09h50. Depois registra as operações das lojas e o ponto das 10h00. As mudanças das 10h08 pertencem à janela perdida às 10h12. O ensaio usa redes internas, simuladores e arquivos temporários no mesmo Docker. A existência de uma cópia privada em outro local, a custódia das chaves e o tempo de transferência real seguem pendentes.

O [inventário](../scripts/recovery/archive.sh) verifica os nomes de WAL exigidos pelo intervalo de posições e as duas faces de cada versão aprovada, inclusive quando a grade muda. Hoje as artes são renderizadas a partir de regras do banco. O ensaio materializa os SVGs para exercitar a perda de uma versão. Se a cópia de uma revisão sumir ou receber os bytes de outra, a recuperação das 10h00 falha. A prova também retira um segmento intermediário mantendo os seguintes. O ponto anterior fica a 22 minutos da perda e exige escalonamento. A cópia íntegra fica a 12 minutos. Se não houver ponto comprovável, mantenha a retomada bloqueada.

O relógio de perda é simulado. O de execução mede tempo transcorrido. A referência de produção precisa incluir a espera pela pessoa responsável, a construção da infraestrutura substituta e a disponibilidade de cópias remotas. O laboratório não envia alerta a uma central externa.

## Recuperar uma campanha sem desfazer uma venda

O [ensaio seletivo](../scripts/recovery/selective.sh) perde uma revisão de proposta da Aurora enquanto a Maré conclui uma venda. A revisão vem do auxiliar e precisa corresponder a loja, campanha, versão, autora e conteúdo conferidos. A transação trava a decisão e verifica se a campanha avançou. Uma divergência barra o reparo e exige nova análise. Só a proposta ausente pode ser reinserida. A operação registra o executor, o instante e a identidade do conteúdo. Ao repetir, o recibo e o material precisam continuar iguais.

No ensaio autorizado, compare também o estado atual das inscrições, das artes, dos acessos, dos saldos, do estoque e das filas. A venda posterior à cópia precisa sobreviver, inclusive se o simulador responder com atraso. Conserve o histórico da loja afetada e o recibo da autorização fora da área de reparo. Os comandos de injeção de falha e as tabelas auxiliares existem apenas no ambiente descartável.

## Atualizar e reverter

A [verificação das imagens](entrega.md#transporte-e-verificação) precisa anteceder qualquer migração. A API e o trabalhador compartilham digest. O frontend é conferido no mesmo manifesto. Sem tráfego da candidata, preserve a versão saudável se a migração esperar além do limite ou o frontend não estiver pronto. Depois da primeira escrita, siga a [reversão pós-compra](reversao.md). Preserve o banco e a mensagem. Uma API que inicia pode ainda não compreender o novo pedido.

A revisão 0035 acrescenta dois índices e rotinas de leitura restritas. A 0036 inclui o cadastro explícito do laboratório. A [0037](decisoes.md#adr-048--dia-de-confirmação-da-devolução) corrige o corte UTC de uma devolução confirmada depois da resposta incerta. As revisões 0038 a 0040 registram [exportações financeiras](relatorios.md), [avaliações](avaliacoes.md) e [autoria das provas](arte-web.md). A [0041](../api/migrations/versions/0041_movement_identity.py) exige o mesmo valor e identificador em avisos repetidos de uma movimentação. Voltar à API anterior conserva as revisões aditivas. O ensaio de reversão autoriza somente o fluxo que foi reproduzido. Uma versão sem a conferência de autoria na interface não pode operar o estúdio. Mantenha a criação suspensa até instalar a correção e revalidar a fila. Para investigar a consulta das tarefas retidas, o [perfil de consulta](../scripts/recovery/queue.sql) prepara 100 mil linhas temporárias, das quais cem estão retidas. Ele compara o plano aquecido, o índice parcial e o retorno ao plano anterior. O volume, o cache e a distribuição são artificiais. Compare os blocos lidos e a mudança de plano antes de extrapolar o tempo observado.

## Conferir permissões, avaliações e exportações após a recuperação

O [ensaio de restauração](../scripts/restore.sh) compara a autorização de criação, o escopo de moderação e os registros de avaliações, decisões e exportações. A conferência usa o resumo das tabelas em ordem estável. Não copie as linhas para os logs.

- Cada avaliação encaminhada precisa da escolha explícita da titular. O recibo referencia a revisão vista pela operadora. Uma nota na revisão 3 precisa de comprovantes das revisões 1 e 2 na mesma loja.
- A restauração invalida as sessões e os desafios de moderação ainda abertos. Os recibos permanecem. Reconfira as permissões vigentes fora da cópia antes de retomar.
- Confronte a autorização da criação e o diário das artes com os materiais na bancada. Uma divergência bloqueia novos cortes. A conta de criação recebe apenas totais por componente e tamanho.
- O registro de exportação permite conferir quem solicitou o arquivo e a revisão. Para gerar outro CSV, confira o período na conta financeira da loja e obtenha nova autorização. O sistema não recupera cópias baixadas para a máquina da pessoa.

Se faltar uma decisão, houver uma nota sem autorização, um recibo em loja diferente ou permissões divergentes, preserve a cópia em isolamento e identifique o último ponto íntegro antes de repetir o ensaio.
