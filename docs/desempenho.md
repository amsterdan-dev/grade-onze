# O preço fica no lugar quando o título carrega?

Na vitrine da Aurora, o preço aparecia abaixo do nome da camisa e saltava para a direita assim que a Barlow Condensed carregava. A 1440 px, o formulário subia 21 px. Em Coleções, o título perdia uma linha e a busca subia 114 px. Esses movimentos podiam deslocar um controle entre a leitura e o clique. Uma comparação de capturas depois do carregamento escondia os dois problemas.

## Como reproduzir a troca

Rode `./dev ui-check` no clone com Git e Docker. Os quatro casos de [estabilidade](../web/e2e/stability.spec.ts) seguram a resposta da Barlow, esperam a DM Sans e medem o preço, a compra e a busca. Só então o navegador recebe a fonte de títulos. O teste confere se ela carregou e compara a posição dos mesmos elementos. O limite vertical de 2 px evita uma mudança de linha. A diferença horizontal de até 12 px acomoda a largura dos algarismos do preço. Esses limites são do teste com a oferta fictícia da Aurora.

No ensaio de 23/12/2026, atrasar somente a Barlow reproduziu o salto do formulário. Atrasar só a DM Sans manteve a altura inicial. Com o ajuste, a nova conferência de vitrine e busca usou 320, 360, 375, 390, 396, 400, 405, 410, 414, 430, 750, 768, 900, 969, 976, 1024, 1280, 1360 e 1440 px. Em todas as 38 combinações, a posição vertical se manteve no mesmo pixel arredondado e a variação horizontal do preço ficou em até 4 px.

O ajuste fica na [família provisória de títulos](../web/src/shared/design/tokens.css) e na [largura disponível para a oferta](../web/src/features/storefront/ui/purchase.css). A face provisória aproxima a largura dos títulos antes da chegada da fonte local. Um contêiner com menos de 23 rem reserva outra linha para o preço. Com isso, o texto pode crescer e a operação de compra continua abaixo do bloco de valores. A aplicação não baixa uma terceira fonte. Se nenhuma das alternativas locais estiver disponível, o navegador ainda pode usar a fonte genérica. Nesse caso é preciso repetir a medição.

## O que foi medido

Codex, 23/12/2026. O laboratório usou Chromium 161.0.8219.4 com Playwright em contêiner Linux e 12 processadores lógicos disponíveis. A rede Docker interna não tinha acesso externo, limitação de banda nem atraso artificial. Um processo local encaminhou o tráfego para o servidor web de cada imagem e as leituras públicas para a mesma API de teste. As larguras foram 390 e 1440 px CSS, com alturas de 850 e 1080 px, densidade 1, idioma pt-BR, movimento ativo, toque no perfil menor e mouse no maior. Cada visita iniciou um contexto de navegador vazio, com os serviços já em execução. A ordem das imagens foi invertida a cada rodada.

| Tela | Situação inicial e ação cronometrada |
| --- | --- |
| Foto da Aurora | Carregar a vitrine, abrir a personalização e esperar o desenho da camisa. |
| Busca em Coleções | Digitar `ORLA-27` e medir da confirmação da busca até a exibição das duas ofertas após a resposta. |
| Personalização | Com a azul visível, selecionar verde e esperar o nome e a imagem decodificada. |
| Fila de corte | Usar a [ordem de três peças](../web/e2e/workshop-view.mjs). Medir, nessa ordem, o filtro **Em corte**, a volta a **Pendentes** e a abertura da conferência de ANA. Não confirmar o corte. |
| Extrato da loja | Gerar cem pedidos fictícios de R$ 100,00, cada um com captura e confirmação de repasse. Abrir a composição do 98º, já à vista, com o [modelo financeiro](../web/e2e/settlements-view.mjs). |
| Atendimento da central | Como atendente da plataforma, abrir o pedido 42 da Aurora numa lista de três casos. Conferir um ajuste de R$ 70,00 e um histórico com sessenta entradas, incluindo 58 registros de conciliação acrescentados ao [caso de suporte](../web/e2e/support-view.mjs). |

A vitrine, a busca e a personalização usaram o catálogo público servido pela API de teste. Na fila, no financeiro e na central, o navegador recebeu respostas privadas fictícias por interceptação das leituras. O relógio de desempenho permaneceu ativo. As operações de escrita ficaram bloqueadas. O extrato de repasses pertence à loja e a equipe da central só vê o detalhe do atendimento permitido. A medição de interface com essas respostas não estima a duração de consultas reais ao PostgreSQL.

### Primeira comparação

Os dois primeiros conjuntos são as imagens verificadas de [805570d](https://github.com/caranguejo-mg/grade-onze/commit/805570d3fe62c04def7fb89c89b8b2684c5837ea) e [0f8ceb1](https://github.com/caranguejo-mg/grade-onze/commit/0f8ceb15ce44c157f852eea034707a777e7baf0a). O fluxo de entrega interrompido do #33 não gerou uma imagem homologada. A diferença entre #32 e #34 reúne os dois PRs. Cada par teve três repetições por tela e largura, 72 visitas.

A tabela apresenta bytes de resposta de JS e de imagens solicitadas por URL antes da interação, com base em `encodedBodySize`. A coluna **Imagens** é comum aos três conjuntos. Não inclui marcação SVG embutida, fontes, CSS, HTML, cabeçalhos nem dados da API. As duas últimas colunas mostram os tempos de interação em milissegundos.

| Tela | Largura | JS #32 | JS #34 | JS candidata | Imagens | Tempo #32 | Tempo #34 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Foto da Aurora | 390 | 607.470 | 610.202 | 610.202 | 261.680 | 143 | 146 |
| Busca em Coleções | 390 | 607.447 | 610.179 | 610.179 | 8.170 | 97 | 90 |
| Personalização | 390 | 629.215 | 631.947 | 631.947 | 4.085 | 79 | 77 |
| Fila de corte | 390 | 694.792 | 701.521 | 701.521 | 2.404 | 59 / 48 / 64 | 64 / 60 / 79 |
| Extrato da loja | 390 | 619.569 | 631.705 | 631.705 | 0 | 63 | 62 |
| Atendimento da central | 390 | 637.434 | 640.801 | 640.801 | 0 | 187 | 124 |
| Foto da Aurora | 1440 | 607.470 | 610.202 | 610.202 | 602.310 | 129 | 115 |
| Busca em Coleções | 1440 | 607.447 | 610.179 | 610.179 | 8.170 | 64 | 79 |
| Personalização | 1440 | 629.215 | 631.947 | 631.947 | 4.085 | 48 | 108 |
| Fila de corte | 1440 | 694.792 | 701.521 | 701.521 | 2.404 | 54 / 46 / 91 | 46 / 44 / 47 |
| Extrato da loja | 1440 | 619.569 | 631.705 | 631.705 | 0 | 45 | 46 |
| Atendimento da central | 1440 | 637.434 | 640.801 | 640.801 | 0 | 80 | 96 |

A foto principal selecionada foi `aurora-720.webp` no perfil de 390 px e `aurora-1122.webp` no de 1440 px. Na candidata, a resposta dessas imagens terminou em 36 e 42 ms no percentil 75. Na primeira visita a cada tela, a coleta aguardou as fontes, a decodificação das imagens principais e mais 550 ms. A coleta final terminou 250 ms depois das ações. O carregamento inicial da vitrine não solicitou os arquivos específicos das rotas de personalização, time, atendimento e repasses. Ao abrir a personalização, entraram mais 21.943 bytes de JavaScript e 4.085 bytes de imagem. A mudança de cor carregou outra imagem de 4.085 bytes.

### Comparação após o ajuste

Quatro repetições por tela e largura, alternando a imagem do #34 e a candidata de produção local. Foram 96 visitas. Nenhuma teve transbordamento horizontal da página. O JavaScript e as imagens mantiveram os mesmos tamanhos entre as duas revisões.

| Tela | Largura | LCP #34 (ms) | LCP nova (ms) | CLS #34 | CLS novo | Tempo #34 (ms) | Tempo novo (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Foto da Aurora | 390 | 100 | 96 | 0 | 0 | 98 | 108 |
| Busca em Coleções | 390 | 80 | 64 | 0 | 0 | 77 | 91 |
| Personalização | 390 | 72 | 116 | 0 | 0 | 76 | 63 |
| Fila de corte | 390 | 56 | 84 | 0 | 0 | 48 / 59 / 64 | 60 / 59 / 76 |
| Extrato da loja | 390 | 68 | 216 | 0 | 0 | 63 | 62 |
| Atendimento da central | 390 | 180 | 148 | 0 | 0 | 82 | 97 |
| Foto da Aurora | 1440 | 132 | 124 | 0,12295 | 0,00226 | 94 | 95 |
| Busca em Coleções | 1440 | 80 | 76 | 0,07918 | 0,0048 | 74 | 63 |
| Personalização | 1440 | 92 | 108 | 0,04008 | 0,002 | 58 | 47 |
| Fila de corte | 1440 | 80 | 108 | 0,01674 | 0,00695 | 43 / 44 / 60 | 42 / 42 / 48 |
| Extrato da loja | 1440 | 60 | 228 | 0,02098 | 0,00729 | 47 | 45 |
| Atendimento da central | 1440 | 140 | 144 | 0,00023 | 0,00023 | 63 | 74 |

A maior diferença de estabilidade ocorreu na vitrine da Aurora a 1440 px. No extrato, o LCP aumentou de 68 para 216 ms a 390 px e de 60 para 228 ms a 1440 px. No perfil menor, o elemento escolhido pelo navegador mudou de título em parte das medições. O tempo até a composição do saldo variou menos de 3 ms em ambas as larguras. Repetir com extratos reais autorizados e conexão limitada antes de extrapolar esse resultado.

### Como ler os indicadores

O percentil 75 usa o valor da posição `ceil(0,75 × n)` na lista em ordem crescente, com a primeira posição igual a um. Para três observações é o máximo. Para quatro é a terceira. As amostras são pequenas e incluem a variação da máquina e da rede local.

- **LCP** é o instante do último elemento registrado como maior conteúdo visível antes da primeira interação.
- **CLS** é a maior soma de deslocamentos visuais inesperados em uma janela de até cinco segundos, com intervalo inferior a um segundo entre eventos. Foram excluídas mudanças logo após entrada da pessoa.
- **Tempo** vai do evento de clique à condição de tela descrita acima, com espera por dois quadros após essa condição. Inclui automação e esperas de rede. Uma ação isolada não permite estimar o INP de campo.

A referência da v020 para uso real é LCP até 2,5 s, INP até 200 ms e CLS até 0,1 no percentil 75, por dispositivo e área. O ensaio fundamenta a correção de estabilidade. Para avaliar as metas em campo, faltam tráfego autorizado, dispositivos reais e uma distribuição representativa de visitas. A [prova de carga](carga.md) mede a API separadamente.
