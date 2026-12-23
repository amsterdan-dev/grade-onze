# Tarefas de uma loja

A fila pertence ao módulo de plataforma. A limpeza de sessões é o primeiro consumidor em execução. A exportação de perfil é uma operação interna que exercita a delegação no banco. Ainda não há rota para solicitar ou baixar um documento.

```mermaid
sequenceDiagram
    participant P as Produtor
    participant B as PostgreSQL
    participant D as Despachante
    participant E as Executor
    P->>B: Gravar loja, identidade e finalidade
    D->>B: Assumir uma tarefa elegível
    B-->>D: Loja, tarefa, posse, geração e validade
    D->>E: Entregar a posse
    E->>B: Nova transação com contexto local
    B-->>E: Tarefa da posse vigente
    E->>B: Conferir autorização e realizar ação
    E->>B: Conferir posse e concluir na mesma transação
    alt Posse ainda válida
        B-->>E: Commit
    else Perdeu a posse
        B-->>E: Rollback inclusive do documento
    end
```

## Limites de acesso

| Papel | Operação permitida |
| --- | --- |
| `grade_app` | Enfileira a exportação na loja do contexto com membro que pode editar e host ativo. O produtor deve obter a identidade da sessão validada |
| `grade_dispatch` | Agenda a limpeza, chama `claim_task()` e lê somente as contagens operacionais e o atraso das tarefas. Continua sem consulta direta a sessões, membros, documentos e fila |
| `grade_worker` | Com a posse vigente, lê e bloqueia uma tarefa. A política recusa alterações diretas. A rotina de conclusão confere a posse novamente |
| `grade_schema` | Migra e é proprietário das funções. A política global se limita aos metadados da fila. Os registros privados continuam sujeitos ao contexto de loja |

As funções privilegiadas fixam o caminho de pesquisa, qualificam as tabelas e excluem a execução por `PUBLIC`. O trabalhador usa dois pools e transações distintas. Não tem as credenciais da aplicação ou das migrações. A separação limita os privilégios de cada conexão. As duas credenciais do trabalhador continuam no mesmo processo, que é uma fronteira de confiança.

Antes de consumir, o trabalhador mede o atraso vencido das tarefas agendadas. As rotinas `queue_health()` e `finance_health()` da [revisão 0035](../api/migrations/versions/0035_queue_health.py) entregam agregados ao despachante. A segunda verifica cada loja com contexto próprio e restaura o contexto anterior. A medição tem transação e limite de tempo separados. Se essa leitura falhar, o [monitor](operacao.md#diagnóstico-de-uma-loja) avisa e o trabalhador segue para a fila. Um erro na própria execução da tarefa ainda interrompe a transação.

## Vida da tarefa

- `platform_tasks` identifica a tarefa por loja e UUID. Armazena tipo, autor ou referência, estado, próxima execução, tentativas, titular da posse, geração e vencimento. Não recebe payload do navegador. O despachante ordena por vencimento e identidade e ignora linhas bloqueadas.
- Cada posse dura 30 segundos. Uma retomada muda o titular e incrementa a geração. As consultas da fila têm limite de 5 segundos por instrução. Uma posse vencida perde acesso mesmo antes de outra tentativa. Após o terceiro abandono, o despachante retém a tarefa. Cada chamada trata até 100 abandonos sem esperar por uma linha bloqueada.
- `cleanup` é única por loja. A cada passagem remove documentos vencidos e, em loja ativa, até 250 sessões expiradas. Volta a `pending` com intervalo de um minuto. O trabalhador verifica a fila a cada dez segundos e para entre tarefas ao receber TERM. Cada ciclo assume até 100 tarefas.
- `export` exige que a loja continue ativa e o membro conserve a permissão de edição. A partir de `0004_membership`, o banco grava a [revisão do vínculo](lojas.md) ao aceitar a solicitação. A transação bloqueia o vínculo durante a emissão e exige a mesma revisão, inclusive depois de retirar e devolver o acesso. Se o acesso foi removido, registra `revoked` sem documento. O sucesso grava `done` junto com um registro de `store_exports` por loja e tarefa, restrito ao nome e à revisão do perfil, com referência ao solicitante e validade de um dia. A remoção ocorre na limpeza seguinte ao vencimento, inclusive se a loja tiver sido suspensa depois da emissão.
- `reconcile` representa uma obrigação da plataforma, independente da permissão de quem solicitou a exportação. O teste usa uma venda fictícia e confere a referência dentro da transação da loja correta. Sem o conciliador da entrega 03, a tarefa permanece em `held`. Nenhum provedor é chamado.

## Operação e retorno

Uma tarefa `held` requer investigação. Conferir loja, finalidade, origem, estado da operação e geração em ambiente autorizado. Não trocar a loja, presumir uma autorização nem reenviar um efeito financeiro. Preservar os metadados para análise. O tratamento de obrigações financeiras e a retenção do histórico serão revistos com os respectivos módulos.

A revisão `0002_tasks` adiciona tabelas, índices, políticas e funções. Não reescreve tabelas anteriores. Provisionar os dois papéis do trabalhador antes da migração. Em caso de falha, interromper o novo consumidor, verificar o estado da transação e conservar o banco. A versão anterior pode continuar usando as tabelas da fundação. Voltar ao conjunto anterior validado, mantendo as tarefas pendentes para retomada controlada. Não executar downgrade destrutivo. Na volta à nova versão, conferir as posses expiradas e os resultados já gravados.

## Prova B3 em Docker

1. `./dev unit` cobre as decisões de autorização, os limites do ciclo e o tratamento de uma posse antiga.
2. `./dev integration` inicia PostgreSQL vazio. Na mesma conexão, alterna Aurora, Maré e Aurora com rollback. Confere a recusa de leitura pelo despacho, a ausência de documento depois de revogar a edição, a conciliação simulada da outra loja e uma emissão válida única. Também força posse vencida, repetição, abandono, bloqueio e origem incerta.
3. `./dev restore-test` instala a revisão anterior com dados, migra, repete a integração e recupera a base com WAL. A prova de recuperação cobre lojas, recibos e revogação de sessões.
4. `./dev smoke` interrompe uma migração, sobe as imagens, verifica as sessões e confirma que as duas lojas ativas concluíram a limpeza e reagendaram o trabalho. A saída dos processos também é conferida.

A primeira execução da conclusão sob a política de linha recusou a remoção da posse. A função de conclusão passou a conferir o vínculo e o resultado permitido antes de liberar a tarefa. Outras duas regressões mostraram leitura após vencimento e espera em uma linha bloqueada na terceira tentativa. Os testes verificam ambos os limites no banco.
