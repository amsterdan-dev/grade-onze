# Suspensão de uma loja

O cadastro de hosts decide se uma loja pode atender. A suspensão de Aurora fecha a entrada pela vitrine e pelas rotas privadas daquela loja. Uma pessoa que também tenha acesso à Maré continua com a sessão da Maré. A mesma pessoa precisa entrar novamente na Aurora depois da reabertura.

## B4 · quem pode fazer o quê

| Operação | Suspensão comercial | Incidente de segurança |
| --- | --- | --- |
| Abrir vitrine, prévia, busca ou carrinho | Retirar da publicação e recusar novas vendas | Mesma retirada e bloqueio |
| Consultar compra anterior | Titular autenticada no marketplace, somente seus pedidos | Responsável designado verifica a identidade por canal seguro |
| Resolver uma ocorrência | Acesso temporário ao caso, com motivo e histórico | Restringir acessos comprometidos e registrar a verificação antes de atender |
| Receber aviso do provedor | Autenticar e conciliar a obrigação da loja pelo vínculo persistido | Mesma obrigação, com credenciais confiáveis e contenção do incidente |

**O que já é executável.** A API resolve o host ativo sob bloqueio compartilhado até o fim da transação. Uma suspensão concluída antes da consulta resulta em 404 para a vitrine, o login, a edição e a leitura privada. A resposta mantém `private, no-store`. Uma operação que já detém o bloqueio conclui antes da suspensão. A alteração para inativa exige uma causa válida e revoga as sessões da loja no mesmo commit. Se a alteração falhar, a revogação também é desfeita. Um cadastro que ainda não foi ativado pode existir sem causa de suspensão.

`grade_app` não acessa diretamente a tabela de hosts ou o motivo. O teste aplica a mudança com a credencial isolada da montagem da base. A interface de moderação terá autorização própria e exigirá confirmação do identificador, nome, subdomínio e revisão. Nunca entregar essa credencial à API. A função de resolução de host devolve somente o identificador ativo.

**Entregas seguintes.** A retirada de listagens e prévias acompanha o catálogo na 02. A recusa de pedidos e a conciliação entram na 03. Na 06, o canal central terá sessão do próprio host, autorização por loja, pedido e titular, e registro de acesso por caso. A prova usa o pedido 42 em duas lojas da mesma titular e uma conta sem relação com a compra. Só a ocorrência da loja suspensa pode ser alterada.

## D2 · cobrança de pedido anterior

A política está em [suspension.py](../api/src/marketplace/modules/platform/domain/suspension.py). Ela decide o encaminhamento para uma compra que já existe. Nenhum estado autoriza uma nova tentativa de pagamento.

| Estado verificado | Decisão |
| --- | --- |
| Tarefa ainda na fila | Revalidar a suspensão antes de emitir. Reter a cobrança com o motivo. Respeitar a reserva |
| Link já entregue, suspensão comercial | Ocultar o link e conciliar. Reter novas ações até a decisão registrada sobre os pedidos anteriores |
| Link já entregue, incidente de segurança | Bloquear a reapresentação. Solicitar expiração quando disponível e consultar o resultado. Sem confirmação, continuar conciliando |
| Expiração solicitada, sem resposta definitiva | Não emitir outra cobrança nem liberar a reserva com base apenas no pedido de expiração |
| Expiração confirmada sem captura | Manter o saldo e liberar a reserva conforme os termos da oferta |
| Captura confirmada, inclusive aviso atrasado | Registrar uma vez, verificar disponibilidade e abrir resolução se houver impedimento de entrega |

Retomar uma venda interrompida por incidente exige liberação do responsável e nova conferência da compra. A ordem de chegada dos avisos não decide qual fato financeiro ocorreu primeiro. Na 03, inverter captura e expiração no simulador e reenviar o aviso. Na 06, resolver com a titular sem iniciar uma segunda cobrança. A implementação atual não movimenta dinheiro nem invalida links externos.

## Como conferir

- `./dev unit` percorre os estados das cobranças nas duas causas e identifica o canal de suporte.
- `./dev integration` abre duas sessões, suspende uma loja, verifica as recusas de leitura e alteração e usa a sessão da outra loja. Reabre a primeira e exige nova autenticação. Também testa motivo ausente, desconhecido ou incompatível, os limites do papel de aplicação e a disputa com uma consulta em andamento.
- `./dev restore-test` adiciona a [prova de migração sob disputa](entrega.md#i7--migração-sob-disputa) e a recuperação da cópia com WAL.

A decisão segue os controles de [autorização por requisição](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) e [contexto de cada loja](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html).
