# Conferir as artes do time

A editora e a capitã encontram **Provas de arte** no [time da Aurora](http://aurora.localhost:5173/time) depois do encerramento das adesões. No [ambiente local](desenvolvimento.md), use contas fictícias. As imagens representam o modelo, as cores e o patrocinador. O nome e o número das costas são amostras. A produção usa a [inscrição de cada atleta](elenco-web.md).

## Quem aprova o quê

Na proposta, **Aprovação das artes** oferece duas opções. A editora pode mudar essa condição até a capitã aceitar a proposta. A entrega continua conjunta nos dois casos.

| Escolha | Exemplo com 15 azuis e 10 brancas na revisão 3 |
| --- | --- |
| Todas juntas, opção inicial | A capitã confere cada prova e usa **Aprovar conjunto**. A confirmação exige os dois grupos. |
| Uma por grupo | **Aprovar camisa azul** cobre as 15 azuis. As 10 brancas continuam aguardando aceite. |

O kit tem uma prova. Na grade, some as camisas azuis de linha e as verdes de goleira. Essa soma deve corresponder ao número de kits, de calções e de meiões. A distribuição entre P, M, G e GG pode variar por peça.

## Quando a capitã criou a arte

A capitã pode acumular a função de editora. Se ela criou a revisão atual de uma peça, verá **Você criou esta arte** e o grupo marcado com **Revisão da capitã**. O aceite dessa peça fica bloqueado. Em uma proposta com aceite conjunto, uma única prova de autoria da capitã bloqueia o conjunto inteiro.

1. A capitã pede a outra pessoa da criação que revise as peças indicadas. Para o ensaio local da Aurora, abra uma sessão separada com a conta fictícia de Vera, `vera@example.test`.
2. Em **Meu time**, Vera encontra a **Fila de criação**. Confira o time, o modelo, o identificador da campanha, a revisão da grade e o tipo de aceite. Essa lista permite trabalhar com as provas sem abrir as inscrições, os pagamentos ou a bancada de produção.
3. Selecione **Abrir estúdio** com Enter. O foco vai para **Provas de arte**. Shift+Tab volta ao botão **Fechar estúdio** desse trabalho. Confira frente, costas, grade e patrocinador de cada grupo indicado. Também é possível conferir a descrição.
4. Em **Publicar arte da camisa azul**, por exemplo, Vera pode manter o patrocinador preenchido quando a revisão é da capitã. Cada publicação atualiza uma única prova e devolve o foco ao título do estúdio. Confira o novo número da arte. Repita o procedimento nas demais cores indicadas e use **Fechar estúdio** para voltar à lista.
5. Na sessão da capitã, use **Atualizar artes** e confira a nova revisão. Com aceite por grupo, já é possível aprovar a azul enquanto a branca aguarda revisão. Nesse caso, Vera também deve usar **Atualizar artes** antes de publicar a branca, pois o aceite da azul atualizou o quadro. No aceite conjunto, confira todas as peças depois que a última pendência de autoria for resolvida.

Se a capitã voltar a publicar uma arte, a nova revisão também exigirá a participação de outra pessoa da criação.

## Conferência pelo teclado

1. Confira a loja, o time e o modelo. Use Tab para percorrer os controles da prova. **Atualizar artes** recarrega as provas e a grade. As conferências locais precisam ser refeitas.
2. Confira a frente e as costas depois que as duas imagens abrirem. Se preferir a leitura em texto, use Enter em **Ver descrição**. Confira o patrocinador, o identificador da prova, as revisões da arte e da grade e as quantidades por tamanho.
3. Pressione Espaço em **Conferi a camisa azul**. A troca de apresentação desfaz essa marca. Se as imagens falharem e a descrição pertencer a uma versão antiga, solicite a revisão correta antes de prosseguir.
4. Leia a relação de provas ao lado do botão de aprovação. Em um aceite conjunto, repita a conferência com os demais grupos. Pressione Enter no botão de aprovação.
5. Confira a situação em cada prova depois da nova consulta. A liberação da ordem exige uma operação separada. Depois da liberação, qualquer nova publicação suspende a ordem.

## Mudanças e respostas perdidas

A editora altera o patrocinador no grupo correspondente. Use um nome novo de 2 a 36 caracteres e confirme em **Publicar arte**. A mudança exige novo aceite desse grupo ou de todo o conjunto, conforme a proposta.

Se a ordem já foi liberada, interrompa o corte e recolha as cópias. A editora precisa marcar a confirmação de suspensão para o grupo que receberá a mudança. Alterar o nome do patrocinador desfaz a marca. Depois do novo aceite, confira as peças físicas e a fila antes de **Retomar ordem**. Enquanto a ordem estiver suspensa, o início do corte continua bloqueado.

A etiqueta de revisão da prova também identifica a liberação e a revisão da ordem. Se outra pessoa publicar a arte ou liberar a ordem antes, a edição recebe `412`. A tela recarrega as provas e mantém o nome digitado. Compare o rascunho com o novo patrocinador antes de publicar. O rascunho fica na memória da página enquanto a campanha estiver aberta nessa visita. Mudar de campanha ou recarregar a página encerra essa edição local.

Se a resposta se perder, confira a operação exibida antes de selecionar **Repetir a mesma operação**. A repetição pode concluir o envio original. A página conserva a chave, o conteúdo e a revisão originais enquanto esse painel permanecer aberto. Se o envio já tinha sido aceito, o servidor recupera o comprovante. Um comprovante da arte 2 continua pertencendo à arte 2 mesmo que a loja já tenha publicado a 3. A situação vigente vem da leitura seguinte.

## Acompanhamento da revisão

```mermaid
sequenceDiagram
    participant C as Capitã
    participant A as API
    participant E as Editora
    C->>A: Consultar provas
    A-->>C: Arte 2, grade 5 e etiqueta forte
    C->>A: Aprovar com chave K e etiqueta da arte 2
    Note over C,A: O aceite é gravado, mas a resposta se perde
    E->>A: Publicar o novo patrocinador
    A-->>E: Arte 3
    C->>A: Repetir K com os mesmos dados e etiqueta
    A-->>C: Comprovante do aceite da arte 2
    C->>A: Consultar provas atuais
    A-->>C: Arte 3 aguardando conferência
```

## Como verificar

- `./dev test web` exercita a [conferência](../web/tests/artwork.test.ts) com duas revisões de mesmo número, mudança de leitura, imagens incompletas, descrição divergente, distribuição de kits e autoria própria ou ausente.
- As [jornadas de revisão independente](../web/e2e/art-authors.spec.ts) cobrem a fila de Vera, o foco ao abrir, publicar e fechar o estúdio e o aceite da capitã por grupo e em conjunto. O patrocinador permanece igual nas duas publicações.
- `./dev ui-check` inclui as [jornadas de arte](../web/e2e/artwork.spec.ts). O navegador usa campanhas pagas no simulador local. Para provocar falhas de imagem, o teste troca as URLs das costas na resposta de uma leitura real. Outra jornada cancela uma das camisas com a conferência aberta e verifica se a nova grade invalida as marcações anteriores. O envio continua usando o [cliente gerado](../web/src/features/artwork/api/studio.ts).
- O teste do contrato verifica a falta de `If-Match` (428), curinga e lista (400), etiqueta fraca ou antiga (412) e uma única etiqueta forte atual. Repetir a chave com outra revisão gera conflito (409). Uma editora que tente recuperar o aceite da capitã com essa mesma chave recebe acesso negado (403).
- A inspeção manual deve incluir leitura em voz alta do escopo e dos avisos, foco após a confirmação, ampliação e movimento reduzido. As verificações automáticas de contraste e estrutura cobrem apenas parte dessa experiência.

A [referência de computador](../web/e2e/visual.spec.ts-snapshots/atelie-1440-linux.png) e a [referência móvel](../web/e2e/visual.spec.ts-snapshots/atelie-320-linux.png) mostram a frente e as costas da azul e a descrição da branca. As 15 azuis já foram conferidas. O botão de aprovação continua bloqueado até a conferência das dez brancas. As [imagens de teste](../web/e2e/atelier-panels.json) usam o [desenho do servidor](../api/src/marketplace/modules/artwork/domain/render.py).
