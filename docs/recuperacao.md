# Recuperar o acesso a uma loja

A entrega 02 usa o Mailpit em desenvolvimento e nos testes. Qualquer pessoa com acesso à caixa local pode ler as mensagens. Use apenas endereços fictícios e senhas descartáveis. O fluxo fica desabilitado na API de produção.

## Testar com duas abas

1. Execute `./dev up`. Na União do Vale, conclua o [primeiro acesso da titular](ativacao.md#primeiro-acesso) ou aceite o [convite de equipe](ativacao.md#convite-de-equipe). Use uma conta ativa. A conta de demonstração da Aurora e da Maré foi criada sem convite e fica fora do ensaio.
2. Na página de entrada da União do Vale, escolha **Esqueci minha senha**. Confira `uniao-vale.localhost` no ingresso. Abra outra aba e entre no painel da mesma loja com a senha atual.
3. Na primeira aba, informe o e-mail convidado e escolha **Pedir código**. A tela é a mesma se você digitar uma conta inexistente. Pedir um código mantém a sessão da outra aba aberta.
4. Abra a [caixa de teste](desenvolvimento.md#caixa-de-e-mail-local). Confira o destinatário e o endereço da loja no assunto **Recupere seu acesso**. Copie os 43 caracteres para o formulário. Se fechou a página, volte a **Esqueci minha senha** e escolha **Já tenho o código**. Não inclua o código em capturas ou registros.
5. Crie e repita uma senha de 15 a 128 caracteres. Escolha **Alterar senha**. O painel da outra aba volta à entrada. A mensagem **Senha alterada** informa a troca sem repetir a senha nem o código.
6. Entre novamente. Confira a permissão anterior. Tente reutilizar o mesmo código e observe a recusa. Uma sessão da mesma pessoa em outra loja continua independente.

## Quando a mensagem não chega

- Confira a caixa, o host, a aceitação do convite e o endereço usado no cadastro. O código de confirmação da central e os códigos de convite têm outras finalidades.
- Cada emissão vale 15 minutos e substitui a anterior. A loja admite uma emissão por minuto e até três em uma janela de 15 minutos por vínculo. As emissões que falharam também contam. O recebimento do pedido não garante envio.
- Uma falha de envio detectada invalida aquela emissão. Se o processo cair depois de responder, a solicitação pode se perder. Confira o Mailpit e repita respeitando os limites. Em caso de dúvida após confirmar, tente entrar com a nova senha antes de pedir outro código.
- Alterar permissões, remover a conta ou mudar sua credencial invalida a prova pendente. Transferir a titularidade invalida as provas das duas pessoas. Suspender a loja ou mudar o endereço invalida as provas da loja inteira.
- Em caso de suspeita de acesso indevido à caixa, interrompa o ensaio. Não use o mesmo canal para comprovar a identidade. A reconfirmação independente do contato permanece como condição para uso real.

## Conferir a implementação

`./dev test api` cobre as decisões do [caso de uso](../api/src/marketplace/modules/platform/application/recovery.py). O [teste de integração](../api/src/marketplace/modules/platform/tests/test_recovery_http.py) disputa o mesmo código com duas senhas. Uma transação termina com 204 e a outra com 422. Só a vencedora permite entrar. O [teste da equipe](../api/src/marketplace/modules/platform/tests/test_team_access_postgres.py) confere os dois códigos durante a transferência.

`./dev ui-check` percorre a [jornada de duas abas](../web/e2e/recovery.spec.ts). `./dev restore-test` restaura o banco em ambiente auxiliar, preserva o consumo e invalida os códigos abertos antes da reabertura. A [decisão 026](decisoes.md#adr-026--recuperação-de-acesso) registra a limitação de uma cópia anterior à troca.
