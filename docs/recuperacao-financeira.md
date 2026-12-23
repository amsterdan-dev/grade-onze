# Conferir uma devolução depois da perda da instalação

A Maré recebeu R$ 100,00. A loja solicitou um abatimento de R$ 30,00, mas perdeu a resposta. Às 10h00, o pedido contém o ajuste e sua tentativa, com estado `uncertain`. O provedor confirma a devolução às 10h08. A máquina falha às 10h12 e a equipe recupera o ponto das 10h00. Abrir outra tentativa colocaria em risco os R$ 30,00 que a cliente já recebeu.

**Mantenha a emissão de cobranças, estornos e repasses interrompida enquanto houver dúvida sobre o movimento.** A falta de um lançamento na cópia não prova que o provedor deixou de executar a operação.

## Conferência do operador financeiro

1. Confirme o [isolamento da máquina antiga](isolamento.md) e identifique o intervalo perdido. Trabalhe no auxiliar, sem reativar o processamento da fila.
2. Obtenha o extrato atual do provedor por um canal confiável e independente da instalação perdida. Confira ambiente, provedor, conta, loja, pedido, ajuste, tentativa, movimento, moeda e centavos. A referência do aviso identifica a entrega da mensagem. A do movimento identifica o efeito financeiro.
3. Se faltar recibo, houver diferença de valor ou o mesmo identificador de aviso aparecer com conteúdo incompatível, mantenha a tentativa pendente. Atribua a divergência ao financeiro. Peça confirmação ao provedor pelo protocolo original. O aviso local de perda da resposta serve para localizar o protocolo e, sozinho, não comprova a devolução.
4. Com a confirmação válida, registre o aviso na tentativa original. Confira que a fila dessa tentativa ficou encerrada e que existe uma única baixa para o movimento. Confronte o livro com o extrato por referência e valor antes de somar. No [fechamento em UTC](financeiro.md#fechamento-do-dia), confira também o saldo de abertura se a recuperação atravessou a meia-noite.
5. Registre a decisão, o horário e as restrições que continuam vigentes. A retomada das demais jornadas depende também da [revalidação dos acessos](recuperacao-acessos.md) e da [conferência física](recuperacao-fisica.md). A espera pela conciliação entra no tempo de recuperação.

No exemplo, o principal líquido é R$ 70,00. A comissão simulada de 5% corresponde a R$ 3,50. A parcela da loja é R$ 66,50. O financeiro ainda precisa conferir a entrega, retenções e repasses anteriores antes de autorizar qualquer [repasse ou reversão](repasses.md#conferir-cada-centavo).

## Repetir a prova com Docker

Execute `./dev restore-test`. O [ensaio financeiro](../scripts/recovery/finance.sh) reaproveita o [abatimento da Maré](../api/tests/test_payments_postgres.py) e o PostgreSQL auxiliar da [restauração](../scripts/restore.sh). Os horários são simulados. As consultas de auditoria comparam os registros persistidos. A confirmação usa `grade_worker` pela função de laboratório já existente. O ensaio não concede permissões adicionais.

| Passo | Resultado exigido |
| --- | --- |
| Antes do ponto | Uma tentativa, fila incerta, identificação do movimento e nenhum estorno lançado. |
| Durante a janela perdida | O simulador guarda o recibo fora da cópia antes da confirmação no banco original. A origem registra uma devolução. |
| Após restaurar | A cópia volta ao estado incerto. Antes de conciliar, a equipe confere os registros financeiros recuperados. |
| Três recusas | O arquivo ausente, o valor de R$ 30,01 e a reutilização do identificador do aviso de resposta perdida deixam a tentativa e a fila incertas. Nenhum movimento é gravado. |
| Confirmação e repetição | Chega o recibo válido, seguido da mesma mensagem e de outro aviso sobre o mesmo movimento. Ficam dois avisos distintos de confirmação, uma tentativa encerrada e uma única devolução de R$ 30,00. |
| Conciliação | O livro e as notificações do simulador apresentam as mesmas duas referências financeiras, um recebimento de R$ 100,00 e uma devolução de R$ 30,00. |

O recibo é fictício e fica em diretório privado fora dos dados restaurados e do WAL. A verificação usa a identidade financeira da tentativa de teste. A prova cobre a convergência dos registros no laboratório. A autenticação de um extrato externo, a custódia fora da máquina e a homologação com o provedor real continuam necessárias antes de movimentar dinheiro. Preserve as evidências de operação em acesso restrito. Não publique recibos completos, identificadores de conta ou credenciais.
