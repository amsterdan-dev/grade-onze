# Ativação da loja em ambiente fictício

Na entrega 02, uma proposta exige duas decisões distintas. A confirmação comprova o acesso à caixa de teste. A análise decide se a confecção pode publicar o endereço solicitado. A [decisão 020](decisoes.md#adr-020--ativação-e-primeiro-vínculo) separa a abertura da vitrine do primeiro acesso da titular.

## Ensaio da União do Vale

1. No clone do Grade Onze, rode `./dev up`. Siga o [cadastro](vendedores.md#conferir-o-fluxo) com União do Vale, `uniao-vale` e `camisas@example.test`. Guarde o protocolo e [confirme o contato](vendedores.md#confirmar-o-contato) usando a caixa local. O endereço da loja continua fechado.
2. Na mesma pasta, rode `./dev review` e informe o protocolo. A ferramenta usa um serviço descartável com papel de banco próprio. Confira o nome e o endereço no parecer fictício abaixo. Não use documentos ou dados pessoais reais.
3. Digite o endereço completo, a referência e a decisão. Enter na decisão cancela o processo. Uma recusa é definitiva para esse protocolo. Para ensaiar uma recusa, faça uma solicitação separada.
4. Após a aprovação, abra [a nova vitrine](http://uniao-vale.localhost:5173/) na porta anunciada pelo comando. O nome, o subdomínio e o aviso de preparação identificam a loja. O painel continua exigindo uma sessão. O cadastro ainda não habilita o acesso da titular.

| Exemplo de parecer | Valor |
| --- | --- |
| Confecção fictícia | União do Vale |
| Endereço completo | `uniao-vale.localhost` |
| Referência da análise | `FIC-409343` |
| Resultado da conferência simulada | `aprovar` |

A referência representa uma análise externa simulada. A ferramenta verifica a correspondência da proposta confirmada, do endereço digitado e da decisão gravada. A validação de documentos reais, a autenticação reforçada da equipe e o painel de moderação da plataforma ficam fora desse simulador.

## Restrições de acesso

- Apenas um protocolo confirmado de `.localhost` com contato `.test` produz a prévia. A pessoa que opera o simulador recebe nome e endereço, sem o e-mail, o código de confirmação nem uma lista das demais propostas.
- A API, o trabalhador e a vitrine não recebem a credencial de `grade_review`. A conta da análise não pode consultar tabelas privadas nem alterar o cadastro de hosts diretamente. O provisionamento dos testes e do desenvolvimento concede permissão nas duas funções de análise, nas duas de convite da titular e nas duas de convite de equipe. O [simulador de papéis](equipe.md) também dispõe de prévia, registro e consulta do recibo por funções específicas. A [migração 0007](../api/migrations/versions/0007_review.py) deixa a execução pública revogada. A composição de produção não inclui o simulador.
- Para aprovar, a ferramenta exige um endereço da lista `STORE_HOSTS` que a renderização da vitrine também utiliza. No desenvolvimento estão previstos `aurora.localhost`, `mare.localhost`, `aurora-norte.localhost` e `uniao-vale.localhost`. A lista permite consultar o host na API. Somente o cadastro de hosts ativos no PostgreSQL libera a vitrine.
- Um nome comercial pode se repetir. O protocolo, a referência da confirmação, o nome e o endereço são conferidos de novo dentro da transação. Uma mudança de contato, de nome ou de endereço durante a análise exige uma nova leitura.

## Concorrência e falhas

A decisão bloqueia a solicitação e usa a unicidade do host para arbitrar propostas distintas. Uma loja suspensa conserva o endereço. A aprovação registra host, perfil, vínculo da titular, parecer e estado da solicitação na mesma transação. A conta nasce inativa e sem senha utilizável. O contexto de loja anterior é restaurado antes de concluir a operação. Uma recusa preserva apenas a decisão e fecha a análise.

Se o resultado se perder, repita o comando com o mesmo protocolo, a mesma referência e a mesma decisão. O resultado vem do registro existente. Tentar mudar a decisão ou a referência causa conflito. Se outra proposta receber o endereço primeiro, a perdedora continua pendente. Não emita uma nova aprovação sem conferir a situação.

## Convite da titular

Depois de aprovar a União do Vale, mantenha `./dev up` em execução e abra outro terminal. Use o mesmo protocolo da análise e o host completo `uniao-vale.localhost`. A operação ocorre somente no simulador local.

1. Rode `./dev invite`. Informe o protocolo, o endereço completo e `enviar`. A ferramenta não pede o e-mail. O PostgreSQL confere a loja, a decisão e a titular pendente e usa o contato da proposta confirmada.
2. Abra a [caixa de teste](desenvolvimento.md#caixa-de-e-mail-local). Confira o assunto **Primeiro acesso da titular** e o endereço da loja. A mensagem contém um código diferente do usado na confirmação de contato. A validade é de 30 minutos. Não copie os códigos no terminal, nos registros de teste nem no PR.
3. Para testar uma revogação, rode `./dev invite` com os mesmos dados e `revogar`. A confirmação de revogação aparece no terminal. Ao repetir, nenhuma autorização pendente deve ser encontrada. A mensagem anterior pode continuar na caixa.
4. Para substituir um convite, aguarde um minuto e use `enviar`. São permitidas até três emissões em 15 minutos, incluindo as revogadas. Só a emissão mais recente pode permanecer pendente. Suspensão, alteração do endereço e mudança de identidade encerram o convite anterior.

A emissão mantém a conta inativa. Prossiga com o convite mais recente que ainda não foi revogado. Para o ensaio completo, use somente dados de teste e uma senha gerada para o laboratório.

### Primeiro acesso

1. Abra o [painel da União do Vale](http://uniao-vale.localhost:5173/painel) na porta de `./dev up`. Escolha **Recebi um convite** e mantenha a opção **Titular**. Compare o endereço na ilustração com o da mensagem. Duas lojas podem ter o mesmo nome.
2. Copie os 43 caracteres do convite. O código de confirmação de contato é para a etapa anterior. Crie uma senha de 15 a 128 caracteres, repita e escolha **Aceitar convite**. A senha pode conter espaços. Evite sequências previsíveis.
3. Depois de **Convite aceito**, escolha **Ir para a entrada**. Entre com `camisas@example.test` e a senha recém-criada. Confira **Somente leitura** e a ausência de **Salvar nome**. A titularidade fica registrada, mas editar a loja depende da etapa de administração de acessos e autenticação reforçada.
4. Encerre a sessão e tente reutilizar o convite. O código não pode abrir outra conta ou trocar a senha. Se o navegador perder a resposta do aceite, tente entrar com a nova senha antes de solicitar outro convite. A operação cria a credencial e não inicia uma sessão.

O aceite tem efeito uma vez. Se o convite venceu ou foi revogado antes do uso, repita a emissão. A loja suspensa não aceita a operação. Após o aceite, o operador local perde a capacidade de emitir convites para essa titular. Se esquecer a senha, siga a [recuperação de acesso](recuperacao.md). Não use senhas reais ou compartilhadas com outro serviço.

### Falha de envio

A gravação termina antes do envio. Se o Mailpit recusar a mensagem, o sistema invalida somente a emissão que falhou. Uma falha tardia não revoga um envio mais recente. Se o processo cair após a gravação ou o banco ficar indisponível, o resultado pode ser incerto. Recupere a conexão, use `revogar`, verifique o estado e só então solicite outro convite.

Para interromper a simulação, suspenda os envios e revogue os convites pendentes antes de voltar à versão anterior. Preserve as migrações 0008 e 0009 e o histórico. Se for necessário interromper o aceite, retire o acesso à rota e ao POST de primeiro acesso antes de retornar à versão anterior. Não reponha provas de convites aceitos. A [prova com WAL](../scripts/restore.sh) reabre apenas o auxiliar isolado e elimina as provas de convite restauradas antes de liberar qualquer acesso.

## Convite de equipe

O laboratório separa o aceite da titular do ingresso de outra pessoa. Conclua o [primeiro acesso](#primeiro-acesso) da União do Vale e saia do painel. Quem opera o terminal usa a conta técnica da análise local. O painel ainda não tem funções administrativas de equipe.

1. Execute `./dev team-invite`. Informe o protocolo aprovado da União do Vale, `uniao-vale.localhost` e `reserva@example.test`. O endereço da pessoa deve ser novo na loja, mesmo se a conta anterior estiver inativa. Confira o destino antes de digitar `enviar`.
2. Na caixa local, procure **Convite de equipe**. Confira o endereço completo da loja. Em **Painel da loja**, escolha **Recebi um convite** e marque **Equipe**. Se mudar a seleção, o formulário apaga o código e as senhas. A opção **Titular** não aceita esse código.
3. Digite o código e crie a senha em até 30 minutos. Entre separadamente com `reserva@example.test`. O painel deve informar **Somente leitura**. Verifique que o convite não funciona uma segunda vez.
4. Repita a emissão com `banco@example.test`. Antes de aceitar, repita o comando com os mesmos dados e digite `revogar`. O código deve ser recusado. Repetir a revogação informa que não há convite pendente. A revogação de um convite não remove um vínculo já criado.

Cada destinatário pode receber uma emissão por minuto e até três em 15 minutos. A loja pode emitir até 30 no mesmo período. Reenviar substitui somente o convite daquele destinatário. A suspensão, a mudança do endereço da loja, a troca de titular ou a mudança de acesso da titular invalidam os convites pendentes. A [decisão 024](decisoes.md#adr-024--convites-de-equipe-para-consulta) registra os limites do ensaio.

## Como conferir e voltar

- `./dev test api` verifica a identificação inequívoca do endereço e a referência de parecer. `./dev integration` cobre acesso negado, disputa, decisão repetida, conflito, rollback e recusa de entrada antes do convite.
- `./dev restore-test` reconstrói dez lojas no auxiliar e confere a transferência e a remoção registradas no [ensaio de papéis](equipe.md#verificações). A titular pendente continua sem acesso. A recuperação mantém a integrante aceita com permissão de leitura e revoga as sessões e os convites pendentes de ambos os tipos. O código de recuperação pendente perde a validade e o registro do código consumido permanece. A reconciliação completa do histórico de acessos, segundo I3 e D7, ainda será feita na entrega 07.
- `./dev ui-check` prepara uma segunda Aurora por meio dos casos de uso, com confirmação em memória e entrega do convite no Mailpit. A [jornada](../web/e2e/opening.spec.ts) abre a Aurora Norte, confere a ausência dos produtos e dados privados da outra loja e navega até a Aurora original.
- A [segunda jornada de equipe](../web/e2e/enrollment.spec.ts) usa a União do Vale com a titular já ativa, sem depender da ordem dos testes da Aurora Norte.
- Para interromper o ensaio, suspenda as emissões no terminal e bloqueie os endpoints de aceite. Preserve o histórico. Uma versão antiga da vitrine pode aplicar uma coleção de demonstração a uma nova loja. Antes de voltar, restrinja a entrada web aos hosts compatíveis e mantenha as novas lojas fora da rota pública. Não execute um downgrade que apague titulares ou decisões.
