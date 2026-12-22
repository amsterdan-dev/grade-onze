# Uma camisa, duas lojas e dois pedidos de teste

A [Aurora](http://aurora.localhost:5173/) e a [Maré](http://mare.localhost:5173/) vendem a **Camisa titular Orla 2027** com o mesmo código `ORLA-27`. Cada loja define seu preço. A confirmação grava um pedido fictício no PostgreSQL de desenvolvimento, sem cobrança, reserva de estoque, liberação para produção ou envio de mercadorias.

## Conferir as duas compras

Execute `./dev up` na raiz do projeto com [Git e Docker](desenvolvimento.md). Abra uma aba por loja. Use a conta fictícia `lia@example.test` e a senha de demonstração indicada em `DEMO_PASSWORD` no arquivo local `.env`. Mantenha esse arquivo e a senha fora de capturas e relatórios.

| Loja | Tamanho | Quantidade | Preço por camisa | Total esperado |
| --- | --- | ---: | ---: | ---: |
| Aurora | M | 2 | R$ 149,90 | R$ 299,80 |
| Maré | G | 1 | R$ 159,90 | R$ 159,90 |

1. Na Aurora, escolha **M**, informe **2** em **Quantidade** e selecione **Revisar compra de teste**. Se a loja pedir a identificação, preencha o formulário e selecione **Entrar para comprar**.
2. Em **Confira sua compra**, verifique o endereço `aurora.localhost`, o tamanho, a quantidade e o total. Selecione **Confirmar compra de teste**. Em **Compra de teste registrada**, localize o número do pedido e o horário de Brasília.
3. Repita na Maré com **G** e **1**. A sessão desta loja é independente. Confira `mare.localhost` antes de confirmar. Os dois pedidos devem ter números diferentes.
4. Recarregue as duas abas. Em **Minhas compras de teste**, confira os números e valores. Cada loja mostra até dez compras recentes da pessoa conectada. Para testar a separação das sessões, escolha **Sair** na Aurora e consulte de novo a Maré.

Cada pedido aceita uma única linha de 1 a 10 camisas de um tamanho entre P, M, G e GG. A conta de demonstração tem autorização de compra nas duas lojas. A permissão de editar o nome da loja é independente. Na Maré, por exemplo, Lia compra mesmo com acesso de leitura ao painel.

## Se a confirmação falhar

Ao selecionar **Interromper espera**, o navegador para de aguardar a resposta. A loja pode já ter gravado o pedido. Em **Confira o registro**, selecione **Consultar compras**. O navegador procura a confirmação pendente entre os dez pedidos mais recentes.

- Se encontrar o pedido, o navegador exibe o recibo.
- Se o pedido não aparecer, use **Repetir confirmação**. A loja recebe a mesma seleção e a mesma chave. Se já tiver gravado o pedido, devolve o recibo original, inclusive se ele já saiu da lista dos dez mais recentes.

A tentativa pendente fica apenas na memória da página. É possível fechar o diálogo e retomar a tentativa na mesma página, enquanto a sessão e a oferta continuarem válidas. Depois de recarregar, sair da vitrine ou trocar de sessão, consulte o histórico antes de comprar de novo. **Uma nova confirmação pode criar outro pedido.** Se a lista não bastar para identificar o resultado, interrompa o ensaio e confira os registros da loja.

Em **Oferta indisponível**, confira suas compras e escolha **Atualizar vitrine** antes de revisar outra oferta. Mudar o preço ou retirar a camisa da vitrine preserva o recibo anterior. Uma [suspensão da loja](suspensao.md) impede o acesso ao histórico pelo endereço suspenso. Se a sessão mudar em outra aba da mesma loja, a vitrine fecha o diálogo e remove os dados privados da tela.

## Como verificar

- `./dev test api` exercita [as regras da compra](../api/src/marketplace/modules/commerce/tests/test_purchases.py). O [contrato da API](../contracts/openapi.json) separa a consulta pública `GET /api/display-offer` das operações privadas `GET` e `POST` em `/api/demo-purchases`.
- `./dev restore-test` executa os [testes em PostgreSQL](../api/tests/test_demo_purchases_postgres.py) e a [restauração em ambiente auxiliar](../scripts/restore.sh). Confira os pedidos das duas lojas, os preços aceitos, as referências e a revogação das sessões.
- `./dev ui-check` inclui a [jornada no navegador](../web/e2e/demo-purchase.spec.ts). O ensaio corta a resposta depois da gravação na Aurora e interrompe o envio antes da gravação na Maré. O resultado esperado é um pedido em cada loja.

A [decisão 031](decisoes.md#adr-031--compra-de-teste-por-loja-e-pessoa) registra como o sistema evita duplicatas e protege o histórico.
