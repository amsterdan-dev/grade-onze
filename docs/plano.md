# Execução do Grade Onze

Construir uma jornada por vez. Uma entrega começa quando suas dependências estão verificadas. Registrar a evidência no PR e manter os procedimentos que permitam reproduzi-la aqui.

| Entrega | Resultado que encerra o ciclo |
| --- | --- |
| 01 · Fundação | Vitrine e edição autenticada da loja, contrato gerado e entrega reproduzível |
| 02 · Duas lojas | Isolamento, papéis, catálogo e moderação |
| 03 · Venda direta | Carrinho, checkout, cobrança e conciliação por vendedor |
| 04 · Time | Campanha, escalação e regras por grupo |
| 05 · Fábrica | Aprovação, capacidade e ordem identificada por peça |
| 06 · Pós-venda | Expedição, correções e devoluções |
| 07 · Operação | Ensaios de atualização, perda, recuperação e suporte |
| 08 · Piloto e aceite | Evidências do piloto autorizado e limitações conhecidas |

## Fundação

- [x] 01.1 · [Vocabulário e responsabilidades](dominio.md), repositório público e proteção da base. A referência inicial é o commit vazio `60eb9d3`. A regra ativa está registrada em [ruleset-main.json](../.github/ruleset-main.json).
- [ ] 01.2 · PR em rascunho, Docker, scripts, dependências fixadas, fronteiras e estudos das três interfaces.
- [ ] 01.3 · Plataforma, TDD, isolamento, edição concorrente, OpenAPI e primeiro ensaio de restauração.
- [ ] 01.4 · Cliente Orval, vitrine SSR, edição e demonstração do contrato nos dois lados.
- [ ] 01.5 · CI obrigatória, squash e verificação do SHA integrado em ambiente isolado.
- [ ] 01.6 · Repetir o fluxo protegido em toda alteração posterior.

## Proteção da base

Modo individual com um mantenedor disponível, zero aprovações humanas exigidas e nenhuma exceção ao fluxo por PR. A primeira referência foi criada sem arquivos. Antes do primeiro squash, exigir os checks reais com a origem correta, a branch atualizada e as conversas resolvidas. Os resultados precisam ser conferidos no servidor.

Em equipe, exigir uma aprovação independente, descartar aprovações antigas e exigir a revisão especializada aplicável. O primeiro PR tem revisão manual porque o arquivo de responsáveis ainda não está na base. No próximo elegível, conferir solicitação e bloqueio até aprovação. Se houver um terceiro participante, testar que uma aprovação comum não substitui a especializada. As tentativas deliberadas de falha usam repositório descartável autorizado.
