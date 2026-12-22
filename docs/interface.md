# Inventário visual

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
