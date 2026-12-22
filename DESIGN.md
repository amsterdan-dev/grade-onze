# Desenhar da arquibancada à bancada

O mesmo número de camisa tem três leituras. Ele identifica uma atleta, orienta uma conferência e aparece no histórico de uma ocorrência. O desenho acompanha o trabalho de quem usa o sistema.

## Matéria, letra e cor

- A marca desenha o 11 inclinado com duas formas paralelas. A costura coral tem uso pontual nas divisórias de seção.
- Barlow Condensed 800 leva a numeração das camisas para títulos e placares. DM Sans Variable mantém os textos e dados legíveis. Servir ambas localmente. Alinhar valores com algarismos tabulares.
- [Variáveis visuais](web/src/shared/design/tokens.css) definem papel frio, tinta azul-marinho e azul de jogo. Coral sinaliza o progresso ao lado de texto legível. Ele nunca determina sozinho uma situação. Conferir contraste a cada personalização de loja.
- Mostrar o nome e o identificador da empresa nas decisões de risco. Em tela estreita, empilhar o detalhe após a fila e manter os identificadores próximos dos nomes.
- Usar as primitivas shadcn/ui em `shared/ui`. Manter estado, decisões e conteúdo de uma tarefa dentro da funcionalidade. Cada tela precisa de ordem de leitura, foco visível, estado vazio e recuperação de falha.

## Movimento

Usar [tempos comuns](web/src/shared/design/motion.ts). Uma resposta ao toque leva até 140 ms. Um painel abre em até 220 ms. O resultado já deve existir no DOM e continuar utilizável ao interromper a transição. Com Motion, combinar `MotionConfig reducedMotion="user"` e `useReducedMotion`. Desligar também opacidade decorativa e animações CSS quando houver preferência por movimento reduzido.

Na vitrine, reservar espaço para a imagem antes da hidratação. Na fábrica, conservar o filtro e levar o foco para a próxima peça. Na plataforma, abrir o detalhe mantendo a posição na fila. Um efeito de sucesso só aparece após confirmação.

## Referências de direção

Do CSS Design Awards, [No Football Colors](https://www.cssdesignawards.com/sites/no-football-colors/49377/) inspira a apresentação da coleção, [MLB Live Scorebug](https://cssdesignawards.com/sites/mlb-live-scorebug/48948/) a relação entre placar e peças e [Grassfeld](https://www.cssdesignawards.com/sites/grassfeld-financial-management/49852/) a leitura de detalhes junto de uma lista. As composições, a marca, o uniforme e os textos do Grade Onze são próprios.

[Estudos e revisão das três áreas](docs/interface.md)
