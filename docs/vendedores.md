# Solicitação de loja

A central recebe propostas de confecções. Na entrega 02, todo o fluxo usa dados fictícios. Use o [ambiente em Docker](desenvolvimento.md). A [decisão de separação](decisoes.md#adr-018--solicitação-e-ativação-de-loja) explica por que a confecção ainda aguarda análise ao receber o protocolo.

## Conferir o fluxo

1. Rode `./dev up`. Abra [Cadastro de vendedor](http://central.localhost:5173/) na porta indicada pelo comando.
2. Preencha União do Vale, `aurora` e `camisas@example.test`. O endereço ocupado devolve o foco ao campo de endereço. O mesmo aviso protege o estado de uma loja suspensa.
3. Troque o endereço por `uniao-vale` e envie com Enter. Guarde o protocolo que acompanha `uniao-vale.localhost`. A consulta dessa vitrine continua indisponível. O pedido fica pendente e nenhuma mensagem sai do ambiente.
4. Para simular uma resposta perdida, rode `./dev ui-check`. O Chromium deixa o banco confirmar e interrompe o retorno. A tela fixa os campos. **Conferir envio** repete a operação e recupera o mesmo protocolo. Recarregar ou fechar a página perde a chave em memória. Um novo envio pode abrir outra solicitação.

## Limites de acesso

A API e o servidor web recebem `MARKETPLACE_HOST`. Só o endereço configurado com prefixo `central.` pode oferecer o formulário. O valor vazio deixa a entrada fechada nas imagens finais. Os hosts das lojas permanecem separados. O SSR apenas consulta `GET /api/seller-intake` no serviço interno fixo. A resposta pública contém o sufixo do endereço.

`POST /api/seller-applications` exige origem idêntica e `Idempotency-Key` UUID v4. O corpo contém `name`, `label` e `contact`. O domínio aplica a mesma regra do nome público de loja. O endereço aceita de 3 a 40 caracteres ASCII, com letras, números e hífens simples entre grupos. O servidor deriva o sufixo. A [biblioteca de validação](https://pypi.org/project/email-validator/) confere a sintaxe do e-mail sem consultar DNS. A propriedade do endereço ainda precisa de confirmação.

| Situação | Resultado |
| --- | --- |
| Solicitação válida ou repetida com os mesmos dados normalizados | 201 com protocolo, endereço solicitado e estado `pending` |
| Outra origem ou host fora da central | 403 por origem ou 404 por host |
| Endereço já atribuído ou chave reutilizada com outros dados | 409 com códigos distintos |
| Endereço reservado, contato inválido ou campos extras | 422 sem reproduzir o contato |
| Quarto protocolo em 15 minutos para um contato | 429. A recuperação por chave continua disponível |

O papel da API executa uma única função para o cadastro. A tabela de propostas tem RLS forçada, sem leitura direta pela API ou associação a um tenant já existente. A função usa nomes de tabela qualificados e caminho de busca fixo. Adquire [bloqueios transacionais](https://www.postgresql.org/docs/current/explicit-locking.html#ADVISORY-LOCKS) na ordem da chave e depois do contato. As comparações usam os valores completos. Uma colisão dos identificadores de bloqueio só gera espera. A resposta e os erros omitem o e-mail. A tela usa o cliente Orval e mantém a tentativa em memória durante a confirmação.

## Verificação e retorno

Rode `./dev unit`, `./dev contract-check`, `./dev restore-test`, `./dev ui-check` e `./dev smoke`. Os [testes de integração](../api/src/marketplace/modules/platform/tests/test_sellers_http.py) exercitam concorrência, limite, isolamento e recusa da leitura direta. A [jornada no navegador](../web/e2e/sellers.spec.ts) também confere teclado, endereço da página, armazenamento local e acessibilidade a 320 px.

Para interromper a entrada, retire o host da central da configuração dos dois serviços, recrie-os e confira o 404. Se necessário, volte o conjunto de imagens anterior. Preserve a tabela da migração `0005_sellers` e os protocolos. A versão anterior ignora a tabela.

Antes de aceitar dados reais, concluir a confirmação de contato, a análise de titularidade e as regras de retenção e exclusão. O limite por contato exige proteção complementar de volume na borda. A validação do endereço da loja deve ser repetida na ativação, sob unicidade no banco. Duas propostas podem pedir o mesmo endereço. O protocolo por si só nunca concede acesso.
