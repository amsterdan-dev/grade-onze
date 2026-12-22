# Plataforma · nome da loja

Um nome é público. O direito de mudá-lo pertence a quem tem vínculo ativo com permissão de edição naquela loja. Uma pessoa pode ser editora na Aurora e somente leitora na Maré.

## Fluxo de edição

O proxy local conserva o host original. A função `resolve_active_host` resolve o endereço cadastrado antes de qualquer leitura privada. O host desconhecido ou suspenso retorna 404. O cliente não escolhe a loja no corpo. Os modelos de entrada recusam campos extras.

| Operação no [contrato](../contracts/openapi.json) | Resultado |
| --- | --- |
| `GET /api/storefront` | Nome público da loja ativa |
| `GET /api/session` | Exige sessão vigente. Informa host, papel sobre o perfil e CSRF para sair ou editar |
| `POST /api/owner-enrollments` | [Aceite da titular](ativacao.md#primeiro-acesso) com origem exata, código de uso único e nova senha. Retorna 204. A autenticação ocorre separadamente |
| `POST /api/team-enrollments` | [Ingresso na equipe](ativacao.md#convite-de-equipe) com origem exata, código e nova senha. Cria um vínculo de consulta e responde 204 sem sessão. O código da titular é inválido aqui |
| `GET /api/team-access` | Sessão da loja. Devolve somente se a pessoa é a titular. Editar a vitrine e gerir a equipe são permissões independentes |
| `POST /api/team-challenges` | Sessão, origem exata, CSRF e senha da titular. Inicia o cadastro ou a prova de chave. Um novo desafio substitui o anterior da mesma sessão. Prazo de 120 segundos |
| `POST /api/team-roster` | Mesma sessão, origem, CSRF, identificador e resposta do autenticador. O cadastro devolve `registered` e lista vazia. Só `verified` permite [consultar a equipe](equipe.md#consultar-a-equipe) |
| `POST /api/team-change-challenges` | Senha atual e intenção explícita com a prévia da integrante, ação, destinatária e host. Exige vínculo da titular, sessão, origem e CSRF. Emite desafio exclusivo desta decisão |
| `POST /api/team-changes` | Mesma intenção, desafio e resposta do autenticador. Sucesso devolve a referência e a permissão aplicada. A sessão revogada recebe 401. Uma prova trocada, vencida ou repetida em sessão válida recebe 403 |
| `POST /api/password-recovery-requests` | [Pedido local](recuperacao.md) com origem exata na loja ativa. Responde 202 para pedidos válidos, inclusive quando não há conta |
| `POST /api/password-resets` | Origem exata, código de recuperação e nova senha. Revoga as sessões dessa pessoa na loja e responde 204 sem iniciar sessão |
| `POST /api/session` | Origem exata, credenciais, rotação do identificador opaco e token CSRF |
| `GET /api/store` | Exige permissão. Retorna nome, revisão, `ETag` e `X-CSRF-Token` |
| `PATCH /api/store` | Origem, sessão, CSRF, `Idempotency-Key` UUID, `If-Match` e nome. Devolve nova revisão e etiqueta |
| `DELETE /api/session` | Confere origem e CSRF e revoga a sessão |

No ambiente de teste HTTPS e na configuração padrão, o cookie é restrito ao host, Secure, HttpOnly e SameSite=Lax. Em desenvolvimento local por HTTP, usa outro nome e omite Secure. O banco armazena o resumo do identificador opaco. A sessão vence após 30 minutos de inatividade ou oito horas de duração. A autorização é conferida inclusive ao recuperar uma resposta anterior. Referências de implementação da OWASP sobre [sessões](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) e [requisições entre sites](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).

```mermaid
sequenceDiagram
  participant A as Editora A
  participant B as Editora B
  participant S as Plataforma
  participant P as PostgreSQL
  A->>S: Consultar a loja
  S-->>A: Revisão 1
  B->>S: Consultar a loja
  S-->>B: Revisão 1
  A->>S: Confirmar nome com chave A e revisão 1
  S->>P: Autorizar, bloquear linha, conferir e salvar com recibo
  P-->>S: Commit da revisão 2
  S--xA: Resposta perdida
  B->>S: Confirmar com chave B e revisão 1
  S-->>B: 412, conferir a versão atual
  A->>S: Repetir a mesma intenção
  S-->>A: Revisão 2 sem nova gravação
```

Uma nova intenção sem etiqueta recebe 428. Curinga, lista, dois campos ou formato inválido recebem 400. Etiqueta fraca ou vencida recebe 412. A etiqueta forte atual permite prosseguir. Uma chave já conhecida com conteúdo ou revisão diferentes recebe 409. Ações com a mesma chave ficam separadas por loja, pessoa e operação. O recibo identifica o resultado daquele comando mesmo depois de outra edição. Em caso de dúvida, recuperar pela mesma intenção antes de confirmar outra mudança.

O nome vazio, acima de 80 caracteres ou com caracteres de controle é recusado. O servidor normaliza a representação Unicode e remove espaços nas extremidades. Erros de validação usam 422 e omitem os valores enviados.

## Evidência de implementação

Os [testes do caso de uso](../api/src/marketplace/modules/platform/tests/test_edit_store.py) exercitam a regra sem framework. Inicialmente faltava a implementação. Depois, os [testes HTTP](../api/src/marketplace/modules/platform/tests/test_stores_http.py) passaram pelo aplicativo e PostgreSQL reais. Duas sessões confirmaram a mesma revisão, uma recebeu 200, a outra 412. A ordem das vencedoras é livre.

O [teste do contrato](../api/tests/test_contract.py) encontrou `If-Match` opcional e o tipo de mídia dos erros divergente após registrar a última rota. A geração agora usa a lista final de rotas e preserva resposta 428 para a precondição ausente. O cliente vai depender da saída versionada.

## Limites desta entrega

Este é o primeiro fluxo da plataforma. Conferir antes do piloto a revogação em mudanças de privilégio, recuperação de conta, limites contra abuso, política de retenção dos recibos, registros de auditoria e falhas de conexão durante o commit. O ensaio atual simula a perda de uma resposta já confirmada. A integração com o cliente TypeScript exercita as seis precondições, repetição, divergência de chave e conflito de revisão em [Playwright](../web/e2e/storefront.spec.ts).

## O mesmo cadastro em duas lojas

O cenário usa Lia, editora da Aurora e leitora da Maré. Para repetir localmente, use `./dev up` e siga o [guia de desenvolvimento](desenvolvimento.md) para entrar. Mantenha as credenciais no ambiente local.

1. Entre em [Aurora](http://aurora.localhost:5173/painel) e comece a editar o nome, sem salvar.
2. Acesse [Maré](http://mare.localhost:5173/painel) pelo navegador. O novo host exige autenticação quando ainda não existe sessão nele. Nenhuma credencial acompanha a URL.
3. Entre com a mesma pessoa. A tela **Somente leitura** permite ir à vitrine e sair. O painel dispensa a requisição de configurações de edição. Uma chamada direta à operação restrita recebe 403.
4. Saia da Maré e volte pelo navegador. A sessão de Aurora permanece válida e a tela consulta outra vez o nome publicado. O rascunho e a permissão da outra loja não são reaproveitados.

O contrato 0.2.0 acrescenta uma leitura privada, sem identificador de conta, e-mail, lista de empresas ou credencial de autenticação. O cliente Orval recebe a consulta pelo OpenAPI. A tela privada aguarda a sessão da própria origem e exige o mesmo CSRF ao ler as configurações. Em caso de divergência, interrompe a apresentação. Os papéis `viewer` e `editor` descrevem somente o perfil da loja, sem conceder permissão de gestão de equipe ou moderação.

### Revogação

- A sessão pertence ao par loja e pessoa. Uma mudança efetiva de papel, estado, e-mail ou credencial incrementa a revisão de acesso e revoga as sessões daquele vínculo na mesma transação. Exigir nova autenticação mesmo quando uma permissão retorna. Edições do nome público têm uma revisão independente.
- A autenticação bloqueia o vínculo para leitura até a abertura da sessão. A política de linha exclui os vínculos inativos do papel da aplicação. O banco proíbe um vínculo inativo com permissão de edição.
- Na [troca da titularidade](equipe.md), as duas pessoas perdem as sessões e voltam à consulta. Uma geração da titularidade distingue a volta da mesma pessoa de uma autorização que permaneceu válida. Suspender a loja ou trocar o endereço invalida as prévias de gestão.
- A [exportação](tarefas.md) guarda a revisão de acesso na solicitação. A emissão confere o vínculo durante a transação que grava o documento. Retirar e conceder a mesma função não recupera uma autorização antiga.
- Uma troca de sessão em outra aba cancela as consultas privadas, descarta o formulário e desvincula o retorno de edições antigas. Ao restaurar um documento congelado pelo navegador, o painel fica oculto até a nova carga. O servidor sempre confere o acesso. Nenhuma sessão vai para o HTML público.

### Migração e retorno

`0004_membership` começa com os vínculos existentes ativos e a revisão 1. A migração retém exportações inacabadas sem prova da revisão de origem. Antes de atualizar, drenar os trabalhadores e manter as mudanças de vínculo fechadas até a nova versão atender. Conferir as tarefas retidas sem liberar documentos automaticamente.

A API anterior não usa a nova consulta de sessão. Para voltar, retirar a web nova junto com a API e conservar as políticas, os vínculos e as revogações no banco. Manter alterações de acesso e exportações sob contenção até validar a combinação de versões. Não reativar sessões antigas. A recuperação do banco continua revogando as sessões restauradas.

### Como reproduzir

`./dev integration` cobre a promoção, a retirada, a reativação, a expiração absoluta e por inatividade, a sessão de outra loja, o CSRF incorreto e a exportação antiga. `./dev contract-ci` compara o OpenAPI com a base, gera o cliente em pasta temporária e tipa as chamadas. `./dev ui-check` exercita a navegação entre os dois subdomínios e o retorno atrasado de uma edição em outra sessão.
