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

`grade_app` não acessa diretamente a tabela de hosts ou o motivo. A central usa autorização própria e confirma o identificador, o nome, o subdomínio, a revisão e o motivo. O ensaio de baixo nível usa a credencial da montagem da base para simular a reabertura. Essa credencial fica fora da API. A função de resolução de host devolve somente o identificador ativo.

**Atendimento da compra anterior.** A [central](atendimento-web.md) tem sessão própria. O [teste de integração](../api/tests/test_support_postgres.py) cria duas lojas homônimas, ambas com um pedido 42 da mesma titular. A sessão de outra conta não dá acesso ao pedido. O atendimento exige designação, motivo, confirmação da senha e permissão temporária para a ocorrência. Um incidente revoga as autorizações afetadas. O simulador registra a declaração de conferência independente pela equipe. A conferência humana faz parte do piloto.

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

Retomar uma venda interrompida por incidente exige liberação do responsável e nova conferência da compra. A ordem de chegada dos avisos não decide qual fato financeiro ocorreu primeiro. O simulador inverte captura e expiração e repete o aviso. A [central](pos-venda.md) permite resolver o caso com a titular sem gerar uma segunda cobrança. O exercício não movimenta dinheiro nem invalida links externos.

## Como conferir

- `./dev unit` percorre os estados das cobranças nas duas causas e identifica o canal de suporte.
- `./dev integration` abre duas sessões, suspende uma loja, verifica as recusas de leitura e alteração e usa a sessão da outra loja. Reabre a primeira e exige nova autenticação. Também testa motivo ausente, desconhecido ou incompatível, os limites do papel de aplicação e a disputa com uma consulta em andamento.
- `./dev restore-test` adiciona a [prova de migração sob disputa](entrega.md#i7--migração-sob-disputa) e a recuperação da cópia com WAL.

A decisão segue os controles de [autorização por requisição](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) e [contexto de cada loja](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html).

## Moderação na central

Use uma cópia de desenvolvimento com dados descartáveis. O ensaio altera de fato uma loja local. Quem quiser repetir o exercício sem mudar a própria base pode executar `./dev ui-check`. O banco desse comando é isolado e temporário.

1. Execute `./dev up` e abra [a área da operadora](http://central.localhost:5173/moderacao). O endereço é exclusivo da central. Use `operadora@example.test` e a senha local `MODERATOR_PASSWORD` do `.env`. Não compartilhe o arquivo nem registre os valores em capturas.
2. Use a chave de acesso num navegador compatível com WebAuthn. No primeiro acesso, cadastre uma chave de teste. O cadastro termina sem abrir a lista. Use a chave novamente para consultar as lojas autorizadas.
3. Encontre **Campo FC** em `campo.localhost` e `campo-sul.localhost`. Antes de agir, confira o endereço e a revisão. Abra o diálogo pelo teclado, confira as consequências e cancele. O foco volta ao comando da mesma loja. As duas vitrines devem continuar disponíveis.
4. Confira o endereço outra vez, escolha o motivo e confirme com a chave. A vitrine indicada deve sair do ar. As sessões daquela loja ficam inválidas. A outra Campo FC continua aberta com suas sessões. Se perder a resposta, consulte a fila antes de tomar outra decisão. A interface não repete a suspensão.
5. Saia da central. A sessão dura no máximo 15 minutos. Subir o ambiente novamente preserva a chave e a suspensão. Não há botão de reabertura nem recuperação da chave neste laboratório.

### O que resiste à disputa

O [teste com PostgreSQL](../api/src/marketplace/modules/platform/tests/test_moderation_postgres.py) muda a revisão, suspende e reabre a loja e retira o escopo da operadora durante a decisão. Também testa o intervalo entre a consulta e a emissão do desafio. Em cada caso a confirmação antiga deve falhar. Duas confirmações válidas concorrentes só podem produzir um recibo. A recuperação pela cópia base e pelo WAL mantém esse recibo, a suspensão e a loja vizinha ativa. O ensaio apaga as sessões da central e o desafio que ainda aguardava resposta.

A conta é fictícia e exclusiva da instalação local. A [decisão 030](decisoes.md#adr-030--moderação-por-loja-e-por-decisão) descreve os requisitos que ainda impedem o uso por pessoas reais.

## Retirar uma única camisa

Quando o problema está em uma oferta, use a [moderação do catálogo](catalogo.md#como-conferir-a-retenção). A operadora do laboratório pode moderar as ofertas de Aurora e Maré e suspender as lojas Campo FC. Cada função tem sua própria lista de lojas. Reter uma camisa mantém o painel, as demais ofertas e o histórico disponíveis. O provisionamento local concede a permissão inicial uma só vez. Uma permissão revogada continua revogada depois de subir o ambiente de novo.
