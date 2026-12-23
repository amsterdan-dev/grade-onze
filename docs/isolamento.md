# I4 · Impedir duas instalações ativas

Uma máquina volta depois da falha. O endereço da loja já aponta para o destino recuperado, mas o trabalhador antigo ainda tem uma tarefa pendente. Se alcançar o provedor, pode repetir uma cobrança ou disparar uma mensagem. A mesma tarefa pode estar disponível nas duas cópias do banco. **A coordenação precisa de uma barreira externa antes de liberar gravações, consumo da fila e envios.**

## Decisão do operador

1. Mantenha o destino isolado. Identifique a instalação anterior, suas réplicas, tarefas e políticas de reinício. Registre quais caminhos dão acesso a clientes, armazenamento, filas e provedores.
2. A partir de um controle independente da máquina antiga, impeça sua reinicialização ou retire todas as rotas de entrada e saída, inclusive conexões privadas e acessos diretos. Se houver caminhos por credenciais ainda válidas, revogue esses acessos e confira a troca nos serviços envolvidos.
3. Verifique o estado efetivo pelo controle externo e pelos registros de destino. Um processo parado pode voltar com a máquina. Uma trava dentro do banco restaurado protege apenas aquela cópia. Se alguma origem ou rota permanecer incerta, **bloqueie a retomada** até a equipe de infraestrutura resolver a divergência.
4. Confira tentativas por origem antes de contabilizar efeitos únicos. Registre o horário, a instalação autorizada, o responsável, as contagens e os bloqueios ainda vigentes. Sem divulgar credenciais, anexe a evidência de isolamento ao registro do incidente.
5. Mantenha a máquina anterior em quarentena. Reconfirme a barreira após mudanças de rede ou reinício. Antes de retomar as jornadas, complete a [revalidação de acessos](recuperacao-acessos.md), a conciliação financeira e a [conferência física](recuperacao-fisica.md). A espera pela confirmação entra no tempo de recuperação.

## Repetir a prova local

Execute `./dev fence-test` com Docker. O [roteiro](../scripts/recovery/fence.sh) usa a imagem Python fixada por digest e a baixa apenas se estiver ausente. Não há build do aplicativo nem publicação de portas. O Docker aloca duas redes internas. Em máquina sem faixas automáticas livres, defina `FENCE_LIVE_SUBNET` e `FENCE_HELD_SUBNET` com duas faixas IPv4 privadas distintas e desocupadas. Preserve redes de outros projetos.

O Docker do laboratório faz o controle externo. Cada instalação roda a mesma [sonda](../scripts/recovery/fence.py) e tem uma cópia da tarefa em seu próprio sistema de arquivos. Um terceiro contêiner representa o cliente e os quatro serviços de destino. Os simuladores de armazenamento, fila, pagamento e e-mail compartilham um processo e contam operações separadas. O processo identifica a origem pela conexão TCP antes de deduplicar a única operação de cada serviço.

| Prova | Resultado exigido |
| --- | --- |
| Instalação anterior ainda conectada à rede ativa | O controle rejeita a abertura. Nenhuma escrita ou chamada aos serviços. |
| Instalação anterior movida para a quarentena e reiniciada, mas falta a prova | A abertura continua bloqueada. Nenhuma escrita ou chamada aos serviços. |
| Quarentena comprovada pelo Docker | Duas redes internas, sem portas publicadas. Somente o cliente e o destino na rede ativa. Somente a origem anterior na outra. Cada máquina tem uma única conexão de rede. |
| Retorno da máquina antiga com a tarefa pendente | O cliente não consegue escrever nela. Ela não consegue escrever no destino e as oito tentativas de contatar os serviços falham. A tarefa continua pendente. |
| Liberação após nova conferência externa | Uma escrita no destino. A perda de uma resposta provoca repetição. Cada serviço registra duas tentativas da máquina autorizada e um efeito único. Nenhuma solicitação de origem inesperada. |

O comando retorna `1` se faltar uma prova para a liberação final, se houver efeito indevido ou se a limpeza falhar. A mensagem final de sucesso aparece depois da remoção dos três contêineres e das duas redes da execução. As contagens ficam no resultado do ensaio. Não há conexão com provedores reais.

Este ensaio reproduz uma partição de rede e o reinício de um processo com trabalho persistido. Os dois lados compartilham o mesmo Docker. Para usar o procedimento numa instalação real, a equipe responsável precisa demonstrar o bloqueio da máquina anterior no controle do próprio ambiente, inclusive em cenários de retorno automático.
