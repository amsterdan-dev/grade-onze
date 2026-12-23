# Inventário visual

## Rotas de página

Cada linha indica quem responde pela revisão da experiência na área e qual módulo mantém a tela. A referência abre a captura de uma tarefa com dados fictícios. Os demais estados da mesma página aparecem nas jornadas e nas revisões abaixo.

| Rota | Responsável | Tarefa principal | Cenário visual | Conferência |
| --- | --- | --- | --- | --- |
| `/` | Manutenção da vitrine e do cadastro, `storefront` e `seller-intake` | Identificar a oferta da loja ou iniciar o cadastro na central | [Vitrine da Aurora](../web/e2e/visual.spec.ts-snapshots/aurora-linux.png) | Alterne entre Aurora, Aurora Norte em preparação e a central. Compare nome, domínio e destino do botão principal. |
| `/atendimento` | Atendimento, `support` | Acompanhar uma compra ou atender uma ocorrência autorizada | [Pedido da titular](../web/e2e/visual.spec.ts-snapshots/atendimento-320-linux.png) | Distinga pedidos homônimos, solicite acesso temporário como agente e confira o retorno do foco à fila. |
| `/colecoes` | Catálogo da plataforma, `marketplace` | Encontrar uma camisa e chegar à loja que a vende | [Busca na central](../web/e2e/visual.spec.ts-snapshots/colecoes-1440-linux.png) | Compare o preço da Aurora com o da Maré e confira o código exato na loja de destino. |
| `/expedicao` | Logística, `fulfillment` | Conferir as peças e registrar a saída do lote | [Expedição de campanha](../web/e2e/visual.spec.ts-snapshots/expedicao-320-linux.png) | Compare a peça impressa com a tela. Tente despachar o pacote incompleto e verifique a pendência. |
| `/loja` | Venda direta, `shop` e `orders` | Personalizar, pagar no simulador e localizar o pedido | [Camisa na Maré](../web/e2e/visual.spec.ts-snapshots/venda-direta-320-linux.png) | Confira a identificação da loja, o guia, a estampa e o total. Retome uma confirmação interrompida sem comprar outra vez. |
| `/moderacao` | Operação da plataforma, `moderation` | Conferir o alvo e decidir com a chave de acesso | [Suspensão entre homônimas](../web/e2e/visual.spec.ts-snapshots/moderacao-suspensao-320-linux.png) | Inverta a fila, confirme o domínio no diálogo e use Esc. Confira o foco e o recibo de uma decisão enviada. |
| `/painel` | Administração da loja, `edit-store-name`, `team-access` e `catalog` | Gerir a equipe e publicar uma oferta | [Catálogo da editora](../web/e2e/visual.spec.ts-snapshots/catalogo-aurora-linux.png) | Compare edição e leitura. Confira a revisão do rascunho, o preço publicado e o que desaparece após sair. |
| `/primeiro-acesso` | Identidade da loja, `account-access` | Aceitar o convite da loja correta | [Convite da equipe](../web/e2e/visual.spec.ts-snapshots/equipe-320-linux.png) | Verifique o endereço da Aurora Norte, a opção de equipe e os campos vazios antes de preencher. |
| `/recuperar-acesso` | Identidade da loja, `account-access` | Solicitar o código e trocar a senha | [Nova senha](../web/e2e/visual.spec.ts-snapshots/nova-senha-320-linux.png) | Use a União Vale, volte com o código e confira o erro de expiração sem expor a conta. |
| `/repasses` | Financeiro, `settlements` | Reconstituir o saldo e conferir o repasse | [Extrato da loja](../web/e2e/visual.spec.ts-snapshots/repasses-1440-linux.png) | Compare os centavos de cada lançamento com o saldo líquido e confira a data de corte. |
| `/time` | Encomendas, `campaigns`, `artwork` e `factory` | Montar o elenco, conferir a arte e produzir o lote | [Lista de uniformes](../web/e2e/visual.spec.ts-snapshots/elenco-320-linux.png) | Como atleta, dispute um número. Como capitã, confira as duas faces da arte. Como operadora, localize a última peça. |

O arquivo `__root.tsx` fornece o documento, a navegação e as mensagens compartilhadas. Ele envolve as páginas e não tem endereço próprio. É a única exclusão. Não há redirecionamento puro nem rota técnica com endereço separado. A mensagem de página ausente deve permitir voltar a uma área conhecida sem divulgar dados de outra loja.

### Perfis, diálogos e recuperação

- Na raiz da central, confira cadastro, protocolo e confirmação de contato com os [dados de inscrição](../web/e2e/sellers.spec.ts). Nas lojas, confira preparação, falta de imagem e revisão da compra de demonstração. Em Coleções, simule a consulta lenta, remova o filtro sem resultados e tente novamente após falha.
- Em `/painel`, abra os diálogos de equipe e publicação. Compare a permissão de leitura com a de edição, o aviso de conflito e a saída em outra aba. Use as jornadas de [convite](../web/e2e/enrollment.spec.ts) e [recuperação](../web/e2e/recovery.spec.ts) para revisar os avisos transacionais e seus destinos. Use somente a caixa de teste.
- Em `/loja`, comece por `?camisa=ORLA-27`. Revise o diálogo de entrada, a indisponibilidade de uma variante, o painel do carrinho e a [volta ao pedido](../web/e2e/orders.spec.ts). Confira os estados de revisão, pedidos pessoais e vendas da loja com [recibos fictícios](../web/e2e/order-view.mjs). O resumo de entregas pertence à loja. A [jornada de avaliações](../web/e2e/ratings.spec.ts) cobre a autorização da titular em Atendimento, a moderação por chave, a retenção e o erro na consulta pública.
- Em `/time`, use o parâmetro `campanha` da [escalação](../web/e2e/roster-view.mjs) e do [ateliê](../web/e2e/workshop-view.mjs). Reveja a proposta, o convite, a escolha da atleta, a cobrança simulada, a aprovação da capitã e o painel da confecção. Confira conflito de número, imagem atrasada, revisão perdida e lote bloqueado.
- Em `/expedicao`, compare `kind=campaign` da [remessa fictícia](../web/e2e/fulfillment-view.mjs) com `kind=order` da [compra avulsa](../web/e2e/fulfillment.spec.ts). Use o identificador daquele ensaio. Confira impressão, confirmação e retorno após falha. Em Repasses, compare [saldo e pendências](../web/e2e/settlements-view.mjs) nos dois tamanhos de tela.
- Nas filas privadas, reveja a ausência de resultados, a falta de permissão, o vencimento da sessão e a decisão sem resposta. Confira os diálogos de [moderação](../web/e2e/moderation.spec.ts), o [painel lateral do pedido](../web/e2e/support-view.mjs), o bloqueio da cobrança e o retorno do foco ao item correto.

### Conferência em cada PR

No PR, identifique as rotas afetadas, os perfis e os estados que mudaram. Registre o resultado da comparação antes e depois, inclusive para diálogos, painéis, mensagens e erros. Confira teclado, nomes acessíveis, movimento reduzido e a retomada da tarefa. Descreva separadamente o que depende do [piloto humano](piloto.md).

`./dev docs` executa as [contraprovas](../scripts/test_route_coverage.py) e compara as declarações das páginas, os identificadores da árvore do TanStack Router e esta matriz. O [verificador](../scripts/route_coverage.py) exige os cinco campos e uma captura existente do [ensaio visual](../web/e2e/visual.spec.ts). A mesma conferência antecede `./dev ui-check` no job UI e faz parte de `./dev check`. Para acrescentar uma página, atualize a árvore pelo gerador, teste o cenário com dados fictícios, revise a imagem e acrescente a linha correspondente. A inspeção dos estados internos continua fazendo parte da revisão do PR.

## Estudos iniciais

Os estudos em [HTML e CSS](../web/studies/index.html) usam conteúdo fictício. As imagens ilustram o destino de cada área. As funções comerciais e operacionais entram nas entregas do [plano](plano.md).

| Estudo | Desktop | Celular | Pergunta da revisão |
| --- | --- | --- | --- |
| Vitrine | [1360 px](estudos/loja-1360.jpg) | [390 px](estudos/loja-390.jpg) | Qual peça, de qual clube, a que preço? |
| Confecção | [1360 px](estudos/fabrica-1360.jpg) | [390 px](estudos/fabrica-390.jpg) | Qual o acabamento da peça 10 e quantas estão pendentes? |
| Plataforma | [1360 px](estudos/plataforma-1360.jpg) | [390 px](estudos/plataforma-390.jpg) | Qual das duas lojas Aurora está em análise? |

## Revisão 01.2

- Chromium em contêiner com Playwright 1.66.1. Em 320, 390 e 1360 px, as duas fontes locais carregaram, apenas a seção selecionada ficou visível e a página coube na largura. Conferência visual em 390 e 1360 px.
- A vitrine mantém o escudo em destaque e reúne descrição e preço antes da fotografia no celular. Ampliamos a entrelinha para proteger os acentos. A bancada associa o total a três peças e mostra a conferência pendente. A moderação combina o endereço com o código da loja inclusive na linha selecionada.
- Impeccable 4.13.16 em `./dev check`. Corrigimos os rótulos pequenos, os recuos nas linhas, a ordem dos títulos e o tom do fundo. A revisão estática terminou com zero ocorrências bloqueantes. Mantivemos o aviso sobre as listras pela relação com a costura da camisa e seu uso restrito a um único detalhe de seção.
- O detector usa apenas padrões de texto em parte dos arquivos CSS e TS. Repetir no produto rodando, medir a área principal, verificar foco e teclado, zoom, leitor de tela, axe e os dois modos de movimento à medida que as ações entrarem. As propostas estáticas não comprovam esses comportamentos.

## Origem

Camisa fictícia do Aurora, criada por geração de imagem para o projeto. O escudo representa o nascer do sol sobre o mar. As [versões WebP](../web/public/images/) têm 360, 720 e 1122 pixels de largura. As fontes vêm dos pacotes Fontsource fixados no lockfile. Reservar o espaço da foto e escolher o arquivo de acordo com a largura de exibição.

## Revisão 01.4

- [Vitrine implementada](../web/e2e/visual.spec.ts-snapshots/aurora-linux.png) e [entrada do painel](../web/e2e/visual.spec.ts-snapshots/entrar-linux.png). O nome público e o vínculo com a loja vêm do servidor. As duas lojas fictícias apresentam a mesma coleção com textos próprios. A oferta comercial e o preço ainda não foram liberados.
- No Chromium, abrir as duas lojas simultaneamente e comparar HTML, hidratação e navegação. Confirmar foco por Tab e Enter, revisar a ordem de leitura, navegar em tela estreita e conferir o retorno de foco ao rascunho após uma edição concorrente. Verificar vitrine, entrada e edição com axe. O teste de regressão visual mantém a preferência de movimento reduzido.
- O detector de arquivos não cobre o DOM montado. O inicializador de navegador da CLI do Impeccable falhou com o isolamento desta máquina. O [ensaio de revisão](../web/scripts/review.mjs) recebe as páginas públicas renderizadas pelo Playwright com o CSS incorporado, sem scripts nem sessão. A vitrine e a entrada ficaram sem ocorrências bloqueantes. Permaneceu o aviso sobre as listras de costura. A prova automática não cobre a experiência real de um leitor de tela.
- A primeira integração do Nitro em desenvolvimento devolvia HTML com 404 para `/api/store`. O Nitro participa do build de produção. Em desenvolvimento, o proxy do Vite encaminha a requisição ao serviço correto. A leitura anônima do painel volta a receber 401 e exibe a entrada.
- Uma resposta privada retida em uma aba chegava depois de outra encerrar a sessão. A regressão agora exige que ambas exibam a entrada e que o campo de edição desapareça. A comunicação entre abas transmite somente que a sessão mudou.

## Entrega 02 · leitura do perfil

[Referência de Maré a 320 px](../web/e2e/visual.spec.ts-snapshots/leitura-linux.png). A tela mantém o endereço no cabeçalho azul. O olho acompanha a indicação textual de somente leitura. O painel explica a quem pedir permissão e permite visitar a vitrine ou sair. A entrada curta do texto usa Motion e respeita a preferência de movimento reduzido. O botão shadcn/ui usa a ação secundária da biblioteca e mantém o foco visível.

Na versão anterior, a pessoa autenticada sem permissão de edição voltava ao formulário de entrada e não tinha como sair. A jornada do Chromium falhou ao procurar o estado de leitura. O teste em `./dev ui-check` parte do painel de Aurora com um rascunho, visita a Maré e usa o teclado para entrar e sair. Verifica o refluxo, as regras de acessibilidade do axe e a ausência de requisição às configurações de edição da Maré. O Impeccable também examina o HTML do painel de leitura, após autenticação no ambiente descartável.

O outro cenário atrasa a resposta de uma alteração até depois da saída e de uma nova entrada em outra aba. O resultado antigo não deve substituir a mensagem ou o rascunho da nova sessão. A revisão da administração da plataforma e a prova de homônimas seguem pendentes. Esta verificação não substitui testes com leitor de tela real.

Revisão de 22/12/2026. No recorte de 320 px, conferimos a separação entre o endereço, o nível de acesso, a ação de navegar e a ação de sair. O Impeccable analisou as três páginas. Cada uma carrega a mesma folha de estilos e recebeu o mesmo aviso sobre as listras da vitrine. O detalhe de costura não ocupa a área de leitura. Mantivemos a decisão visual da fundação.

## Entrega 02 · cadastro de vendedor

Na [central a 1360 px](../web/e2e/visual.spec.ts-snapshots/cadastro-linux.png), o [molde original em SVG](../web/src/features/seller-intake/ui/jersey.tsx) ocupa a coluna escura e o formulário fica ao lado. A linha externa da camisa é traçada por Motion. A transição respeita a preferência de movimento reduzido e o desenho é decorativo. [A 320 px](../web/e2e/visual.spec.ts-snapshots/cadastro-320-linux.png), a camisa divide espaço com o título e deixa os campos ocuparem a largura disponível. Na primeira captura, o sufixo `.localhost` quebrava no meio da palavra. A revisão de 22/12/2026 reservou a largura natural do sufixo e conferiu as duas imagens novas.

A [jornada](../web/e2e/sellers.spec.ts) confere foco após endereço ocupado, edição do campo, envio com Enter e recuperação do protocolo. A confirmação recebe o foco sem repetir o e-mail. A verificação a 320 px inclui teclado, refluxo e axe. O Impeccable examina o formulário renderizado sem preenchimento. As verificações automáticas não cobrem leitura humana com tecnologia assistiva.

O [primeiro job de interface](https://github.com/caranguejo-mg/grade-onze/actions/runs/51080402487/job/157723737078) bloqueou a integração. O Impeccable interpretou o recuo horizontal em porcentagem na faixa escura como zero. Reproduzimos o aviso com o CSS serializado no Chromium e as cores resolvidas. O recuo passou a acompanhar 5% da largura da janela até o limite de 86 px do layout. O ensaio mantém o detector ativo e compara a tela com as duas imagens anteriores à correção.

## Entrega 02 · confirmação do contato

Depois do envio, **Confirmar meu e-mail** leva o protocolo para o formulário em memória. A pessoa que fechou a página pode escolher **Já tenho protocolo** no [cadastro](../web/e2e/visual.spec.ts-snapshots/cadastro-linux.png). A [tela de confirmação a 320 px](../web/e2e/visual.spec.ts-snapshots/contato-320-linux.png) apresenta primeiro o destino do envio e, depois, o campo para colar o código. O foco segue para o título ao abrir, para o campo ao solicitar o envio e para a confirmação ao terminar. A leitura do aviso de código inválido permite nova tentativa com o teclado.

A [jornada de contato](../web/e2e/sellers.spec.ts) usa a caixa fictícia e recupera o fluxo após recarregar a página. O teste inicial exigia que a sessão do navegador estivesse completamente vazia e falhou com uma entrada após a navegação. A verificação passou a procurar os valores privados no armazenamento local e de sessão, inclusive no conteúdo dos registros. Um protocolo, e-mail ou código persistido nesses locais deve reprovar o teste. As capturas mostram o formulário vazio. O ensaio inclui a ordem de tabulação, axe, movimento reduzido e o Impeccable na quinta tela.

## Entrega 02 · primeira vitrine de uma confecção

As duas lojas do ensaio se chamam Aurora. A [nova vitrine em tela larga](../web/e2e/visual.spec.ts-snapshots/preparacao-linux.png) exibe o nome, o endereço completo e o aviso de preparação. O [desenho original da prancheta](../web/src/features/storefront/ui/opening.tsx) apresenta onze camisas em um 4-3-3 e o último passe em coral. A preferência de movimento reduzido mostra o traço completo de imediato. Os detalhes são decorativos e ficam fora da árvore de acessibilidade.

[Em 320 px](../web/e2e/visual.spec.ts-snapshots/preparacao-320-linux.png), o endereço permanece junto ao nome, antes do desenho. A [jornada](../web/e2e/opening.spec.ts) verifica a resposta do servidor, a ausência de e-mail e da foto da outra loja, o refluxo e o axe. Na volta à Aurora original, a legenda e a imagem precisam aparecer. A primeira asserção de retorno encontrou o mesmo texto na descrição e na legenda. A revisão passou a localizar a legenda e a imagem separadamente.

As duas vitrines da fundação continuam usando sua coleção de demonstração. As outras lojas recebem o estado de preparação até existir a publicação do catálogo. A revisão da administração entre homônimas em F6 e T4 ainda exige demonstração própria.

## Entrega 02 · primeiro acesso

A [entrada da loja](../web/e2e/visual.spec.ts-snapshots/entrar-linux.png) indica o caminho para quem recebeu o primeiro convite. A [tela em computador](../web/e2e/visual.spec.ts-snapshots/convite-linux.png) lembra um ingresso de futebol. No lugar de uma identificação genérica da equipe, o endereço exato fica em destaque. A ilustração original do [estádio](../web/src/features/account-access/ui/stadium.tsx) usa o azul e o coral do produto. O pôr do sol se move na entrada e o título de confirmação recebe foco ao concluir. A preferência por movimento reduzido mantém ambos estáticos.

Na primeira captura a 320 px apareceram duas barras azuis nas laterais do gramado. A [versão ajustada](../web/e2e/visual.spec.ts-snapshots/convite-320-linux.png) usa a largura disponível e ancora o campo na base do ingresso. A [tela de leitura](../web/e2e/visual.spec.ts-snapshots/leitura-linux.png) explica o limite da permissão sem sugerir à titular que peça acesso a si mesma.

A [jornada no navegador](../web/e2e/enrollment.spec.ts) percorre o convite no Mailpit, a correção de senhas diferentes, a rejeição de um código inválido, o aceite e a autenticação separada. O foco retorna ao campo que precisa de correção. As referências gráficas mostram exclusivamente formulários vazios. O ensaio verifica o HTML inicial, o armazenamento do navegador, a URL, o axe e o refluxo em 320 px. Incluímos a rota no Impeccable. A validação por uma pessoa com leitor de tela continua pendente.

A primeira análise do Impeccable recusou a legenda pequena e em maiúsculas acima de **Primeiro acesso**. Removemos a legenda e aproximamos o ícone do ingresso do endereço que a titular deve conferir. A nova análise nas sete telas terminou sem bloqueios. O aviso já conhecido sobre o detalhe de costura da vitrine continua na folha compartilhada.

### Entrada da equipe

O painel oferece uma entrada para os dois convites. O grupo **Tipo de convite** usa controles de seleção nativos e conserva a navegação com as setas. A [referência da equipe a 320 px](../web/e2e/visual.spec.ts-snapshots/equipe-320-linux.png) mostra o contexto da escolha. Mudar de tipo apaga os campos e o erro anterior. A seleção fica bloqueada durante o envio. A rota é a mesma e não guarda a opção nem os segredos na URL. As jornadas usam lojas e caixas diferentes para que possam rodar em qualquer ordem.

### Recuperação de acesso

A [entrada do painel](../web/e2e/visual.spec.ts-snapshots/entrar-linux.png) separa **Esqueci minha senha** de **Recebi um convite**. No [computador](../web/e2e/visual.spec.ts-snapshots/recuperar-linux.png), a chave e o endereço da loja ocupam o ingresso à esquerda. [A 320 px](../web/e2e/visual.spec.ts-snapshots/recuperar-320-linux.png), o estádio fica acima do formulário. O atalho **Já tenho o código** abre [a segunda tela](../web/e2e/visual.spec.ts-snapshots/nova-senha-320-linux.png) sem pedir outra mensagem.

A [jornada de recuperação](../web/e2e/recovery.spec.ts) verifica foco, correção de código, movimento reduzido, largura, axe e encerramento da sessão em outra aba. Só capturamos formulários vazios. O Impeccable inclui as duas telas na revisão de dez páginas e identifica as listras da folha compartilhada, já justificadas na análise da vitrine. A revisão manual com leitor de tela continua pendente.

### Consulta da equipe

A [referência a 320 px](../web/e2e/visual.spec.ts-snapshots/equipe-chave-320-linux.png) mantém a loja e o escudo acima da confirmação. O deslocamento curto indica a abertura no próprio painel. Com movimento reduzido, a seção surge no lugar. O foco acompanha a confirmação e volta a **Gerenciar equipe** ao fechar. A imagem usa o campo de senha vazio.

A [jornada no Chromium](../web/e2e/team-access.spec.ts) usa um autenticador virtual. Confere a separação entre cadastro e consulta, axe, largura, foco, descarte da lista e recusa da resposta repetida. O cliente chama diretamente o código gerado para manter senha, desafio e lista fora do cache de consultas. O Impeccable inspeciona o formulário vazio. O aviso sobre listras se refere à textura da identidade esportiva já documentada.

### Decisões sobre a equipe

Revisão de 22/12/2026 por Codex em `/painel`, com as lojas fictícias Campeiras e União do Vale. A [referência de entrada](../web/e2e/visual.spec.ts-snapshots/equipe-chave-320-linux.png) continua sem dados de integrantes. A prova de cancelamento verifica loja e destinatária na árvore de acessibilidade e a largura do conteúdo a 320, 360, 768 e 1440 px. A conferência com um leitor de tela real permanece na revisão humana de acessibilidade.

No [painel da titular](equipe.md#decidir-pelo-painel), a numeração da equipe agrupa as ações pelo e-mail da integrante. A 320 px, os botões ocupam linhas inteiras. A revisão mantém a loja em destaque e repete a destinatária e o efeito da mudança. Remover ou transferir exige digitar o endereço da loja. A saída por **Cancelar** devolve o foco à lista. A revisão preserva o prazo da consulta inicial.

O recibo temporário mostra a referência e o resultado. Depois de transferir a titularidade, a tela de entrada recebe o recibo e o painel descarta os dados da sessão. Se a resposta se perder, a interface orienta uma nova consulta e evita repetir a escrita automaticamente. A [jornada com dois perfis](../web/e2e/team-changes.spec.ts) usa dados fictícios, movimento reduzido, axe e foco a 320 px. A prova tenta publicar uma edição com uma sessão já revogada e verifica o bloqueio da operação.

Na inspeção local de sete estados, o Impeccable encontrou duas bordas sem recuo reconhecido. Demos espaço acima da lista e explicitamos o espaçamento vertical das linhas. A segunda inspeção ficou apenas com os avisos sobre a textura listrada. A análise usou o HTML da equipe sem os endereços das pessoas, valores dos campos ou códigos dos recibos. A referência visual permanente continua limitada ao formulário vazio.

### Moderação de lojas homônimas

Revisão de 22/12/2026 por Codex na [central local](suspensao.md#moderação-na-central). A tela adota os títulos de súmula e a faixa coral do [estudo da plataforma](estudos/plataforma-390.jpg). O acesso direto em `/moderacao` separa o trabalho da operadora do cadastro público de vendedores. A fila vazia, a consulta da chave, o cadastro, o diretório, o diálogo e o recibo usam o mesmo cabeçalho de sessão.

Na [captura de 320 px](../web/e2e/visual.spec.ts-snapshots/moderacao-suspensao-320-linux.png), a operadora fictícia vê o endereço junto ao nome, mesmo com a outra Campo FC logo abaixo. A assinatura só fica disponível depois de escolher o motivo. O foco começa em **Cancelar**. A revisão identificou dois riscos. Com pouca altura, o foco pode deslocar o endereço para fora da tela. Agora o endereço acompanha a rolagem do diálogo. Se a confirmação demorar, **Interromper espera** e a tecla Escape permitem sair. A operadora deve consultar a fila novamente, pois a decisão pode ter chegado ao servidor.

O [ensaio funcional](../web/e2e/moderation.spec.ts) verifica a árvore acessível, teclado, axe, retorno do foco e movimento reduzido. A [verificação de refluxo](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html) usa 320 px CSS e uma janela de 1280 px com [zoom nativo do Chromium](https://developer.chrome.com/docs/extensions/reference/api/tabs#method-setZoom). A [extensão de teste](https://playwright.dev/docs/chrome-extensions) existe só no perfil descartável do navegador e se limita à central local. A comparação usa a ampliação informada pelo navegador e a largura real da área de leitura. A avaliação com leitor de tela real continua na revisão humana.

O [detector do Impeccable](../web/scripts/review.mjs) recebe a entrada e a confirmação com dados fictícios. A primeira análise identificou o fundo branco do diálogo sem margem interna. O cabeçalho e a área de leitura agora têm superfícies próprias com recuo do texto. O contêiner externo cuida da rolagem. A [referência visual](../web/e2e/visual.spec.ts) usa respostas locais isoladas, para evitar que o teste de apresentação consuma a chave da jornada de suspensão.

### Compra de teste em duas vitrines

Revisão de 22/12/2026 por Codex. A [Aurora](../web/e2e/visual.spec.ts-snapshots/aurora-linux.png) e a [Maré](../web/e2e/visual.spec.ts-snapshots/oferta-mare-linux.png) exibem a mesma camisa original. O preço unitário fica ao lado do nome. O tamanho escolhido recebe um sublinhado coral e uma superfície escura. O total aparece antes da ação de revisar. Cada vitrine mantém seu título e suas cores. Na [revisão a 320 px](../web/e2e/visual.spec.ts-snapshots/compra-revisao-320-linux.png), a pessoa confere o nome e o endereço da loja junto do aviso de simulação. A captura da Maré usa duas camisas G para mostrar a multiplicação no total.

A referência da Aurora passou a incluir preço, escolha e histórico. A primeira captura registrava controles ainda inativos durante a montagem da página. Agora o [teste visual](../web/e2e/visual.spec.ts) espera a ativação antes de comparar. Na Maré, a captura usa uma sessão fictícia interceptada e bloqueia a escrita do pedido. Os recibos e os dados de acesso ficam fora das imagens.

A [jornada funcional](../web/e2e/demo-purchase.spec.ts) trabalha com duas sessões locais e dados persistidos. Confere teclado, foco no título, Escape, movimento reduzido e o espaço disponível a 320, 360, 768 e 1440 px. A consulta em andamento pode ser fechada sem mostrar o pedido anterior. A saída em outra aba da mesma loja limpa os dados visíveis, mesmo se a confirmação da saída se perder. Retirar a oferta mantém o acesso às compras anteriores. Em caso de dúvida após o envio, a [consulta do registro](compra.md#se-a-confirmação-falhar) vem antes de repetir uma confirmação.

O [detector do Impeccable](../web/scripts/review.mjs) analisou 14 estados com dados fictícios. Registrou em cada um o mesmo aviso sobre as listras da folha de estilos compartilhada. A revisão da Maré não recebeu outro apontamento. Mantivemos o pequeno detalhe coral junto do nome da loja pela ligação com a faixa da camisa. A avaliação com leitor de tela real permanece na revisão humana.

### Publicação da oferta

Revisão de 22/12/2026 por Codex. Na [edição da Aurora](../web/e2e/visual.spec.ts-snapshots/catalogo-aurora-linux.png), a oferta da vitrine e o rascunho aparecem em linhas separadas. Os valores ficam alinhados à direita. Na [revisão a 320 px](../web/e2e/visual.spec.ts-snapshots/publicar-320-linux.png), cada preço fica logo abaixo do nome correspondente. O domínio da loja, o SKU e a revisão identificam o que vai mudar. O botão de confirmar só aparece na revisão. Escape devolve o foco à ação que abriu a comparação.

A [prova visual](../web/e2e/catalog-view.mjs) substitui a sessão e o catálogo por respostas fictícias, bloqueia a escrita e compara a edição a 1440 px com a confirmação a 320 px. A [jornada funcional](../web/e2e/catalog.spec.ts) usa duas lojas, uma compradora sem permissão na Maré e duas editoras. Verifica foco, teclado, movimento reduzido, axe e o espaço do diálogo a 320, 360, 768 e 1440 px. Diante de uma disputa, a editora vê o rascunho vencedor e mantém os campos locais para comparação.

O teste de saída em outra aba revelou um problema de privacidade. A sessão já tinha terminado, mas a edição ainda aparecia ao lado do formulário de entrada. O catálogo e a equipe usavam a mesma chave de componente. Agora cada área tem uma chave própria. Mesmo se a resposta da saída se perder, o painel avisa as outras abas e consulta a sessão de novo. A abertura do diálogo também descarta montagens interrompidas antes de buscar dados privados.

O detector do Impeccable apontou quatro ocorrências de texto junto à borda nas duas telas. As linhas já tinham 10 px de recuo vertical no navegador. Declaramos os recuos superior e inferior separadamente para que o detector também os reconhecesse. O detector passou nos 16 estados com apenas o aviso conhecido sobre listras. As capturas de referência permaneceram as mesmas. A avaliação com leitor de tela real continua na revisão humana.

### Camisa visitante

Revisão de 22/12/2026 por Codex. O [cadastro a 320 px](../web/e2e/visual.spec.ts-snapshots/nova-camisa-320-linux.png) mostra o código e os tamanhos que ficarão fixos. Uma faixa coral e o preenchimento escuro indicam as opções marcadas. As caixas mantêm a semântica nativa e respondem à barra de espaço. A [revisão](../web/e2e/visual.spec.ts-snapshots/publicar-320-linux.png) identifica a loja e repete a grade antes da publicação.

Na [vitrine a 1440 px](../web/e2e/visual.spec.ts-snapshots/visitante-linux.png) e [a 320 px](../web/e2e/visual.spec.ts-snapshots/visitante-320-linux.png), a visitante aparece sobre a cor da loja. A [ilustração vetorial original](../web/src/features/storefront/ui/collection.tsx) usa gola, ondas, costura e o sol da linha Orla. A legenda identifica a peça pelo código e informa que o desenho é ilustrativo. Os modelos adicionais compartilham esse desenho enquanto não houver imagens próprias. A transição de nove pixels e o deslocamento suave até o título respeitam a preferência por movimento reduzido. A troca da peça limpa tamanho e quantidade.

A primeira prova de navegação esgotou o tempo de espera. Na revisão do código, encontramos um botão que aceitava cliques antes de o React terminar a montagem. Agora o HTML inclui as ofertas e a interação só fica disponível depois da montagem. O axe identificou ainda que o nome acessível do botão omitia parte do texto visível. A correção preserva nome, código, grade e preço no próprio botão. A [jornada de compra](../web/e2e/products.spec.ts) passou na repetição com outro código.

O Impeccable examinou 18 estados, incluindo o cadastro e a vitrine da visitante. A análise terminou sem ocorrências impeditivas e manteve o aviso das listras em cada estado. A inspeção automatizada e as capturas ainda precisam de validação humana com leitor de tela.

### Retenção de uma camisa

Revisão de 22/12/2026 por Codex. Na [fila a 1440 px](../web/e2e/visual.spec.ts-snapshots/fila-catalogo-1440-linux.png), o endereço antecede a oferta. O contraste de escala ajuda a distinguir as lojas mesmo quando o nome da camisa e o SKU coincidem. **Na vitrine** e **Retida** comunicam o estado em texto. O motivo e o recibo permitem conferir a retenção de uma oferta depois de uma resposta perdida.

No [diálogo a 320 px](../web/e2e/visual.spec.ts-snapshots/retencao-320-linux.png), o endereço e o SKU ficam juntos, acima do motivo. O foco começa em **Cancelar** e volta à mesma linha com Escape. No [painel da editora](../web/e2e/visual.spec.ts-snapshots/retida-320-linux.png), a explicação precede o rascunho e indica quando a pessoa pode publicar novamente.

A [jornada com chave virtual](../web/e2e/listings.ts) compara a vitrine e o painel usando dados persistidos. As [referências visuais](../web/e2e/visual.spec.ts) usam respostas fictícias e identificadores fixos. O primeiro ensaio mostrou que o identificador aleatório da loja aparecia no diálogo. Fixamos os dados da captura para que a comparação detecte uma mudança real de interface.

Na vitrine, a aproximação da camisa ao mover o ponteiro convida a examinar a peça. A entrada de 8 px em 220 ms situa o painel e o diálogo sobre a página anterior. A preferência por movimento reduzido elimina o deslocamento e a aproximação. A confirmação segue acessível pelo teclado nas duas configurações.

O [Impeccable](../web/scripts/review.mjs) examinou 21 estados, incluindo fila, diálogo de retenção e painel com a publicação bloqueada. Não detectou antipadrões. Houve um aviso por estado sobre as mesmas listras da marca. Preservamos a identificação visual. A leitura com tecnologia assistiva real ainda precisa de revisão humana.

## Entrega 03 · Venda direta

A [vitrine de personalização](vitrine.md) usa três desenhos vetoriais originais do Grade Onze. [Azul](../web/public/images/shop/blue.svg), [verde](../web/public/images/shop/green.svg) e [branca](../web/public/images/shop/white.svg) compartilham a grade. A escolha escrita identifica o SKU mesmo quando a imagem atrasa ou falha. O servidor entrega a coleção e o guia de medidas antes de o React assumir os controles. A estampa é texto no SVG, sem carregar imagens enviadas pela cliente.

| Tarefa | Celular | Tela larga | Conferência |
| --- | --- | --- | --- |
| Comparar a prévia com a seleção | [320 px](../web/e2e/visual.spec.ts-snapshots/venda-direta-320-linux.png) | [1440 px](../web/e2e/visual.spec.ts-snapshots/venda-direta-1440-linux.png) | Código, tamanho M, nome ANA e número 10. Cada referência seleciona uma cor |
| Conferir pedido e saldo | [320 px](../web/e2e/visual.spec.ts-snapshots/extrato-320-linux.png) | [1440 px](../web/e2e/visual.spec.ts-snapshots/extrato-1440-linux.png) | Número, peças, situação do recebimento, ajuste e valores em reais |

No [ensaio da vitrine](../web/e2e/shop.spec.ts), a página sem JavaScript conserva o preço e o guia. Uma resposta de imagem antiga não troca a cor selecionada. Ao digitar antes da hidratação, o primeiro protótipo perdia o tamanho. A página agora libera a seleção junto com seus eventos. O cabeçalho indica a loja atual e a troca de conta desfaz a visualização privada.

Na [jornada de pedido](../web/e2e/orders.spec.ts), o teclado conduz a revisão, a recuperação e o extrato. O foco acompanha o título e uma região de estado informa o andamento. A entrada de 8 px da área do pedido desaparece com a preferência por movimento reduzido. O Axe detectou a diferença entre o texto de perda de resposta e o nome acessível do botão. O nome agora começa com o texto visível e inclui a referência do ajuste.

Os [cenários de revisão com Impeccable](../web/scripts/review.mjs) acrescentam a prévia e o extrato nas duas larguras. As referências têm valores fixos e não enviam compras. As provas transacionais usam a API e o banco descartável. A conferência assistida com leitor de tela real permanece pendente.

Na primeira avaliação dos quatro estados, o Impeccable apontou nove problemas. O título do recibo repetia o endereço que já aparecia no cabeçalho. A estampa herdava uma cor clara na área de fundo claro. A tinta passou a ser própria do desenho, com contorno escuro sobre tecido azul ou verde e contorno branco sobre tecido claro. O texto da seleção permanece legível mesmo sem a foto. O cabeçalho e a confirmação de escolha receberam espaçamento explícito. O [Dockerfile](../web/Dockerfile) do navegador separa a cópia de dependências e das fontes para permitir reaproveitar a primeira camada durante a revisão das telas.

Na repetição de 22/12/2026, Codex conferiu as quatro referências e o Impeccable registrou zero antipadrões nos 25 estados. Cada estado manteve um aviso pelas listras da marca, já documentadas na revisão da etapa anterior. A leitura das cores, dos tamanhos e dos valores tem identificação textual independente da decoração.

## Entrega 04 · Meu time

A faixa da campanha apresenta clube e prazo. A [escalação no computador](../web/e2e/visual.spec.ts-snapshots/elenco-1440-linux.png) usa camisas numeradas e a [versão móvel](../web/e2e/visual.spec.ts-snapshots/elenco-320-linux.png) permite saltar para a escolha. As cores distinguem as peças. O nome da função, a quantidade que falta e a marca **Você** continuam disponíveis por texto. A lista oferece outra leitura do campo. Os [desenhos vetoriais](../web/public/images/campaigns/) são do projeto.

A [conta da capitã e a da goleira](../web/e2e/team-access-campaign.spec.ts) usam contextos de navegador distintos. A escolha de tamanho tem um rótulo próprio, separado das opções. O teste de [duas respostas atrasadas](../web/e2e/roster.spec.ts) mantém uma consulta antiga em voo e retém a recusa da 10 até confirmar a 11. A [prova de pagamento](../web/e2e/team-payment.spec.ts) verifica o foco ao sair da revisão, interrompe a resposta da captura e consulta o extrato sem recriar a compra.

Na [revisão de estados](../web/scripts/review.mjs), o tempo e os dados da equipe ficam fixos para a comparação visual. As jornadas funcionais criam as propostas na API com sessões locais e banco temporário.

A revisão inicial do elenco identificou oito ocorrências nas duas larguras. A faixa e as camisas agora têm bases opacas sob as letras e os números. Retiramos a linha acima do título que repetia o nome da loja. Em 22/12/2026, a segunda leitura do Impeccable registrou zero antipadrões nos 27 estados. Cada estado conserva o aviso de listras decorativas ligado à identidade do uniforme. O atalho da versão móvel coloca o foco diretamente no formulário, inclusive em elencos compridos.


## Entrega 05 · Ateliê e bancada

A [mesa da capitã](arte-web.md) apresenta frente e costas da mesma prova, com o patrocinador no peito e uma amostra da inscrição nas costas. Na prova visual, as duas imagens precisam terminar de carregar e decodificar. Na descrição, a confirmação fica vinculada à mesma identidade, às mesmas revisões e ao patrocinador atual. O resumo antes do aceite repete os grupos abrangidos. A cor do tecido ajuda a comparar os modelos. Cada grupo também aparece pelo nome.

Na [bancada](bancada-web.md), o número grande permite localizar a camisa. Uma mesma atleta pode ter duas camisas com o mesmo número. O botão de confirmação preserva o identificador da peça, a ordem e a revisão. As respostas com foco na próxima linha não executam outra ação. A impressão mantém os identificadores completos, os tamanhos e o histórico em preto e branco.

| Estado | 320 px | 1.440 px |
| --- | --- | --- |
| Uma prova visual e outra textual | [Maré](../web/e2e/visual.spec.ts-snapshots/atelie-320-linux.png) | [Aurora](../web/e2e/visual.spec.ts-snapshots/atelie-1440-linux.png) |
| Três peças na fila de corte | [Maré](../web/e2e/visual.spec.ts-snapshots/bancada-320-linux.png) | [Aurora](../web/e2e/visual.spec.ts-snapshots/bancada-1440-linux.png) |

Os recortes reproduzíveis usam um time fictício com quantidades e identificadores estáveis. As jornadas com a API exercitam as mudanças na mesma tela durante a visita. A validação humana com leitor de tela e a leitura de uma cópia física ainda exigem participação externa.

Na primeira leitura, o Impeccable encontrou cinco problemas de espaçamento. O contorno da prova passou a acompanhar os dados da camisa. A fila e o histórico ganharam espaço entre o texto e o separador. Na conferência de 22/12/2026, Codex registrou zero antipadrões nos 29 estados avaliados. Permaneceu um aviso por estado pelas listras da marca. As quatro referências do ateliê e da bancada cobrem as duas larguras da tabela.

## Entrega 06 · Expedição, atendimento e repasses

O código impresso na remessa e o identificador na tela permitem comparar uma peça com o registro. A central mantém loja, pedido e autorização visíveis durante a decisão. Em repasses, o saldo atual aparece separado dos movimentos da data consultada. A barra de distribuição acompanha valores em texto. Na faixa de 320 px, a coluna única conserva a ordem de leitura. A cor acompanha o texto do estado.

| Área | Celular | Painel |
| --- | --- | --- |
| Expedição | [320 px](../web/e2e/visual.spec.ts-snapshots/expedicao-320-linux.png) | [1.440 px](../web/e2e/visual.spec.ts-snapshots/expedicao-1440-linux.png) |
| Atendimento | [320 px](../web/e2e/visual.spec.ts-snapshots/atendimento-320-linux.png) | [1.440 px](../web/e2e/visual.spec.ts-snapshots/atendimento-1440-linux.png) |
| Repasses | [320 px](../web/e2e/visual.spec.ts-snapshots/repasses-320-linux.png) | [1.440 px](../web/e2e/visual.spec.ts-snapshots/repasses-1440-linux.png) |

Percorra o [roteiro integrado](pos-venda.md) com Tab, Shift+Tab e Enter. Abra uma ocorrência, retorne à fila e confira se o foco volta ao pedido. Compare a decisão antes e depois de desconectar o navegador. A prova automática identifica problemas de nomes acessíveis e de foco. A leitura com tecnologia assistiva e a conferência do comprovante na impressora da loja continuam pendentes.

## Entrega 08 · Coleções das confecções

A compradora abre [Coleções](http://central.localhost:5173/colecoes) pela navegação do cadastro ou por **Todas as coleções** no rodapé da vitrine. A página pública mostra o mesmo código nas lojas Aurora e Maré. Compare domínio, preço e grade de cada uma. Na faixa azul, a camisa branca com o 11 é uma ilustração da marca. As ofertas indicam cores e tamanhos por texto. As camisas são [vetores do projeto](../web/public/images/shop/).

| Perfil e rota | Estados a conferir | Referências |
| --- | --- | --- |
| Visitante da central em `/colecoes` | Primeira página sem JavaScript, busca, resultado vazio, falha, nova tentativa e página seguinte | [320 px](../web/e2e/visual.spec.ts-snapshots/colecoes-320-linux.png) e [1440 px](../web/e2e/visual.spec.ts-snapshots/colecoes-1440-linux.png) |
| Compradora em `/loja` | Código exato, oferta retirada, nome parecido na página anterior e retorno à seleção geral | [Prova de navegação](../web/e2e/marketplace.spec.ts) e [personalização](vitrine.md) |

A [rota pública](../web/src/routes/colecoes.tsx) pede ao servidor somente a página inicial da coleção. Depois da hidratação, o navegador consulta a API por nome ou código e reconfere o resultado ao retornar. Cada link usa o domínio da loja publicado na coleção e a porta do ambiente local. O destino consulta novamente a oferta naquela loja. Se ela saiu da vitrine, a tela orienta a limpar os filtros antes de escolher outra camisa.

Em 23/12/2026, Codex conferiu o catálogo em 320, 360, 768 e 1440 px no Chromium. A [jornada automatizada](../web/e2e/marketplace.spec.ts) cobre teclado, axe e movimento completo e reduzido. Ao pedir outra página, o foco segue para a primeira oferta nova. A preferência de movimento reduzido desativa o deslocamento da camisa.

O [Impeccable](../web/scripts/review.mjs) encontrou oito ocorrências nas duas vistas iniciais. O número da camisa agora tem desenho vetorial com contorno claro. A faixa e as áreas das ilustrações ganharam recuos. A nova análise dessas vistas teve zero antipadrões e conservou o aviso da costura. A comparação do cadastro e do contato isolou a alteração no link do cabeçalho. Na Maré e na visitante, a mudança ficou restrita ao rodapé. O diálogo de revisão da compra conservou a posição anterior.

A equipe de produto ainda precisa observar o uso em celular real, a leitura assistiva das ofertas e a recuperação do foco em caso de falha. O [roteiro de piloto](piloto.md) separa essas provas da revisão automática.

## Deslocamento de preço e busca

As referências visuais esperam as fontes para comparar o desenho final. Para verificar o que ocorre durante o carregamento, a [prova de estabilidade](../web/e2e/stability.spec.ts) controla a resposta da Barlow Condensed. A [comparação de desempenho](desempenho.md) registra as dimensões, os dados fictícios e os resultados de duas rodadas em seis telas. Repita a prova ao trocar a fonte, o título, o preço ou a largura da área de compra.

## Entrega 08 · recuperação na loja e no atendimento

Na [loja](../web/e2e/marketplace.spec.ts), a oferta de uma camisa precisa aparecer antes de habilitar os controles. Aguarde o botão **Limpar filtros** ficar disponível, pressione Enter e recarregue. A camisa removida do endereço não deve voltar. Ao tentar novamente depois de uma falha de paginação, o foco acompanha a primeira opção nova.

No [carrinho](../web/e2e/shop.spec.ts), teste a leitura interrompida com uma estampa ainda em edição e repita depois da expiração da sessão. Confira a mensagem de sucesso mesmo numa busca sem resultados. Na loja e na central, uma unidade já coberta pelo crédito anterior pode ser retirada sem lançar outro estorno. A [prova da venda](../web/e2e/orders.spec.ts) distingue a quantidade de peças do valor a devolver.
