# Escolher o uniforme do time

No [ambiente local](desenvolvimento.md), abra a [Aurora](http://aurora.localhost:5173/time) ou a [Maré](http://mare.localhost:5173/time). Use apenas contas fictícias. Confira a loja e o time antes de salvar. Campanhas de nomes parecidos podem ter propostas, preços e prazos diferentes.

## Da proposta à camisa

1. Na Aurora, a editora abre **Nova proposta**. Informa o time, a conta da capitã, o modelo, o prazo e o mínimo por grupo. O campo de data usa o horário local do dispositivo. A página da campanha apresenta o prazo no horário de Brasília.
2. Para camisas avulsas, a editora estabelece preço e arte da azul e da branca. Para kits, estabelece preço e arte do conjunto. **Revisar proposta** mostra as condições antes de **Criar proposta**. Se a resposta se perder, **Recuperar proposta** consulta o resultado por meio do mesmo envio protegido contra duplicação.
3. Antes do aceite, a editora pode abrir **Revisar proposta**. A tela recupera modelo, artes, preços e demais condições. Digite novamente o e-mail da mesma capitã, selecione **Conferir alterações** e confirme em **Salvar revisão**.
4. Depois de aceitar a proposta ou o convite, a atleta encontra o time em **Filtrar campanhas**. O filtro restringe os botões de navegação. Só a escolha explícita de outro time troca o formulário.
5. No celular, use **Ir para seu uniforme** para passar direto da meta ao formulário. A atleta digita o nome da estampa e escolhe função e número de 1 a 99. A numeração exclusiva vale para a inscrição. Quem pede a azul M e a branca P leva o mesmo número nas duas. Para encomendar apenas a azul, mantenha **Não incluir** no tamanho da branca.
6. No kit, a camisa de linha é azul e a de goleira é verde. Informe também o tamanho do calção e do meião. Os dois perfis contam para o mesmo mínimo de kits. O [cálculo da grade](elenco.md) mantém a contagem de cada peça.
7. Confira **Valor da seleção** e use **Salvar uniforme**. A inscrição pode ser editada enquanto a campanha está aberta, dentro do prazo e antes do pedido. A [compra do time](vendas-de-time.md) tem confirmação própria.

A escalação oferece **Grade** e **Lista**. As colegas aparecem por número e função. A sua camisa tem o marcador **Você**. O mínimo da campanha usa as peças pagas e ainda devidas. Uma camisa reservada na escalação pode continuar pendente na meta. Para capitã e editora, **Conferir grade** abre as quantidades por tamanho e a revisão correspondente, sem identificar as colegas.

## Duas pessoas querem a 10

Quando outra atleta confirma a 10 primeiro, a página consulta de novo a disponibilidade e devolve o foco ao campo de número. O nome, a função e os tamanhos continuam no formulário. Escolha uma sugestão ou digite outro número e salve de novo. As sugestões podem mudar até o instante da confirmação.

| Situação | Resultado esperado |
| --- | --- |
| A resposta da campanha A atrasa e a atleta digita na B | A é consultada de novo. O texto, o foco e as mensagens de B continuam intactos. |
| A atleta volta a A e confirma a 11 antes de receber a recusa da 10 | A 11 permanece confirmada. O conflito antigo não volta a ser anunciado. |
| Uma consulta do elenco começa antes da confirmação da 11 | A operação cancela a consulta anterior e exige uma nova leitura. A resposta antiga não substitui a 11. |
| A atleta volta a A sem mudar o rascunho | A recusa da 10 ainda é pertinente. As alternativas atuais aparecem junto ao campo. |
| A conexão cai após o envio | **Atualizar elenco** recupera a inscrição. Confira o que foi salvo antes de tomar outra decisão. |

Os rascunhos ficam na memória da página. A troca entre os times conserva cada escolha. Ao recarregar, a tela recupera apenas os dados confirmados na loja.

## Verificar o comportamento

O [estado do formulário](../web/src/features/campaigns/model/draft.ts) distingue loja, visita autenticada, campanha e inscrição. Uma alteração avança a versão do rascunho, mesmo que a pessoa desfaça a mudança. Cada envio também recebe uma sequência. A [integração com o elenco](../web/src/features/campaigns/ui/use-roster.ts) usa esses dados para separar a atualização da consulta de origem dos efeitos visíveis na tela.

Execute `./dev test web` para os [testes de estado e da proposta](../web/tests/roster.test.ts). Em `./dev ui-check`, os [testes de navegador](../web/e2e/roster.spec.ts) fazem Bia reservar a 10 depois que Ana abre a página. O navegador retém a resposta de conflito real até o momento indicado em cada cenário. O [convite para o time](../web/e2e/team-access-campaign.spec.ts) exige acesso em duas contas independentes e verifica a escolha da goleira em tela estreita. A [revisão visual](../web/e2e/roster-view.mjs) usa dados fixos para comparar o resultado em telas de 320 e 1440 pixels.
