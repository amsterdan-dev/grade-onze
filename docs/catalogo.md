# Publicar uma oferta da loja

A editora quer preparar o lançamento de uma camisa sem antecipar o preço na vitrine. Na primeira jornada do catálogo, Aurora e Maré já têm uma camisa do modelo `ORLA-27`. O painel altera o nome e o preço dessa oferta. O SKU e a imagem da camisa permanecem os mesmos. O laboratório não movimenta estoque, produção ou cobrança.

## Duas editoras, duas lojas

Inicie o [ambiente local](desenvolvimento.md) com `./dev up`. A senha das contas fictícias está em `DEMO_PASSWORD` no arquivo local `.env`. Não a copie para o terminal, capturas ou documentos compartilhados.

| Painel | Quem pode publicar | Preço inicial |
| --- | --- | ---: |
| [Aurora](http://aurora.localhost:5173/painel) | `lia@example.test` | R$ 149,90 |
| [Maré](http://mare.localhost:5173/painel) | `rita@example.test` | R$ 159,90 |

Lia também pode entrar na Maré. Lá ela tem leitura do painel e pode fazer uma [compra de teste](compra.md), mas não tem permissão de publicação. Para conferir as duas contas na Maré ao mesmo tempo, use perfis de navegador separados. O nome público da loja pode ter sido alterado antes. Confira sempre o endereço.

## Do rascunho à vitrine

1. Antes de editar, confirme uma compra fictícia na [Aurora](http://aurora.localhost:5173/) e guarde o total. Abra o painel como Lia e selecione **Gerenciar catálogo**.
2. Informe **Camisa Orla da torcida** e **173,09**. O campo recebe reais sem separador de milhar. Os limites são R$ 0,01 e R$ 99.999,99. Selecione **Salvar rascunho**.
3. Recarregue a vitrine em outra aba. Ela continua com o nome e o preço anteriores. O rascunho sobrevive a uma nova entrada no painel.
4. Selecione **Revisar publicação**. Confira endereço, SKU, revisão, preço atual e novo preço. Cancele com Escape e confira a vitrine. Abra a revisão de novo e selecione **Confirmar publicação**.
5. Volte à vitrine da Aurora. Confira o novo preço de R$ 173,09. Consulte **Minhas compras de teste**. O pedido anterior conserva o nome e o preço aceitos. A [Maré](http://mare.localhost:5173/) continua com a oferta dela.
6. Na Aurora, escolha **Retirar da vitrine** e **Confirmar retirada**. Recarregue a página pública. A compra some e o histórico continua disponível. Se já existia uma proposta mais recente, o painel preserva esse rascunho. Caso contrário, guarda a última publicação para facilitar a retomada.
7. Para voltar à oferta inicial, salve **Camisa titular Orla 2027** com **149,90** e publique novamente. Reiniciar o ambiente preserva alterações anteriores.

Uma página que já estava aberta pode continuar mostrando o preço anterior. Se alguém tentar confirmar a compra com uma revisão desatualizada, o servidor recusa a seleção. Recarregue a vitrine antes de tentar de novo.

## Quando duas pessoas editam

Abra o mesmo catálogo em duas abas antes de salvar. Na primeira, salve um preço. Na segunda, tente salvar outro. A interface mostra a alteração concorrente, preserva os campos locais e exige a conferência da nova revisão. Uma edição privada avança a revisão do painel. A revisão pública só avança quando muda a oferta publicada.

Se faltar a resposta de uma ação, selecione **Repetir confirmação** para consultar o resultado com a mesma chave e os mesmos dados. O painel relê o estado atual antes de exibi-lo. Fechar o diálogo interrompe o acompanhamento local. Antes de iniciar outra ação, consulte o catálogo, pois a primeira mudança pode ter sido gravada.

## Conferência técnica

- `./dev test api` verifica [transições, limites e repetição](../api/src/marketplace/modules/commerce/tests/test_catalog.py). `./dev test web` verifica os preços em centavos, a entrada de nomes e o inventário das jornadas.
- `./dev restore-test` exercita [a autorização por loja e a disputa](../api/tests/test_catalog_postgres.py). Confere a recuperação dos rascunhos, das ofertas, dos recibos e das permissões no PostgreSQL.
- `./dev ui-check` executa a [jornada de edição](../web/e2e/catalog.spec.ts) e a [revisão de interface](interface.md#publicação-da-oferta).
- O [contrato](../contracts/openapi.json) distingue a leitura pública de `/api/display-offer` das duas operações privadas de `/api/catalog`. Consulte a [decisão 032](decisoes.md#adr-032--rascunho-e-publicação-por-loja).

## Cadastrar outra camisa

Na Aurora, a torcida pede uma visitante em P e G. A titular continua disponível em quatro tamanhos. A editora pode preparar a segunda oferta e conferir a vitrine em outra aba sem mostrar o rascunho.

1. No painel da Aurora, entre como Lia e abra **Gerenciar catálogo**. Selecione **Outras camisas** e **Nova camisa**.
2. Use o código `VISITA-27`, o nome **Camisa visitante Orla** e o preço **129,90**. Marque G e P. Clique em **Criar rascunho**. O painel mostra P e G na ordem da grade.
3. Abra a [vitrine](http://aurora.localhost:5173/). A camisa em rascunho ainda está oculta. Publique pelo painel depois de conferir o código, os tamanhos e o preço. Recarregue a vitrine e desça até **Outras camisas**.
4. Selecione a visitante. Veja a ilustração, o código e o preço no destaque. Marque P e volte à titular. Confira os quatro tamanhos sem seleção. Escolha a visitante outra vez, marque G e confirme a compra de teste. O recibo deve registrar `VISITA-27`, tamanho G e R$ 129,90.
5. Na Maré, a oferta da Aurora continua ausente. Rita pode cadastrar o mesmo código com outro preço. O endereço define a loja em cada operação.
6. No painel da Aurora, volte a **Outras camisas**, edite a visitante e retire a oferta. O recibo permanece no histórico. A titular continua à venda. Para repetir o exemplo, edite o rascunho existente.

### Limites e recuperação

O código identifica um modelo na loja. Use de 3 a 48 letras maiúsculas ou algarismos, com hífen entre grupos se precisar. A grade aceita P, M, G e GG sem repetir. Código e tamanhos ficam fixos depois da criação. Para lançar outra grade, cadastre outro código e retire o antigo quando encerrar a oferta. Os tamanhos descrevem as opções do modelo. O controle de estoque pertence à venda direta.

Se a rede cair, confira a peça apresentada e use **Repetir confirmação**. A mesma chave recupera o primeiro resultado quando a loja, a pessoa e a intenção coincidem. Quando já existir um modelo com aquele código, volte à lista e abra o rascunho salvo. Se a compra falhar porque o preço mudou ou a peça saiu do ar, consulte o histórico antes de escolher de novo.

### Conferência entre versões

O [contrato](../contracts/openapi.json) preserva `/api/display-offer` e `/api/catalog` para a titular. A lista pública em `GET /api/collection` entrega só modelos adicionais publicados. O painel usa `GET /api/catalog/items`, cria em `POST /api/catalog/items` e consulta ou altera em `/api/catalog/items/{sku}`. Cada página contém até 12 itens. Quando `next_after` for diferente de `null`, use-o como `after` na próxima leitura.

Em `./dev restore-test`, os [testes de integração](../api/tests/test_products_postgres.py) verificam a grade no pedido, o código nas duas lojas e a recuperação dos registros em PostgreSQL. A [jornada no navegador](../web/e2e/products.spec.ts) acompanha a criação, publicação, compra e retirada. A [decisão 033](decisoes.md#adr-033--identidade-da-camisa-e-grade-de-tamanhos) descreve a compatibilidade e o recuo.

## Como conferir a retenção

Uma descrição incorreta na camisa da Aurora deve impedir a venda daquela oferta, mesmo que a Maré tenha uma camisa de código idêntico. O ensaio manual altera o ambiente de desenvolvimento. Para repetir com dados descartáveis, use `./dev ui-check`.

1. Na Aurora, guarde o recibo de uma compra de teste e salve um rascunho sem publicar. Mantenha aberta outra aba na vitrine. Na Maré, anote o preço de `ORLA-27`.
2. Entre na [central com a chave de teste](suspensao.md#moderação-na-central), consulte as lojas e escolha **Moderar catálogo**. Confirme cada consulta com a chave. Localize `aurora.localhost` e `ORLA-27`. Compare preço, tamanhos e revisão com a vitrine. O nome privado do rascunho deve estar ausente.
3. Escolha **Reter ORLA-27** na Aurora. Cancele com Escape e confira o retorno do foco. Reabra a confirmação, marque **Descrição incorreta** e confirme com a chave. Guarde o recibo. Se a conexão cair, consulte a fila outra vez antes de agir. A retenção confirmada mostra o motivo e o recibo.
4. Recarregue as duas vitrines. A camisa continua disponível na Maré. Na Aurora, uma nova compra com a revisão anterior deve falhar. O recibo da compra anterior continua acessível. Volte ao painel da Aurora. A editora pode corrigir o rascunho e salvar. A publicação fica bloqueada.
5. Consulte novamente a fila na central. Confira o endereço, o código e o motivo original, escolha **Liberar**, marque **Pendência resolvida** e confirme com a chave. A oferta sai da fila e continua fora da vitrine. Entre novamente no catálogo da Aurora e confira o rascunho antes de republicar.

### Provas e limites

A OpenAPI 0.14.0 acrescenta `held` ao estado comercial e os comandos `POST /api/listing-challenges` e `POST /api/listing-reviews`. A central consulta a fila com nova prova e sem armazenar seu conteúdo em cache. O cursor é exclusivo. Cada nova página substitui a anterior na sessão. Se outra aba mudar a página ou a revisão, atualize a consulta antes de decidir. O motivo e o recibo ficam no painel da plataforma.

- `./dev test api` cobre as combinações de motivo e ação. `./dev integration` inclui a [disputa de duas operadoras](../api/tests/test_listings_postgres.py), troca de alvo, mudança de preço, revogação, repetição e compra com oferta antiga.
- `./dev ui-check` percorre a [retenção com resposta perdida](../web/e2e/listings.ts), a consulta do recibo, a liberação e a nova publicação pela editora. A chave virtual é exclusiva do ensaio.
- `./dev restore-test` confere 16 compras fictícias, duas camisas titulares, 20 modelos adicionais, 53 decisões comerciais e três decisões de moderação. O ensaio compara permissões e recibos e invalida a autorização pendente. Para recuar, siga a [ADR 035](decisoes.md#adr-035--retenção-de-uma-oferta).
