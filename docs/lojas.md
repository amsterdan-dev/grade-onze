# Plataforma · nome da loja

Um nome é público. O direito de mudá-lo pertence a quem tem vínculo ativo com permissão de edição naquela loja. Uma pessoa pode ser editora na Aurora e somente leitora na Maré.

## Fluxo de edição

O proxy local conserva o host original. A consulta a `active_hosts` resolve o endereço cadastrado antes de qualquer leitura privada. O host desconhecido ou suspenso retorna 404. O cliente não escolhe a loja no corpo. Os modelos de entrada recusam campos extras.

| Operação no [contrato](../contracts/openapi.json) | Resultado |
| --- | --- |
| `GET /api/storefront` | Nome público da loja ativa |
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
