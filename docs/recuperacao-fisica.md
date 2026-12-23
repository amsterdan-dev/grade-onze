# D8 · Conferência física antes da retomada

Às 10h00, uma camisa aguarda corte e outra já está embalada. Às 10h08, a primeira é cortada e a transportadora recebe a segunda. Às 10h12, uma falha obriga a loja a voltar ao ponto das 10h00. A fila restaurada oferece duas ações que a equipe já executou. Fazer outra baixa de tecido ou despachar outro pacote criaria uma segunda despesa.

## Como conduzir a conferência

1. A coordenação do incidente isola a instalação anterior, mantém fechados os canais de escrita e interrompe fila, impressões de trabalho e envios. Registra o ponto recuperado, a janela perdida, as lojas e bancadas envolvidas, quem responde por elas e quais jornadas são essenciais. Revalida os acessos e identifica quem pode autorizar a retomada.
2. A confecção recolhe as ordens em uso, localiza cada peça e compara a identificação física com a [bancada](bancada-web.md). Confere a loja, a campanha, a compra, a linha, a ordem, a revisão da grade, a revisão da ordem, a peça, a origem, o componente, a medida e a prova de arte. Duas camisas de mesmo tamanho não se distinguem pelo tamanho.
3. A expedição compara o [comprovante externo](expedicao.md) e a via de conferência com a remessa e as peças efetivamente entregues à transportadora. Confirma a referência com a transportadora por canal independente, inclusive no caso de resposta perdida. Se faltar uma prova, registra a lacuna e mantém a peça ou o lote correspondente retido.
4. A operadora registra cada divergência com responsável, motivo, evidência, horário do fato e horário da decisão. A pessoa autorizada pela loja confirma a ação permitida. Durante a conferência, uma impressão antiga não habilita um novo corte. A conciliação financeira continua separada da conferência física.
5. O operador testa uma estação com a fila antiga e verifica a recusa de repetir o movimento. Confere a identidade de cada remessa, o material reservado, o histórico da compra e a operação independente escolhida. Só então registra a autorização de retomada parcial, as pendências e a decisão de normalização.

| Evidência | Decisão | Prova de segurança |
| --- | --- | --- |
| Tecido cortado, etiqueta e ordem coincidem | Registrar o início já ocorrido. Liberar o acabamento | A segunda tentativa de iniciar a mesma peça falha. A reserva de material original permanece |
| Despacho duvidoso | Reter a peça com a equipe de expedição | Mesmo outra chave de comando e outro protocolo não liberam envio. O acabamento da peça independente pode avançar |
| Transportadora confirma a remessa original | Registrar a saída e acompanhar a remessa existente | O recibo identifica as mesmas peças. Repetir a conferência mantém a fila e os saldos |
| Etiqueta de outra revisão, autorização revogada ou resposta inconclusiva | Interromper a liberação afetada e solicitar decisão da responsável | Não inferir uma entrega ou perda pela ausência do registro restaurado |

Uma refação requer decisão explícita com motivo, custo e vínculo à peça original na [ordem de produção](fabrica.md). Se a peça deixou a confecção, a loja precisa tratar a situação também na expedição. A conferência de recuperação não emite uma autorização de refação.

## Reproduzir no laboratório

Com Docker e o histórico Git exigido pelo ensaio de migração, rode `./dev restore-test` na raiz. A [prova de integração](../api/tests/test_physical_recovery_postgres.py) cria na Aurora uma compra de time paga, a arte aprovada, uma única reserva de dois componentes e uma ordem com duas peças. A API conclui e confere uma delas. O cenário usa o horário de bancada de 26 de junho de 2090, às 8h de São Paulo, reservado para o ensaio. Os horários da falha são simulados.

Antes da cópia, a [sonda da bancada](../scripts/recovery/physical.py) lê a ordem com a sessão de uma editora de teste. A partir do corte previsto, executa a transição de acabamento com `Factory.change` e valida o comando e o recibo pelos modelos da API. Guarda em arquivo privado a ordem esperada antes e depois do acabamento, a operação e o recibo. A ordem original permanece intacta. O PostgreSQL auxiliar aceita apenas conexões locais. A separação permite validar o domínio no contêiner de integração e a escrita no banco recuperado, sem expor o auxiliar à rede.

O [roteiro de restauração](../scripts/restore.sh) carrega [physical.sh](../scripts/recovery/physical.sh) no PostgreSQL descartável. As três funções dependem desse ambiente isolado.

- `physical_before` identifica as duas peças antes de marcar o ponto recuperável no WAL. O esquema privado `d8` guarda as etiquetas de referência. Uma fila diferente da esperada impede o ensaio.
- `physical_loss` registra o corte e a expedição nas tabelas da origem depois do ponto recuperável. Grava a observação da bancada e o recibo da transportadora fora do diretório de dados e da cópia-base. Separa o recibo para ensaiar a ausência da prova.
- `physical_recover` confirma que a fila voltou ao estado anterior à perda. Registra as retenções em `d8.decisions`, exige prova da revisão correta e testa a recusa de novos movimentos nos diários da fábrica e da expedição. A conferência do corte libera apenas o acabamento da peça identificada.

No auxiliar, a rotina cria uma sessão nova de teste e assume o papel `grade_app`. Exige que a ordem inteira coincida com a previsão da sonda e que a única mudança seja a passagem da peça de `started` para `finished`. Grava o acabamento por `campaign_record` e `factory_record`, confere o recibo e remove a sessão na mesma transação. Em nova conexão, verifica a ordem gravada, a operação, a editora e o recibo. Nesse momento a outra peça ainda está retida e a estação antiga continua impedida de repetir o despacho.

O acompanhamento do pacote só é liberado após a conferência do comprovante separado. Se a prova faltar ou divergir, a retomada para. A conciliação roda de novo em outra transação. A comparação com a origem inclui o histórico da reserva e os movimentos recuperados. O novo acabamento é conferido separadamente, pois ocorreu depois da recuperação.

O registro `D8` indica o tempo para confirmar o acabamento e o tempo até concluir a conferência automatizada. Esses intervalos começam na inspeção física. O tempo total de recuperação começa com a indisponibilidade e inclui a espera pelas pessoas, o isolamento, a conciliação, a verificação de acessos e as jornadas essenciais. Registre a primeira abertura parcial, o cumprimento dessas jornadas e a normalização das pendências em separado.

### O que ainda precisa de comprovação operacional

As observações externas, a decisão da responsável e a confirmação da transportadora são simuladas. Os arquivos e seus resumos ficam em uma área temporária da mesma instalação de teste. A comparação detecta divergência entre as cópias. A origem desses documentos precisa de validação independente em operação real. Guarde as vias, as autorizações e a auditoria fora da instalação protegida, com acesso restrito e retenção definida. Não copie o SQL do laboratório para uma loja ativa. Uma recuperação real requer um plano de correção revisado para o incidente, nova conferência da equipe e aprovação da responsável antes de reabrir.
