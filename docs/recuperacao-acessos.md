# I3 e D7 · Revalidar o acesso depois da perda

Uma cópia das 10h00 pode devolver à ex-editora o direito de alterar a loja, mesmo que a equipe o tenha revogado às 10h08. A titular continua a mesma, mas já trocou a senha e o endereço de recuperação. Repetir o login contra o cadastro das 10h00 daria acesso com a senha antiga. **Mantenha o ambiente isolado até conferir direitos, fatores e contatos.**

## Como decidir a reabertura

1. A coordenação registra quem responde pelo incidente, os identificadores das lojas e vínculos afetados, o ponto restaurado e a janela sem histórico. Mantém a instalação anterior impedida de atuar e o auxiliar sem tráfego público. Em recuperação seletiva, extrai do auxiliar apenas os dados da loja alvo. As permissões e vendas mais recentes das outras lojas ficam na instalação atual.
2. Na perda total, invalide no servidor as sessões da loja, central e atendimento, códigos, convites, provas de recuperação e desafios pendentes. Inicie uma nova autenticação só depois de reconciliar os acessos. Bloqueie a entrada, a emissão de códigos e a reativação quando faltar uma decisão. Manter o bloqueio em uma transação confirmada evita que o erro da próxima verificação o desfaça.
3. Quem responde pela identidade compara a situação atual com uma fonte confiável fora da instalação perdida. Confira loja, pessoa, papel, versão, suspensão, mudança de senha, revogação de fator e destino de recuperação. Exija cobertura de todo o intervalo. Registre as divergências e o responsável por resolvê-las. Uma conta só pode ser recuperada após identificação independente, por exemplo presencialmente. Nunca use a caixa suspeita para provar que a própria caixa é segura.
4. Descarte a credencial antiga e os fatores de validade incerta. Uma titular reconfirmada pode redefinir a senha pelo destino atual aprovado. O registro de um novo fator exige nova cerimônia. Quem perdeu a edição pode voltar apenas com o acesso que ainda possuir. Confirme as recusas e o acesso legítimo com o papel da aplicação. A decisão de suspender uma vitrine continua valendo.
5. Registre a decisão do operador por jornada, com horário e restrições pendentes. Some o tempo de espera pela reconfirmação ao de recuperação. Registre em separado o primeiro serviço retomado, a conclusão das jornadas essenciais e a resolução das pendências. Se uma jornada essencial depender de acesso ainda bloqueado, a medição das duas horas propostas continua. A retomada também depende da conciliação das vendas e da [conferência física](recuperacao-fisica.md).

A autenticação do Grade Onze é local. A cópia traz os verificadores de senha, as chaves públicas dos fatores, a titularidade, os destinatários e os direitos de edição. Não há provedor externo de identidade nesta versão. Se uma instalação passar a usá-lo, exija a decisão **atual** desse provedor sobre contas, fatores e sessões antes de liberar o acesso. Uma credencial local recuperada não pode contornar a suspensão externa.

## Reproduzir com Docker

Use `./dev restore-test`. O [ensaio principal](../scripts/restore.sh) recupera uma cópia física com o WAL em um PostgreSQL auxiliar por socket privado. O [ensaio de acesso](../scripts/recovery/access.sh) acrescenta duas lojas de laboratório. Os horários abaixo são marcos simulados. Os 12 minutos de perda cabem nos 15 minutos propostos para esta hipótese. O relógio de uma recuperação real inclui as ações humanas.

| Marco | Operação e prova esperada |
| --- | --- |
| 10h00 | Registrar as referências da sessão, do convite, do vínculo de edição e da titular de controle. Verificar que o convite seria aceito, que a sessão da titular encontra o fator registrado e que a recuperação devolveria o destinatário antigo. Desfazer essa emissão de controle. |
| 10h08 | Revogar sessão, convite e edição. A titular troca senha e canal e revoga o fator. Suspender a segunda loja por segurança. Guardar a decisão separada da cópia. |
| 10h12 | Restaurar o ponto das 10h00. Confirmar que a edição e o fator obsoletos voltaram. Depois da invalidação comum, a sessão antiga e a tentativa de aceitar o convite falham. Isolar as duas lojas e remover os acessos duvidosos. |
| Três recusas | Tentar reabrir sem diário, com diário sem reconfirmação e com reconfirmação acompanhada de um diário truncado. Nos três casos, as duas vitrines ficam fechadas e a autenticação e a emissão de recuperação permanecem bloqueadas. |
| Decisão válida | Reconciliar o diário e o parecer presencial do mesmo incidente. Conferir que o endereço antigo não recebe uma emissão. Consumir uma única vez a prova destinada ao contato reconfirmado. A titular recupera a edição sem reativar o fator revogado. A ex-editora só lê depois de autenticar de novo. A segunda vitrine continua suspensa. |
| Repetição | Reaplicar a decisão e conferir que a senha redefinida continua em vigor. O convite, a sessão antiga e o código já consumido continuam sem efeito. |

### Alcance da prova

O [gerador de teste](../scripts/recovery/access-fixture.py) usa Argon2id e verifica a recusa da senha anterior contra os novos verificadores. A saída segue por canal privado para um arquivo temporário no contêiner de teste. Os registros de decisão têm identificadores, destinatário fictício, revisão e resultados. **Nunca anexe verificadores, senhas, cookies, códigos, links, chaves ou conteúdo da caixa ao relato do incidente.**

O ensaio consulta as funções do PostgreSQL como `grade_app` para verificar sessões, convites, destino, consumo e permissão. O fator é representado por um registro de teste. Não há autenticação em dispositivo físico nem envio de mensagem. A [jornada da interface e da caixa local](recuperacao.md) cobre a emissão pelo aplicativo.

O diário e o parecer presencial são simulados fora da cópia, no diretório privado do ensaio. Eles permitem testar os bloqueios e a repetição. Antes de colocar dados reais no sistema, a operação precisa implantar a guarda independente com controle de acesso, validar a autoria e a integridade dos registros e ensaiar a reconfirmação com as pessoas responsáveis. Este roteiro não autoriza reabrir uma instalação real.
