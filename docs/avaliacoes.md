# Avaliações de entrega da loja

A [vitrine](http://aurora.localhost:5173/loja) mostra o nome e o endereço da fornecedora. Junto à coleção, a média resume entregas de compras avulsas da loja inteira. Escolher outra camisa ou filtrar tamanhos conserva a mesma média. Trocar de domínio consulta outra loja.

## Como avaliar

1. Entre como titular no [atendimento](http://central.localhost:5173/atendimento) e confira o domínio junto ao número do pedido. Consulte [como localizar a compra](atendimento-web.md#como-localizar-a-compra).
2. Depois da entrega ou retirada confirmada, escolha de uma a cinco estrelas. É possível avaliar mesmo sem abrir ocorrência.
3. Deixe **Contribuir com a média da loja** desmarcado para manter a nota privada. Marque apenas se quiser que ela passe pela moderação para compor a média pública. Com uma única contribuição publicada, a média revela o valor dessa nota.
4. Use **Avaliar entrega** uma vez. Se a resposta se perder, consulte o pedido antes de repetir a ação. Uma nota registrada aparece no detalhe.

As notas privadas anteriores continuam privadas. A autorização se aplica somente à avaliação enviada naquele pedido. A fila de moderação recebe a nota, a referência da avaliação, o estado e a identificação da loja. O resumo público contém somente a quantidade e a soma das estrelas publicadas.

## Como moderar

No ambiente descartável, entre na [moderação](http://central.localhost:5173/moderacao) com a conta de avaliações. No primeiro acesso, escolha **Usar chave de acesso** e conclua o cadastro no dispositivo. A permissão para revisar avaliações é independente da suspensão de lojas e da revisão de catálogo.

1. Selecione **Moderar avaliações**. Cada leitura, inclusive ao mudar de página, exige uma confirmação com a chave. Cada página comporta até 12 avaliações.
2. Confira nome e domínio, código da avaliação, estrelas, estado e revisão. Em uma pendência, escolha **Publicar avaliação** ou **Reter avaliação**. Uma avaliação retida pode ser publicada após nova conferência. Uma publicada pode ser retida e sair da média.
3. No diálogo, confira novamente loja, nota e efeito. Selecione o motivo compatível e confirme com a chave. Esc cancela antes do envio. Depois do envio, **Interromper espera** interrompe apenas a espera pela resposta.
4. Confira o recibo e a fila atualizada. Se faltar confirmação, escolha **Consultar fila** antes de decidir de novo. Use **Sair** ao concluir.

## Como conferir o resultado

Volte à vitrine e retome o foco ou recarregue. Três entregas com 11 estrelas ao todo aparecem como média 3,7 de 5. Sem contribuições publicadas, a vitrine indica essa ausência. Se a consulta falhar ou o total for incoerente, **Consultar avaliações da loja** permite tentar novamente e o catálogo segue disponível.

Os [testes de regras](../web/tests/ratings.test.ts) conferem autorização, média, revisão, motivos e recibos. A [jornada no navegador](../web/e2e/ratings.spec.ts) usa pedidos fictícios, autenticação por chave virtual e uma operadora própria para a fila. Ela confere o isolamento entre lojas, a retenção após publicação e a recuperação de falha na vitrine.
