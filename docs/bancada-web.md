# Da fila da confecção à peça física

No [ambiente de desenvolvimento](desenvolvimento.md), entre como editora em [Time da Aurora](http://aurora.localhost:5173/time) e abra uma campanha encerrada para adesões. **Bancada de produção** aparece durante a conferência e após a liberação. A capitã acompanha as [provas de arte](arte-web.md). Os comandos da bancada exigem a sessão da editora na loja da campanha.

## Liberar a ordem

1. Confira a loja, o time e a revisão da grade. Resolva as pendências indicadas, inclusive os aceites das provas que mudaram.
2. Abra **Materiais e agenda**. Conte cada peça do kit. Dez kits exigem trinta unidades de bancada, mesmo quando o [mínimo comercial](elenco.md) é dez.
3. Escolha uma hora cheia futura em São Paulo e uma duração de 1 a 72 horas. Para trinta unidades, reserve pelo menos três horas. Outras campanhas da mesma loja podem ocupar parte da [capacidade disponível](capacidade.md).
4. Use **Liberar ordem**, confira horário, duração e grade, e pressione **Confirmar liberação**. Em caso de conflito, consulte a fila e a agenda novamente. A liberação ainda exige uma confirmação individual antes de cada corte.

## Iniciar uma única peça

Use **Consultar fila** e compare a revisão da ordem com a cópia em mãos. Em **Pendentes**, localize a camisa pela cor, tamanho, estampa e número. Abra **Rastrear peça** e confira a linha de venda, o identificador da peça, a prova e a revisão de origem. Duas camisas iguais podem pertencer a linhas diferentes.

Selecione **Iniciar corte** e confira novamente os dados no diálogo. **Confirmar início** envia a identificação original, mesmo que a posição na fila tenha mudado. Aguarde **Início confirmado** e compare o identificador exibido antes do corte. Em **Em corte**, use **Concluir peça** só depois de conferir o resultado físico.

| Situação | Conduta na bancada |
| --- | --- |
| Outra estação iniciou a mesma peça | Pare. Confira o histórico e a peça física. O foco na próxima linha serve para navegação. |
| A conexão caiu antes do envio | Restabeleça a conexão e use **Consultar fila**. |
| O servidor registrou o início e a resposta se perdeu | Não corte. Se a mesma peça aparecer iniciada na mesma revisão, use **Recuperar registro de início**. A recuperação reutiliza a chave anterior e jamais autoriza outro corte. |
| A peça sumiu, a revisão mudou ou falta confirmação | Interrompa a preparação e avise a pessoa responsável. Preserve a cópia e confira a situação física. |

A [integração da bancada](../web/src/features/factory/ui/use-bench.ts) conserva as chaves de operações incertas na memória da visita. Fechar, recarregar ou trocar de campanha encerra essa memória. O histórico da ordem continua sendo a fonte para conferência. Só a confirmação inédita de início, seguida de uma leitura compatível da peça, ordem e revisão, permite prosseguir.

## Suspender e conferir

Use **Suspender ordem**, informe o motivo e confirme. Comunique a suspensão à equipe e recolha as cópias em uso. Confira cada peça em **Em conferência**. O registro digital de início, por si só, não demonstra que a equipe cortou o material.

| O que a equipe constatou | Decisão |
| --- | --- |
| Início registrado e material ainda íntegro | Use **Registrar sem corte**, explique a conferência e confirme. |
| Peça cortada que atende à necessidade atual | Use **Reaproveitar peça** e registre o motivo e o custo. |
| Peça cortada que precisa de reposição | Use **Refazer peça** e registre o motivo e o custo. A reposição recebe identidade própria e conserva o vínculo de origem. |
| Peça cortada cuja linha foi cancelada | Use **Registrar perda de material** e informe o custo. A peça sai de uso sem reposição. O material consumido permanece no histórico. |
| Faltam informações | Mantenha a peça retida e a ordem suspensa. |

Informe custos em reais, com vírgula para os centavos. Quando a decisão não produzir custo, registre zero. Abra **Histórico de bancada** para ver quanto os custos adicionais reduziram a margem da ordem. Uma perda de R$ 18,75 e um reaproveitamento de R$ 1,25 reduzem a margem em R$ 20,00. A soma considera o custo registrado em cada decisão de perda, refação ou reaproveitamento. O cálculo da margem total ainda depende da receita, da comissão e dos demais custos. O histórico registra responsável, instante, revisão e peças afetadas. A linha cancelada não admite reaproveitamento. Se ainda houver dúvida sobre o corte, mantenha a peça em conferência.

A troca de patrocinador em uma ordem liberada exige suspender a ordem. Mesmo depois do novo aceite da capitã, as pendências continuam sem autorização de corte. Para **Retomar ordem**, resolva as pendências e confirme a retirada das cópias anteriores. Verifique a nova revisão da mesma ordem e substitua as cópias. Havendo mudança de grade, confira novamente os aceites exigidos.

Se o mínimo não puder ser alcançado e o acordo exigir cancelamento conjunto, **Cancelar conjunto** exige que a equipe tenha recolhido as cópias e confirmado a ausência de corte e de início em disputa. Acompanhe os saldos de cada compra até a conciliação.

## Cópia em preto e branco e evidência física

**Imprimir ordem** inclui as peças de todos os filtros e os respectivos estados em texto. Confira se a cópia identifica a loja, a ordem, a revisão, a peça e sua origem. Mantenha a identificação junto ao material. Registre na ficha quem iniciou, o horário de São Paulo, o resultado físico e o responsável pela conferência. Anote quem comunicou uma suspensão e quem recolheu a cópia. Mantenha as fichas acessíveis apenas à equipe autorizada, separadas do banco que poderá precisar de restauração.

Uma cópia impressa não autoriza o corte. Após uma restauração, retenha qualquer peça duvidosa até comparar a fila recuperada, as fichas de bancada e as peças físicas. A identificação desta entrega prepara a reconciliação D8. O ensaio completo também depende dos registros de expedição e de recuperação da instalação.

## Como conferir

- `./dev test web` exercita as [regras da fila](../web/tests/factory.test.ts), inclusive a recuperação de uma resposta perdida e a escolha do foco após a retirada de uma linha.
- `./dev ui-check` inclui as [jornadas no navegador](../web/e2e/factory.spec.ts). Elas usam o simulador local, duas estações, resposta perdida, suspensão e retomada, movimento completo e reduzido. A emulação de impressão confere a presença dos identificadores e a ausência do painel financeiro.
- No ensaio manual de F5, use um leitor de tela e percorra a fila com Tab e Enter. Confirme a penúltima peça e ouça um único resultado. O foco deve chegar à última ação disponível. Confirme a última. O foco deve chegar ao título **Fila de corte**, com **Pendentes** ainda ativo. Repita com movimento reduzido.
- No ensaio manual de B7, imprima a revisão 2 em preto e branco, suspenda-a e entregue a cópia antiga a outra estação de teste. Verifique que a equipe interrompe o preparo, identifica a revisão suspensa e registra a retirada. Repita após um início. Confira a legibilidade e os campos com a equipe da confecção antes de usar o procedimento em uma bancada real.
