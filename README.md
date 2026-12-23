# Grade Onze

Marketplace de uniformes de futebol para confecções independentes. Uma loja vende peças avulsas e organiza campanhas privadas para equipes. A capitã confere a grade de tamanhos e a arte. A confecção decide quando pode cortar o tecido.

**Versão de laboratório em aceite técnico.** Compare as camisas da Aurora e da Maré em [Coleções](http://central.localhost:5173/colecoes). Use `./dev acceptance` para simular uma compra e acompanhar doze kits até a reposição de um calção. Esta entrega usa uma [simulação automatizada](docs/piloto.md#simulação-automatizada) com dados e pagamentos fictícios. O aceite do projeto cabe ao responsável pelo produto. A operação comercial continua bloqueada.

[Resultados e limites](docs/aceite.md) · [Roteiro por perfil](docs/piloto.md) · [Custos por pedido](docs/custos.md) · [Operação e suporte](docs/operacao.md)

![Frente e costas da camisa azul 12 da Aurora, calção e meiões](web/public/images/shop/kit.webp)

A imagem ilustra uma única camisa vista dos dois lados e os acessórios do kit de campanha. Confira as peças de cada oferta antes de personalizar.

## Da abertura da loja à primeira venda

A [primeira jornada](docs/plano.md) permite consultar uma vitrine, entrar no painel e editar o nome publicado. Uma pessoa pode ter [papéis diferentes em duas lojas](docs/lojas.md). A [central de vendedores](docs/vendedores.md) recebe solicitações de loja e confirma o contato com uma [caixa de teste local](docs/desenvolvimento.md#caixa-de-e-mail-local). A [análise local](docs/ativacao.md) permite abrir a vitrine de uma loja fictícia. Após a aprovação, a titular pode [aceitar o convite e entrar para consulta](docs/ativacao.md#primeiro-acesso). Uma loja com titular ativa já pode receber [integrantes da equipe para consulta](docs/ativacao.md#convite-de-equipe) pelo simulador. A titular pode [consultar a equipe](docs/equipe.md#consultar-a-equipe) e [gerir o acesso pelo painel](docs/equipe.md#decidir-pelo-painel). Cada mudança exige a senha atual e uma nova confirmação com a chave de acesso. O [simulador](docs/equipe.md#mudar-o-acesso) permite conferir os recibos e reproduzir as decisões. Quem já aceitou um convite pode [recuperar o acesso à loja](docs/recuperacao.md) pela caixa de teste. A [moderação da plataforma](docs/suspensao.md#moderação-na-central) distingue lojas de mesmo nome e exige confirmação com uma chave própria. A operadora também pode [reter uma única camisa](docs/catalogo.md#como-conferir-a-retenção) sem fechar a loja. A liberação devolve à editora o controle da publicação. O produto ainda não recebe compras reais.

**[Monte o elenco de um time](docs/campanhas.md).** A editora publica uma proposta privada. A capitã aceita as condições e convida cada atleta pela conta da loja. Na [Aurora](http://aurora.localhost:5173/time) ou na [Maré](http://mare.localhost:5173/time), escolha o número uma só vez para as duas camisas ou monte o kit da goleira. Acompanhe o mínimo por grupo e os estornos no simulador.

**[Da prova de arte à bancada](docs/fabrica.md).** Confira frente, costas, patrocinador e quantidades por tamanho. A capitã aprova uma revisão. A confecção reserva tecido e horário, emite uma ordem e acompanha cada peça. Troque o patrocinador com uma camisa já cortada para experimentar a suspensão e a refação no simulador.

**[Quem ainda precisa agir](docs/campanhas.md).** A capitã acompanha as pendências por inscrição. Se ela publicou a arte, outra pessoa da [criação](docs/arte-web.md) precisa revisar a peça antes do aceite. Depois da entrega, a compradora decide se a [avaliação](docs/avaliacoes.md) pode entrar na média pública. A equipe financeira consulta [vendas, custos e atrasos](docs/relatorios.md) e exporta o período conferido.

**[Da entrega ao acerto com a loja](docs/pos-venda.md).** Na [expedição](docs/expedicao.md), identifique o calção que faltou no kit da goleira e acompanhe a reposição. Na [central](http://central.localhost:5173/atendimento), confira como a titular consulta uma compra anterior durante uma suspensão. Veja o efeito de uma devolução nos [repasses](docs/repasses.md).

**[Personalize e pague uma camisa no simulador](docs/pedidos.md).** Na [Aurora](http://aurora.localhost:5173/loja), escolha cor, tamanho e estampa. Experimente o cupom `TORCIDA10`, confira a entrega e acompanhe o recibo. Na [Maré](http://mare.localhost:5173/loja), compare as regras e o histórico. A confecção consulta as vendas e pode ajustar uma peça específica. O [fechamento diário](docs/financeiro.md#fechamento-do-dia) usa somente movimentos fictícios.

**[Confira a compra simplificada em duas lojas](docs/compra.md).** A mesma camisa custa R$ 149,90 na Aurora e R$ 159,90 na Maré. Confirme um pedido em cada vitrine e volte para conferir os dois recibos. A simulação grava os pedidos no banco de desenvolvimento sem gerar cobranças ou envios.

**[Edite a oferta pelo painel](docs/catalogo.md).** Salve um rascunho de nome e preço, compare com o que a torcida vê e decida quando publicar. O recibo de quem já comprou conserva os termos aceitos. Para [cadastrar a visitante](docs/catalogo.md#cadastrar-outra-camisa), escolha o código e a grade de tamanhos. As duas camisas podem ficar à venda juntas.

## Por que uma grade importa

Um time encomendou 15 camisas azuis e 9 brancas. A oferta exige 10 por cor e arte e a entrega é conjunta. Há 24 camisas pagas e o grupo branco ainda impede o corte. A chegada de mais uma branca exige conferir a grade, a arte, o material e a agenda novamente.

O [glossário](docs/dominio.md) mostra como cada decisão é tomada.

## Engenharia

Monólito modular com Python, FastAPI e PostgreSQL. Cada contexto mantém suas camadas de domínio, aplicação e adaptadores próximas. O frontend organiza ações por funcionalidade com TypeScript, TanStack Start, React, Router e Query. A FastAPI publica o contrato OpenAPI que alimenta o cliente gerado pelo Orval.

O ambiente de trabalho usa Git e Docker com Compose. O código entra na `main` por pull request.

Se mudou apenas o README ou um guia em `docs/`, rode `./dev docs`. A [CI de documentação](docs/entrega.md#economia-de-minutos) valida os links locais e os registros de decisão sem construir as imagens. Uma mudança de código no mesmo PR aciona a bateria completa. No [fluxo paralelo](docs/entrega.md#paralelismo-e-duração), o GitHub divide as jornadas entre UI e E2E. Rode `./dev ui-check` para conferir localmente todas as jornadas e a análise visual.

## Começar

Rode `./dev up` ou `.\dev.cmd up` com Git e Docker Compose. Abra o [cadastro de vendedor](http://central.localhost:5173/), acesse os [estudos locais](http://localhost:5173/studies/) e rode `./dev check`. [Guia de desenvolvimento](docs/desenvolvimento.md) · [Decisões de arquitetura](docs/decisoes.md) · [Checks, imagens e ensaio](docs/entrega.md).

## Ensaiar a operação

Depois de `./dev up`, use `./dev probe` para visitar as duas vitrines e conferir a API de outro contêiner. `./dev signals` resume os dois minutos mais recentes. O [guia da operação](docs/operacao.md) mostra como investigar atrasos, recuperar uma campanha durante uma venda e reverter uma versão que já criou obrigações. Os [testes de carga](docs/carga.md) usam uma instalação separada.

## Por que o painel também tem direção de arte

Em [Coleções](http://central.localhost:5173/colecoes), duas lojas podem oferecer a mesma camisa. A apresentação mantém a identidade da confecção, seu endereço e preço ao lado da peça. Ao escolher, a pessoa abre a oferta na loja de origem. A tela de destino confere o código e não substitui uma camisa retirada por outro produto. [Decisão sobre o catálogo conjunto](docs/decisoes.md#adr-047--coleções-públicas-entre-lojas).

Quando duas lojas se chamam Campo FC, o endereço precisa continuar legível durante uma suspensão. A [confirmação na central](docs/interface.md#moderação-de-lojas-homônimas) repete o subdomínio junto aos controles em telas baixas. A prova de navegador muda a ordem da fila enquanto a operadora lê o diálogo com zoom de 400%.

Uma camisa que aparece em tela cheia na vitrine reaparece na bancada, pequena, ao lado do número da peça e da revisão da arte. A equipe precisa reconhecer as duas. A numeração esportiva, a composição de uma súmula e a textura do tecido inspiram tanto a loja quanto os painéis. Na central de vendedores, o desenho original de uma camisa mostra o molde com linhas de corte e costura, uma referência ao trabalho de quem abre a loja. O movimento ajuda a entender o que mudou e deve respeitar quem prefere uma interface estática.

A [camisa visitante](docs/interface.md#camisa-visitante) troca a fotografia da titular por uma ilustração original com as ondas e o sol da coleção. O foco acompanha a seleção e a grade é refeita para a peça escolhida. O painel repete código, tamanhos e preço antes de publicar.

Na [fila de moderação](docs/interface.md#retenção-de-uma-camisa), o endereço da loja tem mais destaque que o nome da camisa. Aurora e Maré podem vender a mesma coleção com o mesmo código. A operadora precisa enxergar onde a decisão terá efeito, mesmo com a tela ampliada. A abertura curta da confirmação mantém a relação com a fila. Quem prefere movimento reduzido recebe o mesmo conteúdo e o mesmo foco imediatamente.

[Produto](PRODUCT.md) · [Design e referências do CSS Design Awards](DESIGN.md) · [Confecção e administração no celular e no desktop](docs/interface.md)

| Vitrine | Painel da confecção | Administração da plataforma |
| --- | --- | --- |
| ![Aurora apresenta a camisa azul da coleção Orla](web/e2e/visual.spec.ts-snapshots/aurora-linux.png) | ![Editora confere o catálogo da Aurora](web/e2e/visual.spec.ts-snapshots/catalogo-aurora-linux.png) | ![Operadora distingue ofertas das duas lojas pelo endereço](web/e2e/visual.spec.ts-snapshots/fila-catalogo-1440-linux.png) |

### Da busca à escolha da camisa

[Assistir à gravação no navegador](docs/demonstracao/colecoes.webm) · WebM de 13 segundos, sem áudio. Busque `ORLA-27`, compare os dois endereços e abra a oferta da Maré. Na loja, aplique o nome ANA e o número 12. A gravação termina antes da compra.

![Coleções com ofertas da Aurora e da Maré](web/e2e/visual.spec.ts-snapshots/colecoes-1440-linux.png)

[Ver a busca no celular](web/e2e/visual.spec.ts-snapshots/colecoes-320-linux.png) · [Revisão com Impeccable](docs/interface.md#entrega-08--coleções-das-confecções) · [Origem e limites de uso dos materiais](docs/materiais.md)

No [painel da Maré a 320 px](web/e2e/visual.spec.ts-snapshots/leitura-linux.png), a mesma tipografia distingue o endereço da loja e a permissão de leitura. A pessoa pode voltar à vitrine ou encerrar a sessão pelo teclado. A área de edição só aparece depois da confirmação do acesso pela API.

[Créditos de componentes](THIRD_PARTY.md)

### Da estampa ao comprovante

A cor do uniforme identifica a escolha enquanto a legenda confirma código, tamanho e estampa. A prévia mostra o nome e o número nas costas da camisa. O extrato usa a mesma tipografia da arquibancada e alinha os valores para a confecção conferir cada centavo. A [revisão de interface](docs/interface.md#entrega-03--venda-direta) reúne as versões estreitas e amplas, o uso do teclado e o comportamento com movimento reduzido.

![Camisa azul da Aurora com a estampa ANA 10 e a grade de tamanhos](web/e2e/visual.spec.ts-snapshots/venda-direta-1440-linux.png)

[Ver a estampa no celular](web/e2e/visual.spec.ts-snapshots/venda-direta-320-linux.png) · [Conferir o extrato da confecção](web/e2e/visual.spec.ts-snapshots/extrato-1440-linux.png)
