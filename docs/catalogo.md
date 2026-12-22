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
