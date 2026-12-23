# A camisa escolhida na vitrine

A camisa da Aurora e a da Maré usam a mesma coleção. Cada confecção publica seu preço e decide quais estampas aceita. Ao escolher uma cor, confira a descrição escrita junto do tamanho. A confirmação leva o código daquela variante mesmo se a imagem ainda estiver carregando.

## Escolha uma camisa

1. No [ambiente local](desenvolvimento.md), abra a [vitrine da Aurora](http://aurora.localhost:5173/) e siga **Personalizar minha camisa**. Confira o nome e o endereço da confecção. A [Maré](http://mare.localhost:5173/loja) tem outra sessão, outro carrinho e sua própria cor de destaque.
2. Busque pelo nome ou pelo código base da camisa. Combine cor e tamanho e use **Buscar**. Se você veio de **Coleções**, uma nova busca ou **Limpar filtros** retira o código anterior do endereço. Para consultar mais modelos, use **Ver mais camisas**. Se a próxima página falhar, **Tentar de novo** retoma a partir da última camisa exibida. A disponibilidade pode mudar até a confirmação do pedido.
3. Escolha **Verde** na titular e confirme o código `ORLA-27-VD`. Compare uma camisa sua com o **Guia de medidas**. Um tamanho esgotado fica indisponível. Se a próxima cor não tiver seu tamanho, selecione outro para continuar.
4. Digite **ANA 10** em **Estampa** e confira a prévia nas costas. O campo aceita até 20 caracteres depois da normalização. Deixe em branco para comprar sem estampa. O texto e o número são compostos no próprio navegador. A prévia é uma ilustração de posicionamento, sem compromisso de escala física.
5. Escolha **Entrar para comprar**. Use a conta fictícia indicada no [roteiro do carrinho](carrinho.md). Após a entrada, confira a loja, a cor, o tamanho, a estampa e a quantidade. Selecione **Adicionar ao carrinho**. A entrada na conta, sozinha, não grava a peça.
6. Use **Carrinho** para chegar à lista de peças. Cada linha tem comandos de edição e remoção. Na edição, confira a nova estampa e selecione **Salvar peça**. Para mudar de modelo, cor ou tamanho, remova a linha e adicione a variante correta. Confira **Entrega e cupom** antes de seguir para **Revisar pedido**.

Se a conexão cair durante **Atualizar carrinho**, mantenha a página aberta. A loja mostra a última versão consultada e conserva a edição da peça na mesma sessão. Atualize novamente e confira a estampa e a quantidade antes de salvar. A saída ou a perda de acesso descarta a edição local.

Se a confirmação da compra não chegar, use **Consultar pedido** após recarregar a página. Abra o pedido que a loja encontrou em **Meus pedidos**. Se a consulta ficar indisponível, tente consultar novamente ou fale com a loja. A opção **Revisar carrinho** volta depois que a loja confirma a ausência do pedido e reconhece a intenção da compra.

Ao encontrar **Imagem indisponível**, confira o nome da cor, o código da variante e o tamanho em texto. É possível incluir a peça se a seleção estiver completa. Em caso de dúvida sobre a aparência, recarregue a vitrine e confira a imagem antes de comprar.

## Como verificar a escolha e a conta

Execute `./dev test web` para as [regras de escolha](../web/tests/shop.test.ts) e `./dev ui-check` para os [ensaios de navegador](../web/e2e/shop.spec.ts) com contas descartáveis.

| Risco | Ensaio | Resultado esperado |
| --- | --- | --- |
| Antes da hidratação | Abrir a loja sem JavaScript, diretamente e pelo [link de Coleções](../web/e2e/marketplace.spec.ts) | Nome, preço e guia de medidas permanecem legíveis. Se a camisa saiu da vitrine, **Ver a coleção** volta ao catálogo da loja. A busca e a escolha de tamanho aguardam o React |
| Retorno à coleção | Em `/loja?camisa=ORLA-27`, limpar os filtros e recarregar. Repetir o acesso e pesquisar outro modelo | O endereço volta a `/loja` e a busca anterior não reaparece |
| Paginação | Interromper a segunda página e usar **Tentar de novo** | A primeira página continua visível. A loja repete o cursor e o foco segue para a primeira camisa nova |
| Rascunho da peça | Editar a estampa e a quantidade, interromper a atualização do carrinho, consultar novamente e simular a expiração da sessão | A gravação fica bloqueada até recuperar a leitura. A edição permanece na mesma linha e desaparece quando o acesso expira |
| Busca sem resultado | Remover uma peça do carrinho com a busca vazia, interromper a resposta e consultar o carrinho | O aviso e a confirmação aparecem no próprio carrinho, mesmo sem o formulário de personalização |
| F4 · resposta de outra cor | Atrasar as ilustrações da azul e da branca, escolher verde e interromper sua imagem | Mesmo ao adicionar durante a espera ou após a falha, o servidor recebe a variante verde |
| D6 · linhas iguais com estampas diferentes | Mudar BIA 11 para BIA 12 na segunda linha, reter as imagens anteriores e recarregar | Na Aurora, ANA 10 continua intacta. Na Maré, o painel explica a restrição antes da segunda inclusão |
| Resposta perdida | Tentar incluir sem rede, recuperar a conexão e perder a resposta de uma nova tentativa | O retorno da conexão não dispara a escrita. **Atualizar carrinho** recupera a peça salva uma única vez |
| F2 e T5 · confirmação perdida | [Recuperar uma compra](../web/e2e/orders.spec.ts) após a recarga e em uma segunda aba | A consulta atrasada não apaga o resultado confirmado na outra aba nem dispara um segundo pedido |
| Saída em outra aba | Reter a leitura do carrinho e sair pela segunda aba | A primeira aba apaga os dados privados e ignora a resposta atrasada |

## Como a página é montada

A [rota da loja](../web/src/routes/loja.tsx) prepara a identificação pública da confecção e a primeira página do catálogo ou a oferta do código solicitado. Na consulta de camisas, o [adaptador de servidor](../web/src/api/public.server.ts) admite a lista inicial e a busca por código válido, com cursor de código quando necessário. A [funcionalidade da loja](../web/src/features/shop/index.ts) usa o cliente Orval e confere o código exato, pois outra camisa pode ter esse código no nome.

As ilustrações vetoriais [azul](../web/public/images/shop/blue.svg), [branca](../web/public/images/shop/white.svg) e [verde](../web/public/images/shop/green.svg) foram desenhadas para o Grade Onze. O escudo do sol, a costura da gola e as ondas acompanham a fotografia da coleção. A camisa se eleva levemente ao passar o ponteiro. A preferência por movimento reduzido mantém a peça estática.

A sessão é consultada no navegador. O identificador da visita distingue o cache privado sem usar a credencial como parte da chave. A saída cancela a espera e remove as consultas privadas. A revisão do carrinho fica em memória. O endereço pode indicar a área escolhida ou o código público da camisa. Para rever o que chegou ao servidor, consulte **Meus pedidos** após a entrada.
