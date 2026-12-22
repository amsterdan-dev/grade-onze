# Grade Onze

Marketplace de uniformes de futebol para confecções independentes. Uma loja vende peças avulsas e organiza campanhas privadas para equipes. A capitã confere a grade de tamanhos e a arte. A confecção decide quando pode cortar o tecido.

**Em construção.** A [primeira entrega](docs/plano.md) começa pela vitrine e pela edição do nome da loja. O produto ainda não recebe compras reais.

## Por que uma grade importa

Um time encomendou 15 camisas azuis e 9 brancas. A oferta exige 10 por cor e arte e a entrega é conjunta. Há 24 camisas pagas e o grupo branco ainda impede o corte. A chegada de mais uma branca exige conferir a grade, a arte, o material e a agenda novamente.

O [glossário](docs/dominio.md) mostra como cada decisão é tomada.

## Engenharia

Monólito modular com Python, FastAPI e PostgreSQL. Cada contexto mantém suas camadas de domínio, aplicação e adaptadores próximas. O frontend organiza ações por funcionalidade com TypeScript, TanStack Start, React, Router e Query. A FastAPI publica o contrato OpenAPI que alimenta o cliente gerado pelo Orval.

O ambiente de trabalho usa Git e Docker com Compose. O código entra na `main` por pull request.
