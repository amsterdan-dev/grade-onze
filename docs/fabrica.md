# Da aprovação ao corte

Uma confecção recebeu 15 camisas azuis e 10 brancas. O mínimo é dez por cor. A capitã acaba de aprovar as artes e a loja tem três horas livres. O que acontece se uma atleta cancelar uma peça ou se o patrocinador mudar?

## Experimente localmente

1. Use `./dev up` e as contas fictícias do [roteiro de campanha](campanhas.md). Para um ensaio curto na [Aurora](http://aurora.localhost:5173/time), escolha duas camisas, mínimo de uma por cor, e registre uma compra da capitã com as duas camisas na mesma inscrição. Confirme o recebimento no simulador e encerre as adesões como editora.
2. Confira [as provas e a grade](arte-web.md) em outra sessão, como capitã. Escolha a frente e as costas ou a alternativa textual. Confirme o patrocinador, a quantidade e as revisões de cada grupo.
3. Entre como editora. Escolha uma hora inteira futura em São Paulo. Para o exemplo das 25 peças use três horas. A [agenda](capacidade.md) distribui nove unidades por hora. Confira a reserva na [bancada](bancada-web.md).
4. Imprima a ordem em preto e branco. Compare os identificadores da cópia e da fila, confirme o início de uma peça no navegador e simule o registro do resultado. Troque o patrocinador. Guarde a primeira cópia para o exercício de retirada e marque-a como suspensa.
5. A capitã confere a nova prova. A editora verifica a situação da bancada, informa o motivo e o custo de uma refação e confirma a retirada da cópia anterior. Ao retomar, confira que a ordem é a mesma e a peça de reposição aponta para sua origem.

```mermaid
stateDiagram-v2
    state "Conferência" as review
    state "Autorizada" as authorized
    state "Suspensa" as held
    state "Devoluções" as refunding
    state "Cancelada" as cancelled
    [*] --> review
    review --> authorized: grade aprovada e recursos reservados
    authorized --> held: ajuste, disputa ou arte nova
    held --> authorized: peças conferidas e revisão aprovada
    held --> refunding: mínimo inviável e nenhuma peça cortada
    refunding --> cancelled: todos os saldos resolvidos
```

## A campanha e a bancada

O campo `phase` do contrato de campanha mantém as cinco opções comerciais da versão anterior. A emissão acrescenta `in_production=true` durante a conferência comercial. O domínio guarda essa transição como `released`. O cliente pode distinguir a ordem emitida sem perder compatibilidade com `phase=review`.

O mínimo pertence à campanha. A autorização de corte pertence à ordem. A indicação **Ordem emitida** permanece durante uma suspensão. Compare a peça física com o identificador da ordem, a revisão, a inscrição, a cor, o tamanho e o identificador da peça. Conserve essa referência fora da aplicação, na cópia controlada e na etiqueta do trabalho. Uma cópia antiga ou a ausência de comunicação com o servidor obriga a parar. A responsável comunica a suspensão, recolhe as cópias antigas e confirma a retirada ao autorizar a retomada. O histórico registra a conta que tomou cada decisão. Uma suspensão automática causada pelo lançamento financeiro aparece como **Sistema**.

| Ocorrência depois da emissão | O que conferir |
| --- | --- |
| Uma azul cancelada antes do corte | 14 e 10 preservam o mínimo. Resolva o pagamento, confira de novo a grade e reautorize a mesma ordem. A reserva devolve uma unidade. |
| Uma branca cancelada antes do corte | 15 e 9 impedem retomar. Confirme que a bancada parou sem corte. A compensação devolve os recursos disponíveis e cria os compromissos financeiros restantes. Só a conciliação encerra a campanha. |
| Troca do patrocinador depois do início | Verifique a situação física. Uma camisa já pronta mantém sua revisão e consome material. Registre a decisão e o custo. A conferência de uma nova alteração volta a alcançar peças reaproveitadas. |
| Linha cancelada depois do corte | Registre a perda e seu custo. Uma peça sem obrigação vigente não será reaproveitada para aquela linha. Se o mínimo ficar inviável com consumo físico, mantenha a ordem retida para decisão comercial. O simulador não libera esse saldo automaticamente. |

## Como verificar

- `./dev test api` e `./dev mutation` cobrem as condições de aprovação, a capacidade e a indivisibilidade de um início em lote. Veja as [decisões 040 e 041](decisoes.md#adr-040--o-aceite-pertence-à-prova-e-à-grade).
- `./dev integration` executa [arte e ordens](../api/tests/test_factory_postgres.py), [compensação e início concorrente](../api/tests/test_factory_compensation_postgres.py) e [bancadas compartilhadas](../api/tests/test_capacity_postgres.py).
- `./dev ui-check` inclui a [capitã](../web/e2e/artwork.spec.ts), a [fila pelo teclado](../web/e2e/factory.spec.ts) e as referências visuais. `./dev restore-test` compara aprovações, ordens, decisões físicas e reservas com a origem.

## Retorno da etapa 05

Aplique [0027](../api/migrations/versions/0027_capacity.py), [0028](../api/migrations/versions/0028_artwork.py), [0029](../api/migrations/versions/0029_factory.py) e [0030](../api/migrations/versions/0030_after_release.py) como um conjunto. O contrato é `0.17.0`. O ensaio usa PostgreSQL descartável e movimentos fictícios.

Para recuar, paralise a fila, recolha impressos, suspenda acessos a campanhas e pause consumidores financeiros. Preserve volumes e registros. A API `0.16.0` desconhece a fase de ordem emitida. Mantenha as rotas do time fechadas nessa versão. Confira a disponibilidade e os preços da vitrine. Reponha os serviços compatíveis juntos. Antes de reabrir campanhas, compare reservas, aceites, movimentos e o último evento de cada peça com o trabalho físico registrado fora da aplicação. Retenha qualquer divergência. Use migração corretiva em vez de excluir o histórico.

As telas e os eventos permitem ensaiar a operação em ambiente local. A validação com uma confecção, uma impressora e um leitor de tela reais continua pendente. A etapa de operação verificará a perda de apontamentos depois do último ponto recuperável.
