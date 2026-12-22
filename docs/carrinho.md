# Da escolha da camisa à revisão do pedido

Ana e Bia querem camisas azuis do tamanho M. Ana usa a 10. Bia trocou a 11 pela 12. A editora da loja precisa saber qual camisa mudou, mesmo quando a cor, o tamanho e o preço coincidem. A cliente precisa conferir as duas estampas no pedido. Esse é o caso D6.

## Experimentar duas lojas

Execute `./dev up` conforme o [guia de desenvolvimento](desenvolvimento.md). O roteiro usa a conta fictícia `lia@example.test` e a senha local de demonstração indicada no guia. Não inclua valores de acesso em capturas. Para ensaiar sem alterar o seu carrinho local, use `./dev ui-check`.

1. Abra a [loja da Aurora](http://aurora.localhost:5173/loja). Procure `ORLA-27` por nome ou código, filtre por azul e M e selecione **Buscar**. Abra **Guia de medidas**. Compare uma camisa estendida em superfície plana com os valores em centímetros. O exemplo M tem 51 cm de largura entre as axilas e 70 cm do ombro à barra.
2. Entre na loja. Confira o endereço da Aurora e o código `ORLA-27-AZ`. Selecione M e uma unidade. Digite **ANA 10** no campo **Estampa** e selecione **Adicionar ao carrinho**. Faça outra inclusão com **BIA 11**.
3. Escolha **Editar peça 2**, troque a estampa para **BIA 12** e selecione **Salvar peça**. Recarregue a página. Confira as duas camisas. Remover a segunda preserva **ANA 10**. Para seguir o exemplo de preço abaixo, deixe as duas peças no carrinho.
4. Na [loja da Maré](http://mare.localhost:5173/loja), entre com a mesma conta. A Maré tem outro carrinho. Adicione a camisa azul M com **ANA 10**. Tente incluir outra azul M com **BIA 11**. A loja explica a restrição. A primeira peça permanece intacta. Outra cor ou outro tamanho pode receber uma estampa diferente.
5. Volte à Aurora. Em **Entrega e cupom**, selecione **Entrega por R$ 15,00** e informe `TORCIDA10`. Selecione **Aplicar condições** e confira o total antes de **Revisar pedido**.

## Conferir os valores

A Aurora começa com preço de R$ 149,90 por camisa. Se a [editora já alterou a oferta](catalogo.md), use o preço atual. O exemplo supõe quantidade um em cada linha.

| Parcela | Retirada | Entrega |
| --- | ---: | ---: |
| Duas camisas | R$ 299,80 | R$ 299,80 |
| Desconto de 10% | − R$ 29,98 | − R$ 29,98 |
| Frete | R$ 0,00 | R$ 15,00 |
| Total com o cupom | R$ 269,82 | R$ 284,82 |
| Total se o cupom vencer antes de confirmar | R$ 299,80 | R$ 314,80 |

O servidor calcula o desconto sobre os produtos em centavos de real. Arredonda uma única vez para o centavo mais próximo, incluindo meio centavo no valor superior. A entrega no simulador tem preço fixo. O cupom vale por 15 minutos a partir da aplicação. Repetir as mesmas condições durante esse prazo preserva a validade inicial.

Para reproduzir T1, deixe o cupom vencer com a revisão aberta. Uma confirmação antiga deve ser recusada. Em **Atualizar carrinho**, confira o preço sem desconto e a nova revisão. A compra exige nova confirmação. Quando o pedido já foi gravado, o vencimento posterior do cupom preserva o total aceito.

## Identificar a escolha

| Referência | O que identifica | Quando muda |
| --- | --- | --- |
| SKU da variante | Modelo e cor. O tamanho é um campo separado | Ao escolher outra variante |
| Identificador da linha | Uma peça ou quantidade com a mesma estampa | Ao criar outra linha. A edição mantém o identificador |
| Revisão da oferta | Nome, preço e publicação daquela camisa | Quando a loja ou a plataforma altera a oferta |
| Intenção e revisão do carrinho | O conjunto de escolhas e condições apresentado à pessoa naquela loja | A cada alteração, no vencimento do cupom ou após a conversão em pedido |
| Chave de idempotência | Uma solicitação de alteração | A cada nova decisão. A repetição da mesma operação conserva a chave |

O carrinho comporta 20 linhas e de uma a dez unidades por linha. A estampa é opcional. O servidor aceita até 40 caracteres de entrada e guarda no máximo 20 após normalização Unicode, conversão para maiúsculas e ajuste dos espaços. Aceita letras, algarismos decimais, espaços, hífen e apóstrofo. É preciso haver uma letra ou algarismo. Na Maré, linhas com o mesmo SKU e tamanho devem ter estampas iguais, inclusive quando uma delas está sem estampa.

A disponibilidade da vitrine pode mudar durante a edição. A [reserva de estoque](estoque.md) ocorre ao aceitar o pedido. A escolha de cor independe do carregamento da imagem. Confira o nome da cor e o SKU na tela. Nos modelos adicionais da coleção Orla, a opção verde permanece indisponível neste ensaio.

## Integrar com a API

- `GET /api/shop` aceita `q`, `color`, `size` e `after`. A busca trata o texto literalmente, sem distinguir maiúsculas e minúsculas. A página pública traz até 12 modelos e um cursor exclusivo sobre o SKU do modelo. A cor e o tamanho filtram em conjunto a grade disponível. Sem filtros, um modelo esgotado pode continuar visível.
- `GET /api/cart` requer sessão da loja, permissão de compra e o cabeçalho `X-CSRF-Token`. A primeira leitura prepara a intenção compartilhada entre abas. Uma nova leitura após o vencimento remove o desconto e atribui outra intenção. Não use cache compartilhado.
- `POST /api/cart` também valida origem e `Idempotency-Key`. Os comandos `add`, `edit`, `remove` e `terms` levam a intenção e a revisão vistas pela cliente. Consulte os campos obrigatórios no [OpenAPI](../contracts/openapi.json). Informe `null` nos campos sem aplicação. O preço vem da oferta identificada pelo servidor.
- Quando uma aba altera o carrinho antes da outra, a gravação atrasada recebe `409`. Consulte o carrinho antes de decidir de novo. A repetição exata de uma operação já gravada devolve seu resultado original, mesmo que a tela atual esteja em uma revisão mais recente. A mesma chave com dados diferentes é recusada. O servidor revalida a permissão antes de revelar um recibo.

A [porta de aceite](../api/src/marketplace/modules/commerce/public.py) oferece ao checkout a leitura sob bloqueio e a conversão do carrinho revisado. A [migração 0020](../api/migrations/versions/0020_carts.py) delimita os dados por loja e pessoa. O aceite confere novamente a publicação, o preço e a validade. A criação do pedido, a reserva e a troca da intenção compartilham a transação. Se uma etapa falhar, a cliente conserva o carrinho.

## Repetir as provas

- `./dev test api` inclui [D6, F4 e T1 no domínio](../api/src/marketplace/modules/commerce/tests/test_cart.py). O relógio avança até o instante exato do vencimento.
- `./dev integration` inclui [duas sessões em PostgreSQL](../api/tests/test_carts_postgres.py). Compare a operação simultânea, a edição em duas lojas e a tentativa de ler um recibo depois da revogação do acesso.
- `./dev ui-check` exercita a [vitrine no navegador](../web/e2e/shop.spec.ts), inclusive o atraso das imagens e a edição independente de duas estampas.
- `./dev restore-test` verifica as políticas de acesso e compara os carrinhos e os recibos de alterações antes e depois da recuperação. O [ensaio](../scripts/restore.sh) compara uma soma de integridade sem imprimir as estampas. Se houver divergência, mantenha as escritas fechadas e preserve a base e os recibos para investigação. Antes de voltar a aceitar pedidos, confira o acesso das duas lojas em sessões novas.
