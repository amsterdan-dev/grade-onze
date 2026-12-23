# Elenco, numeração e grade

Uma jogadora pode encomendar a camisa azul de jogo e a branca de treino com a mesma 10. As duas linhas têm identidades próprias e apontam para a mesma inscrição. A campanha decide se outra pessoa poderá usar a 10. Uma campanha de torcida pode aceitar números repetidos.

## Quem fica com a 10

O [domínio de numeração](../api/src/marketplace/modules/campaigns/domain/roster.py) aceita de um a três algarismos ASCII e um valor de 1 a 99. As entradas `010` e `10` representam a mesma escolha. Espaços, sinais, zero e valores acima de 99 são inválidos. As alternativas sugeridas usam os menores números livres no momento da leitura. A confirmação ainda depende da gravação.

A [migração de elenco](../api/migrations/versions/0025_roster.py) guarda a política da campanha em cada atribuição. Uma chave estrangeira composta confere a loja, a campanha e a política de exclusividade. Os dois índices únicos parciais têm funções diferentes.

| Índice | Limite na gravação |
| --- | --- |
| `roster_current_member` | Uma atribuição ativa por inscrição, inclusive na torcida |
| `roster_exclusive_number` | Uma inscrição ativa por número, loja e campanha quando o elenco é exclusivo |

A [persistência](../api/src/marketplace/modules/campaigns/infrastructure/roster.py) usa a conexão da operação que grava as escolhas. O banco valida a sessão e o vínculo. Só a pessoa inscrita, a capitã ou uma editora da loja podem consultar as atribuições. A leitura retorna identificadores de inscrição e números. A aplicação controla o que cada perfil pode ver na interface. O papel da API não recebe acesso direto à tabela.

Em uma disputa entre Ana e Bia, o índice decide quem pode concluir a gravação. A segunda transação aguarda a primeira. Se a primeira confirmar, o conflito de número vira `NumberTaken`. Se desistir, a segunda pode conseguir a 10, desde que o prazo continue aberto. O banco confere o relógio depois da espera.

```mermaid
sequenceDiagram
    participant A as Ana
    participant P as PostgreSQL
    participant B as Bia
    A->>P: Reservar 010 no elenco
    B->>P: Reservar 10 no mesmo elenco
    alt Ana confirma
        P-->>A: Número 10
        P-->>B: Conflito e nova consulta
    else Ana desfaz antes do prazo
        P-->>B: Número 10
    end
```

### Troca, cancelamento e expiração

- Repetir a escolha da 10 preserva a atribuição. A camisa reserva da mesma pessoa não ocupa outro número.
- A pessoa pode trocar ou liberar a própria escolha durante a fase aberta, antes do prazo e sem venda. Uma tentativa de troca recusada pelo índice preserva o número anterior.
- A troca bem-sucedida encerra a atribuição antiga e registra uma nova. Transferir um número para outra inscrição exige uma liberação e outra escolha válida.
- Ao expirar a cobrança principal ainda sem pagamento, a própria compradora libera o número na mesma transação. Uma mensagem incerta mantém a atribuição até a resolução.
- A editora pode liberar o número nas fases aberta, em conferência ou devolução, depois de resolver as pendências financeiras da inscrição e entregar ou cancelar a obrigação de fabricar. Cancelar só uma das duas camisas conserva a atribuição enquanto a outra estiver devida.
- A passagem do tempo impede novas escolhas. A expiração de uma atribuição sem venda é registrada explicitamente durante o encerramento. O histórico preserva a pessoa que liberou o número, a data e o motivo. O índice usa a data de liberação armazenada.

## Devolver R$ 100 e conferir o mínimo

Considere uma oferta conjunta de dez camisas por cor e arte. O lote tem quinze azuis e dez brancas. Uma compra inclui uma de cada cor, a R$ 100 cada. As três decisões abaixo reduzem o valor da compra em R$ 100.

| Decisão comercial | Azuis devidas | Brancas devidas | Mínimo atendido |
| --- | ---: | ---: | --- |
| Cancelar a azul | 14 | 10 | Sim |
| Cancelar a branca | 15 | 9 | Não |
| Conceder abatimento | 15 | 10 | Sim |

A [grade](../api/src/marketplace/modules/campaigns/domain/grid.py) recebe as linhas pagas elegíveis da mesma campanha. Para cada linha, considera a quantidade comprada menos o total já cancelado. A repetição do mesmo fato conta uma única vez. Dois estados divergentes da mesma linha invalidam a entrada. Nesse caso, a aplicação precisa ler o estado atual da compra antes de recalcular. Um aviso de estorno confirmado não retira outra unidade.

O mínimo mede quantidade por grupo contratado. Uma cor ausente conta como zero. Mesmo quando os mínimos passam, a conferência da grade, o aceite da arte, a conciliação financeira, o material e a capacidade de produção ainda condicionam a liberação.

## Dez kits com uma goleira

No perfil de kits, cada inscrição escolhe um conjunto completo. A goleira usa uma camisa verde e as demais atletas vestem azul. A grade permite P, M, G e GG por componente. Neste exemplo a goleira pediu três tamanhos diferentes.

| Peça | P | M | G | GG |
| --- | ---: | ---: | ---: | ---: |
| Camisa azul | 9 | 0 | 0 | 0 |
| Camisa verde | 0 | 1 | 0 | 0 |
| Calção | 0 | 0 | 9 | 1 |
| Meião | 1 | 9 | 0 | 0 |

O total é de dez kits, com trinta componentes a fabricar. Cancelar o kit da goleira retira uma camisa, um calção e um meião. Sobram nove kits e falta um para atingir o mínimo de dez.

## Como conferir

1. Na raiz do projeto, execute `./dev test api`. Os testes da [grade](../api/src/marketplace/modules/campaigns/tests/test_grid.py) e da [numeração](../api/src/marketplace/modules/campaigns/tests/test_roster.py) cobrem os três cenários de devolução, a segunda camisa, os kits e a normalização.
2. Execute `./dev integration`. O [ensaio de concorrência](../api/tests/test_roster_postgres.py) usa o PostgreSQL descartável da integração. A disputa precisa produzir um único vencedor quando o elenco é exclusivo. Repita com desistência da primeira transação e com números repetíveis.
3. Para revisar o isolamento e os pré-requisitos do Docker, consulte o [guia de desenvolvimento](desenvolvimento.md).
