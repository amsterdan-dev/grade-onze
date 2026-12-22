# Equipe da loja

O [simulador](../api/scripts/team.py) permite experimentar como uma mudança na equipe afeta o painel da União do Vale. Trabalhe apenas com endereços fictícios em `.test`. Use `./dev up` e conclua o [convite da equipe](ativacao.md#convite-de-equipe). A titular inicial é `camisas@example.test` e a integrante é `reserva@example.test`. Guarde o protocolo de aprovação da loja.

A pessoa que opera o terminal representa uma decisão já conferida no laboratório. Conhecer os dois endereços não comprova identidade. A aplicação web não recebe a credencial administrativa. O painel continua mostrando as ações permitidas para cada sessão.

## Consultar a equipe

Use uma conta fictícia e um autenticador virtual em perfil descartável. O ensaio automatizado `./dev ui-check` já cria e remove esse autenticador no Chromium. Para acompanhar a jornada no laboratório, use a loja com a titular e a integrante do exemplo acima.

1. Entre como titular no [painel da União do Vale](http://uniao-vale.localhost:5173/painel). **Somente leitura** se refere à vitrine. Abra **Gerenciar equipe** e confira o endereço completo da loja antes de continuar.
2. Digite a senha atual e selecione **Confirmar identidade**. Na primeira visita, permita o cadastro de uma chave no autenticador de teste. A resposta **Chave cadastrada** ainda mantém a lista fechada.
3. Informe a senha de novo e confirme no autenticador. Confira o e-mail da integrante e a permissão. Feche a equipe ou troque de aba. A lista desaparece. Mesmo sem mudar de aba, a tela fecha a lista em um minuto.
4. Em outro perfil, entre como integrante. A ação pertence apenas à titular, inclusive quando a integrante pode editar a vitrine. No perfil da titular, cancele o pedido do dispositivo. A operação exige nova confirmação.

O laboratório aceita uma chave por vínculo. O prazo do desafio não limita tentativas de senha. Restrinja o simulador ao ambiente de desenvolvimento isolado. Recupere a senha pelo [procedimento de teste](recuperacao.md) se necessário. A chave continua obrigatória. Em caso de perda da chave, interrompa a consulta. A substituição segura e a recuperação independente do fator ainda precisam de validação.

## Decidir pelo painel

A titular pode gerir a equipe mesmo quando está em leitura na vitrine. Abra dois perfis de teste. Em um, entre como titular. No outro, abra o painel de uma integrante. Use uma loja descartável para as mudanças definitivas.

1. Siga a [consulta da equipe](#consultar-a-equipe). No grupo com o e-mail da integrante, escolha **Remover da equipe**. Digite um endereço de loja diferente. A confirmação deve permanecer indisponível. Selecione **Cancelar** e confira o retorno do foco à lista.
2. Selecione **Permitir edição**. Confira o subdomínio da loja, a destinatária e o efeito. Digite a senha da titular, pressione **Confirmar edição** e aprove com a chave. Guarde a referência exibida no recibo.
3. No outro perfil, recarregue a página. Entre novamente e edite o nome da loja. A primeira sessão perdeu a validade com a mudança. Deixe a sessão nova aberta.
4. Na sessão da titular, feche o recibo, consulte a equipe novamente e escolha **Retirar edição**. Confirme a leitura. No outro perfil, tente publicar um novo nome. A escrita é recusada e a entrada seguinte só permite leitura.
5. Para **Transferir titularidade**, confirme o endereço completo da loja e a nova titular. As duas pessoas precisam voltar a entrar. A gestão acompanha a nova titular. Os convites de equipe em aberto são encerrados.
6. Para encerrar um vínculo, a nova titular pode escolher **Remover da equipe**, digitar o endereço e confirmar. O acesso revogado permanece inativo. Apenas a conta escolhida perde o acesso.

A prévia vale por um minuto. Uma nova consulta na mesma sessão substitui a lista anterior. A confirmação usa outro desafio, com validade máxima de dois minutos. Sair da aba ou deixar a lista expirar fecha a tela. Se a resposta se perder, entre novamente e confira a situação antes de iniciar outra ação. Se anotou a referência, é possível [conferir o recibo](#conferir-uma-resposta-perdida).

Use a sequência do simulador abaixo com o estado inicial da loja.

## Mudar o acesso

1. Entre com a integrante no [painel](http://uniao-vale.localhost:5173/painel) na porta indicada por `./dev up`. Confira **Somente leitura**. Deixe a sessão aberta.
2. Em outro terminal execute `./dev team`. Informe o protocolo aprovado, `uniao-vale.localhost`, o e-mail da **pessoa afetada** e depois o da **titular atual**. Confira a prévia. Enter na escolha da ação cancela sem gravar.
3. Digite `editar` e a referência fictícia `FIC-000011`. Para confirmar, digite `editar uniao-vale.localhost reserva@example.test`. A confirmação deve repetir a ação, o endereço da loja e o destinatário. Trocar apenas o endereço por `mare.localhost` cancela a operação.
4. Recarregue o painel. A sessão perdeu a validade. Entre novamente com a integrante. Agora ela pode editar o nome público. A sessão da titular continua válida se já estava aberta.
5. Use as próximas linhas da tabela para testar as outras decisões. Execute `./dev team` uma vez por linha e confirme o efeito no navegador após cada alteração.

| Referência | Ação | Pessoa afetada | Titular no momento da decisão | Resultado |
| --- | --- | --- | --- | --- |
| `FIC-000012` | `consultar` | `reserva@example.test` | `camisas@example.test` | A integrante volta à leitura e precisa entrar outra vez |
| `FIC-000013` | `transferir` | `reserva@example.test` | `camisas@example.test` | A integrante assume a loja. As duas contas ficam em leitura e perdem as sessões. Os convites pendentes da equipe são invalidados |
| `FIC-000014` | `remover` | `camisas@example.test` | `reserva@example.test` | A antiga titular perde o acesso à loja. A nova titular permanece ativa |

A remoção mantém a conta inativa e bloqueia o reingresso pelo convite. Faça a última operação em uma loja fictícia destinada a esse teste. Para repetir apenas a transferência em sentido contrário, faça isso antes da remoção e use uma referência inédita. O simulador não reativa contas.

## Conferir uma resposta perdida

Execute `./dev team`. Informe o protocolo original, o host e o destinatário da mudança. No lugar da titular, escreva `recibo` e informe a referência. O recibo confirma o resultado histórico. A consulta exige a loja ativa e o e-mail atual da pessoa afetada. Se nada for encontrado, confira os dados. Não tente outra referência enquanto o resultado estiver incerto.

```mermaid
sequenceDiagram
  participant O as Operador local
  participant A as Aplicação
  participant B as PostgreSQL
  O->>A: Informar loja e duas pessoas
  A->>B: Conferir titular e vínculo ativo
  B-->>A: Revisões, geração e permissão
  A-->>O: Mostrar prévia sem manter bloqueios
  O->>A: Confirmar ação, loja, destinatário e referência
  A->>B: Bloquear e validar novamente
  alt Prévia atual e referência inédita
    B->>B: Gravar recibo e alterar vínculos e sessões
    B-->>A: Commit
  else Acesso mudou ou referência repetida
    B-->>A: Conflito sem nova gravação
  end
```

## Verificações

- `./dev test api` exercita a [política de confirmação](../api/src/marketplace/modules/platform/tests/test_team_access.py). A titular não pode retirar o próprio acesso. Não há operação de reativação.
- `./dev integration` disputa a mesma revisão com duas decisões, tenta reutilizar uma confirmação após suspensão e devolução da titularidade e comprova a [revogação no painel pela API](../api/src/marketplace/modules/platform/tests/test_team_access_postgres.py). A remoção impede novo login. O [teste do painel](../api/src/marketplace/modules/platform/tests/test_panel_changes_postgres.py) usa duas intenções concorrentes, tenta trocar a destinatária, expira a prévia e confirma a separação entre a API e o operador.
- `./dev ui-check` inclui a [prova com dois perfis](../web/e2e/team-changes.spec.ts) e autenticador virtual.
- `./dev restore-test` confere o histórico de cada canal, a titular atual, os vínculos removidos, a revogação de sessões e o descarte de uma transferência pendente. A reconciliação de alterações posteriores ao ponto restaurado pertence à entrega 07.

Para suspender o ensaio, interrompa o uso da ferramenta. Preserve a migração, os recibos e a revogação das sessões. Confira os limites do [simulador](decisoes.md#adr-025--papéis-e-transferência-da-loja) e a [confirmação específica do painel](decisoes.md#adr-029--uma-confirmação-por-decisão-da-equipe).
