# Registros de decisão arquitetural

## ADR 002 · Monólito modular

Aceita na fundação. A grade e as autorizações futuras dependem de transações locais consistentes. Manter uma API organizada por contexto, com composição externa. Operações que cruzam módulos usam portas e contratos públicos. O custo é coordenar alterações de esquema e entrega. Reabrir se a medida de carga ou a autonomia das equipes justificar uma separação. [Responsabilidades](dominio.md).

## ADR 008 · Docker para toda a equipe

Aceita na fundação. Um clone precisa reproduzir a revisão ativa sem instalar linguagens na máquina. Usar imagens por digest e instalação congelada em camadas. Os contêineres de ferramenta são descartáveis. O comando de entrada renova os volumes anônimos de dependências ao recriar os serviços da aplicação. O banco tem volume nomeado próprio. Há custo de disco e tempo na primeira execução. Reavaliar se o ensaio de troca de branch ou uma nova arquitetura de CPU falhar. [Ensaio T10](desenvolvimento.md).

## ADR 009 · Primeira entrega por PR

Aceita para a base vazia. A referência inicial é um commit vazio. A regra sem exceções exige PR e histórico linear. A primeira revisão de responsáveis é manual, pois o arquivo ainda não existe na base. A [configuração inicial](../.github/ruleset-main.json) será atualizada com os nomes e a origem dos checks reais antes de integrar o PR. Reabrir ao entrar uma segunda pessoa elegível.

## ADR 011 · Camadas dentro do contexto

Aceita. Domínio decide com valores explícitos e biblioteca padrão. Aplicação organiza o caso de uso e declara portas. Apresentação converte HTTP e infraestrutura mapeia persistência. A composição em `bootstrap` conecta os adaptadores. Integrações usam a superfície pública dos módulos. Preferimos localizar juntas as partes que mudam pela mesma regra. Usar [Import Linter](../api/pyproject.toml) para prevenir dependências invertidas e revisar SQL em separado. Reavaliar se um limite começar a exigir acesso constante a tipos privados.

## ADR 012 · Funcionalidades no frontend

Aceita. Uma rota compõe funcionalidades pelas suas entradas públicas. A pasta `api` de cada ação adapta o cliente gerado. Tipos e caminhos relativos participam da mesma verificação dos aliases. O custo é manter uma [regra de dependências](../web/.dependency-cruiser.mjs) além do Vite+. As provas incluem imports proibidos que compilariam normalmente. Rever se duas funcionalidades demonstrarem uma necessidade compartilhada real.

## ADR 013 · A mesma identidade nas três áreas

Aceita para os [estudos](interface.md). O enquadramento do tecido dá lugar à identificação precisa da peça no trabalho operacional. Tipografia, marca e hierarquia unem as telas. A frequência das ações orienta quanto movimento usar. O custo é verificar cada área também no celular, com teclado e movimento reduzido. Rever com dados de uso se a ornamentação competir com a leitura ou atrasar uma tarefa.

## ADR 003 · Isolamento no PostgreSQL

Aceita para os dados iniciais. Usar banco compartilhado, identificador da loja nas chaves compostas e [políticas de linha](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) para leitura e escrita. O cadastro de endereços tem uma visão restrita de lojas ativas. O papel de aplicação somente enxerga as linhas liberadas após definir o contexto local da transação e continua obrigado a autenticar e autorizar cada operação. A migração e o provisionamento usam identidades próprias. Testar a mesma conexão com Aurora, sem contexto, Maré e sem contexto novamente. A tentativa de inserir um registro fora da loja deve falhar com SQLSTATE 42501. Reabrir se houver requisito de banco dedicado por vendedor.

## ADR 015 · Primeiro ensaio de recuperação

Em validação. Criar a [cópia física](https://www.postgresql.org/docs/current/app-pgbasebackup.html), conferir o manifesto e usar o [arquivo de WAL](https://www.postgresql.org/docs/current/continuous-archiving.html) para reproduzir uma gravação que ocorreu depois da cópia. A consulta no auxiliar precisa incluir a mudança e excluir uma escrita posterior ao ponto de restauração. O processo auxiliar escuta somente em socket privado. Revogar sessões antes de qualquer hipótese de reabertura.

O ensaio de fundação usa dados descartáveis, arquivo de WAL local e nenhuma conexão com a produção. O intervalo medido começa na inicialização do auxiliar. Não estima o tempo de recuperação de uma loja real. Reabrir com armazenamento de arquivos, cópia externa, perda de acesso, operação física e integrações financeiras.

## ADR 006 · Renderização por loja

Aceita para a primeira vitrine. Cada criação de roteador recebe um QueryClient. A chave inclui host, visibilidade e a chave gerada para o recurso. Só o resultado público é hidratado. No servidor, a requisição segue para um destino interno fixo. Uma lista de hosts permitidos restringe o cabeçalho repassado, sem encaminhar cookies. A API confere o cadastro ativo. A página de administração usa `ssr: false`. A troca de sessão em outra aba cancela a consulta antiga e remove dados privados. Rever o escopo das chaves antes de manter mais de uma identidade privada em memória.

A árvore de rotas gerada pelo Start registra o tipo de `getRouter` ao mesmo tempo que o roteador importa a árvore. A [regra de ciclos](../web/.dependency-cruiser.mjs) reconhece exclusivamente esse par e proíbe que a dependência gerada de volta ao roteador tenha efeito em execução. Os demais ciclos e dependências de tipo continuam verificados.

## ADR 007 · OpenAPI e cliente de consulta

Aceita. O [contrato](../contracts/openapi.json) determina operações, modelos e cabeçalhos. [Orval](../web/orval.config.ts) usa os verbos da API para decidir entre consulta e mutação. Ativar as duas opções globalmente inverteu as leituras e escritas no primeiro ensaio. Na fundação, a revisão `27fac4e` produziu duas consultas e três mutações. Na versão 0.20.1, os 69 verbos produzem 27 consultas e 42 mutações. Os modelos são gerados à parte para o transporte importar o erro sem depender do cliente que ele próprio atende.

A camada de transporte preserva status, cabeçalhos e respostas vazias. O painel distingue conflito de chave, revisão vencida e falta de confirmação. Uma nova submissão requer ação explícita. Confirmar a compatibilidade com `./dev contract-check` e as seis precondições com `./dev e2e`. Reavaliar ao adicionar uploads, paginação e integrações externas.

## ADR 010 · Identidade das imagens e ensaio

Aceita para Linux amd64. O PR testa o código integrado à base. O squash cria um SHA diferente. Exigimos uma nova CI desse SHA e guardamos os dois arquivos exportados, com os IDs de configuração inspecionados depois da recarga. A soma do arquivo identifica o transporte. O digest do GHCR identifica o manifesto da imagem distribuída. O manifesto da entrega relaciona ambos e atribui a imagem da API ao trabalhador e à migração. O ensaio verifica o assinante reutilizável, a referência e o SHA antes de usar o banco. Detalhes no [procedimento da entrega](entrega.md).

Mantemos os ambientes de ferramentas existentes. Nos runtimes, as bases Alpine, o conjunto de pacotes corrigidos e a remoção do npm reduzem os componentes distribuídos. A troca de libc exige teste real de carregamento dos módulos nativos, PostgreSQL, SSR e encerramento a cada construção. Se a revisão exata de um pacote sair do espelho, atualizar as versões em PR e repetir a varredura. Rever este recorte antes de habilitar outra arquitetura ou ambiente persistente.

## ADR 014 · Autorização das tarefas por loja

### Limpeza de sessões na fundação

Aceita. A cada ciclo, selecionar as lojas ativas e excluir até 250 sessões por loja com oito horas de duração ou trinta minutos de inatividade. A consulta de autenticação aplica esses limites mesmo se o processo parar. Cada lote usa a política de linha do PostgreSQL, um limite de tempo e bloqueio com `SKIP LOCKED`. Uma sessão em uso volta a ser candidata no próximo ciclo. Ao receber TERM, terminar o lote e parar antes da próxima loja. O sinal de vida é atualizado depois do ciclo. Reavaliar intervalos, capacidade, índices e papel de execução antes das filas de pedidos.

### Execução com delegação na entrega 02

Aceita. O [procedimento B3](tarefas.md) separa os papéis e as transações de despacho e execução. A loja vem da gravação autorizada. Cada tarefa exige uma posse vigente e um contexto local de transação. A autorização delegada é conferida novamente antes do efeito. Uma obrigação própria da plataforma usa autorização específica. Origens incertas ficam retidas.

O PostgreSQL permite confirmar o efeito local e o resultado da tarefa em uma transação. As rotinas privilegiadas têm acesso limitado por função e os testes exercitam os papéis reais. Uma integração externa exigirá idempotência e conciliação próprias. Reavaliar a fronteira do processo quando houver outro executor ou armazenamento.

## ADR 016 · Suspensão comercial e incidente de segurança

Aceita para a entrega 02 com dados fictícios. O fechamento do host e a revogação das sessões fazem parte da mesma transação. A consulta do endereço mantém um bloqueio compartilhado até a conclusão. Isso evita que uma autenticação iniciada durante a suspensão grave uma sessão reutilizável depois da reabertura. A moderação pode aguardar uma consulta em curso. O tempo de autenticação e o volume de operações simultâneas precisam entrar no ensaio de carga.

A [política B4 e D2](suspensao.md) separa as obrigações anteriores da abertura de novas vendas. A causa define o canal de atendimento e o encaminhamento de um link emitido. Reavaliar com a operação antes do piloto e com o adaptador de pagamentos antes de atribuir efeito definitivo a uma expiração.

## ADR 017 · Sessão e revisão do vínculo

Aceita para o perfil da loja. Uma mesma pessoa pode consultar a vitrine de uma confecção e editar a de outra. O [contexto privado](lojas.md) informa a capacidade local e permite encerrar a sessão sem precisar ler o formulário restrito. A consulta não enumera vínculos em outros hosts. O navegador só envia o cookie na origem de destino.

A permissão atual, sozinha, não distingue a devolução de um privilégio da continuidade da delegação. Uma revisão de acesso por vínculo invalida autorizações antigas, mesmo se a função atual tiver o mesmo nome. A sessão é encerrada na mudança e renovada com uma entrada autenticada. A decisão segue a [gestão de sessões](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) e a [autorização por requisição](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html). Reavaliar o modelo ao introduzir convites, transferência de titularidade e autenticação reforçada. Não unificar contas a partir de e-mails coincidentes.

## ADR 018 · Solicitação e ativação de loja

Aceita para a entrega 02. Uma confecção pode solicitar um endereço antes de comprovar a titularidade. Reservá-lo nessa etapa permitiria impedir a entrada de outra confecção com uma proposta anônima. O [cadastro](vendedores.md) grava uma solicitação pendente em área da plataforma. A aprovação futura terá de validar a titularidade, conferir novamente a disponibilidade e criar o vínculo com a loja em uma transação.

Uma tentativa identificada pela mesma chave recupera o protocolo quando o retorno se perde. Outra chave inicia outra análise, até o limite por contato. O e-mail fica na tabela de solicitações, fora da vitrine, das URLs e do recibo. O custo é precisar de uma política de retenção, controle de volume e uma forma segura de recuperar solicitações após sair da página. Rever antes de abrir a central a dados reais.

## ADR 019 · Confirmação de contato

Aceita para a entrega 02 em ambiente fictício. Um protocolo identifica a proposta. O código entregue separadamente comprova o acesso ao e-mail dessa proposta. A aprovação de titularidade e a abertura de loja exigem outras decisões. Seguimos o [guia de verificação de e-mail da OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Email_Validation_and_Verification_Cheat_Sheet.html) para aleatoriedade, validade e uso único.

O caso de uso confirma a transação antes de entregar a mensagem. Com isso, o SMTP não segura bloqueios do banco e o destinatário não recebe um código de uma transação revertida. Existe um intervalo em que o banco já gravou a emissão e o envio pode falhar. Para a simulação, essa emissão consome o limite normal e a pessoa pode pedir outra. Reavaliar entrega durável, proteção dos dados de envio, reconciliação, limites globais e tratamento de devoluções antes de usar um provedor externo. Nenhum envio automático é disparado pela restauração.

A migração 0006 mantém o estado de confirmação em uma tabela com RLS forçada. A API só tem permissão de execução nas funções de emissão e consumo. O bloqueio da solicitação serializa emissão, troca de contato e confirmação. Na recuperação, a instalação candidata precisa invalidar códigos pendentes e reconciliar contatos já confirmados com as alterações posteriores ao ponto restaurado, conforme I3 e D7. A prova local cobre a invalidação de códigos pendentes.

## ADR 020 · Ativação e primeiro vínculo

Aceita para o [ensaio de ativação](ativacao.md) da entrega 02. Duas confecções podem usar o mesmo nome ou pedir o mesmo subdomínio. A decisão se refere a um protocolo confirmado, ao endereço e à evidência daquela análise. O banco serializa a decisão por protocolo e impõe unicidade ao endereço inclusive entre propostas concorrentes. A revisão do contato é identificada pela emissão que foi confirmada. Uma tentativa idêntica recupera a decisão, mesmo quando a resposta anterior se perdeu.

A loja e a titular nascem juntas. A vitrine pública pode identificar a confecção antes da primeira coleção. O vínculo permanece inativo até uma jornada própria de convite e criação de credenciais. A aprovação não reaproveita conta de outra loja por semelhança de nome ou e-mail. A revisão de acesso e a revogação de sessões continuam sob a regra do ADR 017.

O comando local simula uma autoridade de análise usando um papel técnico restrito. O histórico indica esse papel e a referência fictícia. A equipe ainda precisa de identidade individual, autenticação reforçada, análise de evidência e auditoria de acesso no painel da plataforma. Até lá, não há caminho autorizado para executar a análise em produção.

## ADR 021 · Cota de execução e documentação

Aceita na 01.6, revisão v018. Documentos que não entram nas imagens podem ser verificados sem instalar as dependências da aplicação. Filtrar o workflow por caminho pode deixar o merge pendente. Confiar apenas em jobs pulados pode liberar uma omissão indevida. A [política de escopo](entrega.md#economia-de-minutos) mantém os nove checks, exige evidências explícitas em CI required e originalmente concentrava a classificação em Quality. A [decisão 027](#adr-027--paralelismo-e-medição-da-ci) separou a classificação.

O custo é manter um pequeno conjunto de jobs para documentação e esperar Quality antes dos seis jobs paralelos no fluxo completo. Em troca, uma falha de qualidade também evita executar a bateria cara. Reavaliar a lista permitida no mesmo PR que passar a consumir Markdown no produto, mudar o contexto do Docker ou introduzir geração de código a partir de documentos. Se houver dúvida, retirar a dispensa e validar tudo.

## ADR 022 · Emissão e revogação do primeiro convite

Aceita para o [simulador de titularidade](ativacao.md#convite-da-titular) da entrega 02. A análise aprova a confecção. A titular ainda precisa tomar posse da conta. Separar essas operações permite revogar uma emissão sem desfazer o parecer ou retirar a vitrine. A operação local exige protocolo e endereço coincidentes. O destinatário resulta do contato confirmado e do vínculo pendente, sem escolha livre do operador.

Um identificador distingue cada envio. A [migração 0008](../api/migrations/versions/0008_owner_invites.py) limita a uma prova pendente por loja. O banco marca o vencimento, conserva a revisão de acesso e mantém somente o resumo do código. O serviço usa aleatoriedade do sistema e a mensagem não leva o segredo em URL. A orientação de [recuperação de acesso da OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html) fundamenta a expiração e a guarda da prova. O aceite deverá conferir validade, host, revisão e titular na mesma transação e impedir o reuso.

A entrega ao Mailpit ocorre após o commit, sem segurar bloqueios durante a comunicação SMTP. Se falhar, a compensação indica a emissão exata. Em caso de interrupção sem resposta, o operador pode revogar e emitir de novo. Um serviço externo exigirá revisão desse procedimento, identificação individual do operador e acompanhamento de entregas. O papel de análise permanece exclusivo do laboratório. Uma cópia restaurada perde as provas ainda pendentes, inclusive as revogadas depois do ponto recuperado.

## ADR 023 · Primeiro acesso da titular

Aceita na entrega 02. O [aceite](ativacao.md#primeiro-acesso) cria a credencial da conta pendente naquela loja. A consulta inicial confere a prova antes de calcular o hash de senha. O cálculo com Argon2id ocorre fora da transação. Em seguida, o PostgreSQL bloqueia a loja e o vínculo na mesma ordem das operações administrativas. Confere novamente a aprovação, a identidade, a revisão de acesso, a validade e o resumo do convite. A [migração 0009](../api/migrations/versions/0009_enrollment.py) remove a prova e ativa o vínculo em um único commit. Duas requisições concorrentes não podem sobrescrever a credencial escolhida pela vencedora. Uma revogação durante o cálculo continua valendo.

O contrato 0.5.0 recebe código e senha apenas no corpo. Os erros de convite não distinguem expiração, revogação, reuso e código desconhecido. A rota de primeiro acesso dispensa SSR e usa o cliente Orval diretamente. Os campos são mantidos no formulário e ficam fora das chaves, variáveis persistidas e caches do TanStack Query. A titular faz login separadamente e começa com permissão de consulta. Nenhuma ação privilegiada é liberada com o convite.

Adotamos normalização NFC no cadastro e na entrada, comprimento de 15 a 128 caracteres e comparação do valor inteiro com uma lista local reduzida. Referências para a decisão incluem [NIST SP 800-63B](https://pages.nist.gov/800-63-4/sp800-63b.html#passwords) e as orientações da OWASP sobre [armazenamento de senhas](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) e [provas de uso único](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html). A lista do laboratório não cobre um corpus de senhas comprometidas. Antes do uso comercial, validar uma fonte local atualizável, limites de tentativas, custo de memória sob carga, recuperação da conta e autenticação reforçada.

## ADR 024 · Convites de equipe para consulta

Aceita na entrega 02. A titular recebe o vínculo na aprovação da loja. Para a equipe, criar uma conta inativa em cada envio acumularia cadastros abandonados e bloquearia o endereço em reenvios. A [migração 0010](../api/migrations/versions/0010_team.py) mantém o convite separado até o aceite. O vínculo nasce uma única vez com permissão de consulta. A API não aceita e-mail, loja ou papel como parte do aceite.

A opção no formulário escolhe entre dois comandos do contrato 0.6.0. Cada um valida a sua própria prova no servidor. Compartilhamos o caso de uso de primeiro acesso e a política de senha. Em cada loja, o banco mantém no máximo uma prova pendente por destinatário. Revalida a titular, a revisão de acesso e o prazo sob bloqueio antes do consumo. Uma falha tardia de SMTP só pode invalidar a própria emissão. Depois da restauração, os dois tipos de prova pendente perdem a validade. A decisão segue as recomendações da OWASP sobre [privilégio mínimo](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) e [códigos de uso único](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).

Só o provisionamento local habilita a emissão e a revogação para `grade_review`. A autenticação da conta técnica não identifica uma pessoa. O registro distingue o operador técnico da titular ativa que condicionou o envio. Antes da administração pela titular, exigir autorização individual, autenticação reforçada e confirmação da loja e do destinatário. Para voltar, interromper a emissão e bloquear `POST /api/team-enrollments`, preservando o histórico e as contas aceitas.

## ADR 025 · Papéis e transferência da loja

Aceita na entrega 02 para o [ensaio de equipe](equipe.md). A permissão de editar o nome e a responsabilidade pela loja têm ciclos diferentes. Uma troca entre duas leitoras precisa encerrar as duas sessões mesmo quando nenhuma das duas podia editar. Ao transferir, retiramos a edição de ambas e mantemos um único vínculo de titularidade. A antiga titular pode ser removida em operação separada. A remoção conserva a conta inativa e impede novo convite para o mesmo endereço.

A [regra de domínio](../api/src/marketplace/modules/platform/domain/team_access.py) exige confirmação da ação, loja e pessoa. Não mantemos uma transação aberta durante a digitação. A [migração 0011](../api/migrations/versions/0011_team_access.py) compara as revisões de acesso e a geração de titularidade da prévia sob bloqueio da loja. Só comparar os identificadores deixaria passar a autorização antiga após uma transferência de ida e volta. A referência por loja é única. A decisão, a revogação de sessões e as alterações de vínculo são atômicas. Para conferir uma operação de resultado incerto, consultar o recibo antes de abrir outra decisão. Adotamos as orientações da OWASP sobre [mudanças de privilégio](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) e [conferência antes de executar](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html).

A conta técnica `grade_review` só recebe execução por provisionamento local. O registro indica quem operou o laboratório, a titular vigente e a pessoa afetada por identificadores separados. O endereço digitado serve à conferência. Uma pessoa com acesso ao terminal local pode simular a decisão. O painel de administração exigirá autorização individual, autenticação reforçada e confirmação de responsabilidade. Reavaliar o uso da referência fictícia, a validade temporal da confirmação, a aceitação pelas duas partes e a retenção dos recibos antes de uso comercial.

## ADR 026 · Recuperação de acesso

Aceita na entrega 02 para a [simulação local](recuperacao.md). A API confere origem e loja ativa. Para todo pedido válido, devolve 202 antes de procurar a conta. Usamos [tarefas após a resposta no FastAPI](https://fastapi.tiangolo.com/tutorial/background-tasks/) e a caixa local. Seguindo as [orientações da OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html), mantemos a resposta uniforme, limitamos emissões e exigimos nova entrada após a troca. Só o endereço atual de um vínculo ativo com convite aceito e destinatário correspondente recebe a mensagem. O endereço de destino vem do banco.

A [migração 0012](../api/migrations/versions/0012_password_reset.py) separa as provas por loja e vínculo. O código aleatório de 32 bytes tem uso único e validade de 15 minutos. O banco guarda o resumo SHA-256 até encerrar a emissão. Uma consulta preliminar evita calcular Argon2id para um código ausente. Após o cálculo, a transação bloqueia o vínculo, confere a revisão, consome a prova ainda válida, altera a senha e revoga as sessões por meio da regra de rotação existente. O aviso sai depois da confirmação da transação. Uma falha no aviso preserva a troca.

O processamento em memória pode perder pedidos. Antes do uso real, exigir entrega durável de avisos, controle de abuso por origem e por conta, medição de tempos, retenção definida e recuperação independente em caso de comprometimento. Na etapa 07, I3 e D7 exigem reconciliar credenciais e canais alterados após o ponto restaurado. Invalidar sessões e códigos por si só deixaria uma senha antiga voltar a funcionar.

Para recuar, bloquear as duas operações de recuperação e reverter web e API juntas. Preservar o histórico, as novas credenciais e todas as revogações. Não restaurar a base antiga para desfazer uma alteração de interface.

## ADR 027 · Paralelismo e medição da CI

Aceita na 01.6, revisão v019. As verificações de código esperavam a qualidade inteira para descobrir se a mudança era documental. Nos quatro PRs de código de #13 a #16, a classificação em si levou até um segundo em cada execução. Os oito jobs de qualidade somaram 854 s. Um [job de classificação independente](../.github/workflows/ci.yml) permite iniciar os sete trabalhos após determinar o escopo. A regra da main continua com nove checks. O [agregador](../scripts/ci-required.jq) exige escopo comprovado, validação coincidente e o conjunto exato de resultados. A entrega da main continua dependendo das evidências. A mudança acrescenta um job curto e pode consumir mais minutos quando a qualidade falha cedo. Acompanhar duração e consumo separadamente.

A [divisão das jornadas](entrega.md#paralelismo-e-duração) reduz a repetição entre UI e E2E. O inventário tem de falhar se houver omissão ou interseção. Manter Impeccable junto das referências visuais, os testes de acessibilidade nos fluxos respectivos e o contrato com navegador. Se a divisão falhar, retirar a seleção de ambas as execuções para usar a suíte integral até a correção.

As [montagens do BuildKit](https://docs.docker.com/build/cache/optimize/) guardam downloads do npm e do uv, com identificadores separados por ferramenta e estágio. Os lockfiles mantêm a instalação congelada. Os runners hospedados usam builders efêmeros independentes. A reutilização é local ao builder. Nenhum diretório de cache vai no transporte de CD. Manter o banco e as provas descartáveis e a verificação de identidade das imagens. Se houver regressão, reverter as mudanças do workflow e do agregador juntas pelo fluxo protegido e repetir as contraprovas.

## ADR 028 · Prova da titular para consultar a equipe

Aceita para a entrega 02 em ambiente local. Uma sessão que vê a vitrine pode pertencer a uma integrante. Para ler os endereços da equipe, a API confere titularidade ativa, senha atual e uma [chave de acesso](https://www.w3.org/TR/webauthn-3/) com verificação da pessoa pelo autenticador. Usamos [py_webauthn](https://pypi.org/project/webauthn/), isolada no [adaptador](../api/src/marketplace/modules/platform/infrastructure/passkeys.py). O [cadastro](https://duo-labs.github.io/py_webauthn/registration.html) inicial é separado da [autenticação](https://duo-labs.github.io/py_webauthn/authentication.html). A primeira resposta nunca entrega a lista.

O host da loja identifica a parte confiável. A aplicação valida também a origem exata com esquema e porta, a sessão e o CSRF. A [migração 0013](../api/migrations/versions/0013_team_passkeys.py) guarda a chave pública, identificador e contador por vínculo, em tabelas com isolamento forçado. A credencial privada permanece sob controle do autenticador. O banco permite um desafio vigente de 120 segundos por sessão. A resposta consome o desafio inclusive quando o verificador a rejeita. Só a transação que o consumiu pode concluir a consulta. Contadores positivos precisam avançar. Um autenticador sem contador pode retornar zero em todas as confirmações.

A confirmação vale para uma consulta. Não acrescenta privilégios à sessão. Cada mudança de papel exigirá confirmação específica da ação e de sua revisão. As rotas ficam fechadas fora do laboratório com central local. Para recuar, desabilitar as rotas e retirar a tela, invalidar sessões e preservar chaves, contadores e revogações.

A confiança no primeiro cadastro depende da senha e da sessão. Antes de liberar o fluxo a pessoas reais, validar a identidade inicial por canal independente, limitar tentativas por conta e origem, prover avisos de alteração, auditoria, formas de contingência e [substituição segura de fatores](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html). A restauração local conserva o contador do ponto restaurado e remove desafios. A reconciliação com mudanças posteriores cabe à entrega 07.

## ADR 029 · Uma confirmação por decisão da equipe

Aceita no laboratório da entrega 02. A lista da equipe pode ficar desatualizada enquanto a titular pensa. Outra sessão pode mudar o acesso ou transferir a titularidade. Uma prévia vinculada à sessão guarda o vínculo, a loja, a geração da titularidade e as revisões das duas pessoas por até um minuto. A API entrega um identificador opaco de prévia para cada integrante. A [regra de confirmação](../api/src/marketplace/modules/platform/domain/team_access.py) confere a pessoa e a ação, inclusive quando o pedido parte do painel.

Para confirmar, a titular informa a senha atual. A API emite um desafio WebAuthn de uso único. Liga a origem à intenção explícita, que inclui a referência da prévia, o endereço da loja, a destinatária e a ação. [A aplicação](../api/src/marketplace/modules/platform/application/team_keys.py) exige a mesma intenção ao receber a resposta. O desafio de consulta tem outra finalidade e não autoriza uma escrita. A emissão invalida outras prévias daquela sessão. O servidor mantém a decisão por até 120 segundos para a confirmação.

A [migração 0014](../api/migrations/versions/0014_panel_changes.py) separa os pontos de entrada do painel e restringe o acesso às funções internas da 0013. A API do laboratório não recebe o papel do simulador. Ao confirmar, o banco bloqueia primeiro o host, sem promover um bloqueio compartilhado entre duas decisões concorrentes. Confere a sessão e as duas revisões, verifica o contador e reaproveita a alteração da 0011 dentro da mesma transação. A transferência revoga as sessões sem apagar o recibo. Uma resposta rejeitada depois do consumo exige nova confirmação. A referência fictícia tem unicidade por loja. Em caso de colisão, a decisão é recusada sem sobrescrever a anterior.

O [teste de integração](../api/src/marketplace/modules/platform/tests/test_panel_changes_postgres.py) usa uma chave inerte para isolar a disputa de duas sessões no PostgreSQL. A [jornada do painel](../web/e2e/team-changes.spec.ts) usa o autenticador virtual do Chromium, inclusive para transferir a titularidade. A recuperação do banco deve conservar a decisão confirmada, as remoções e o contador. Uma transferência pendente não pode sobreviver à sessão.

Para recuar, interromper a gestão e a consulta da equipe no painel, revogar as sessões e reverter API e web em conjunto. A versão anterior depende de permissões retiradas na 0014. Conservar a revisão, as chaves e os recibos. Antes de liberar acesso real, cumprir os limites de autenticação da ADR 028, definir retenção do histórico e reconciliar decisões posteriores ao ponto de recuperação.

## ADR 030 · Moderação por loja e por decisão

Aceita no laboratório da entrega 02. O nome comercial pode se repetir. A fila de moderação mostra cada nome com o subdomínio, o identificador e a revisão. O diálogo mantém uma cópia do alvo ao abrir, mesmo que a lista mude de ordem. A decisão envia também o motivo comercial ou de segurança. O servidor precisa reconhecer a mesma loja antes de emitir a prova e ao concluir a operação.

A [central de moderação](suspensao.md#moderação-na-central) tem sessão separada dos painéis e da análise de cadastros. A API aceita a origem exata na central e exige o cabeçalho de proteção contra requisições forjadas após o login. A sessão e a autorização pertencem à operadora. Um desafio WebAuthn de até dois minutos vincula a sessão, a geração da autorização, a origem e o propósito. Cadastro de chave, consulta e suspensão são operações diferentes. Emitir um novo desafio substitui o anterior. [A aplicação](../api/src/marketplace/modules/platform/application/moderation.py) consome a resposta uma vez, mesmo se a verificação falhar.

A [migração 0015](../api/migrations/versions/0015_moderation.py) reserva funções específicas ao laboratório. A operadora recebe acesso explícito às duas lojas do exercício. A consulta assinada registra na sessão as revisões do cadastro e da ativação que foram apresentadas à operadora. Um diálogo aberto antes de uma suspensão seguida de reabertura perde a validade mesmo que a operadora ainda não tenha pedido o desafio. A transação verifica a autorização, bloqueia o host antes do perfil da loja e exige a revisão apresentada. Uma mudança de endereço ou de ativação invalida a decisão em curso mesmo que a loja volte ao estado anterior. O recibo e a suspensão são gravados juntos. O gatilho da 0003 revoga as sessões da loja. A retirada de uma permissão invalida também as sessões da operadora.

O primeiro cadastro da chave depende da senha local. Aplicam-se os limites de identidade, recuperação e proteção contra abuso da ADR 028. Antes de liberar a central, definir gestão independente das operadoras, revisão de escopos, consulta auditada de recibos, reabertura controlada e reconciliação após restauração. Em caso de falha, desabilitar o acesso à central, retirar as permissões de execução e revogar as sessões antes de recuar web e API. Preservar o histórico, as suspensões e a estrutura do banco.

## ADR 031 · Compra de teste por loja e pessoa

Aceita para a entrega 02 em desenvolvimento e teste com `central.localhost`. A [compra fictícia](compra.md) permite verificar isolamento e recuperação antes de expandir o catálogo. As duas lojas usam o mesmo código de produto com preços diferentes. Recalcular o pedido a partir da vitrine atual poderia alterar o valor aceito.

A [Plataforma](../api/src/marketplace/modules/platform/public.py) resolve a loja pelo endereço e valida sessão e CSRF nas operações privadas. A confirmação exige também a origem exata. O [Comercial](../api/src/marketplace/modules/commerce/application/purchases.py) exige autorização de compra própria, valida a seleção e registra o pedido. O [adaptador entre módulos](../api/src/marketplace/integrations/purchases.py) reúne essas decisões na mesma transação. O navegador envia a identificação e a revisão da oferta, o código, o tamanho e a quantidade. A API recusa campos extras. O banco copia da oferta bloqueada o nome, a moeda e o preço unitário em centavos. O total resulta da multiplicação pela quantidade.

A [migração 0016](../api/migrations/versions/0016_demo_purchases.py) aplica segurança por linha a cada loja e restringe os pedidos também à compradora. O papel da aplicação executa funções específicas sem acesso direto às tabelas. As funções privadas conferem a sessão, o vínculo ativo e a autorização de compra. Conceder ou revogar essa autorização invalida as sessões da pessoa naquela loja. A vitrine pública pode exibir a oferta sem abrir uma sessão. Quando a oferta sai do ar, o histórico continua acessível a quem mantém autorização.

Na primeira confirmação a [interface](../web/src/features/storefront/ui/use-purchase.ts) gera uma chave `Idempotency-Key`. A unicidade por loja, pessoa e chave protege também duas confirmações concorrentes. A aplicação consulta o recibo antes de validar a oferta atual e volta a procurá-lo se outra transação confirmar a compra durante a retirada da oferta. A mesma seleção recebe o recibo original. Outra seleção com a mesma chave ou uma compra nova com revisão desatualizada recebe 409. Após perder a resposta, a interface exige uma consulta antes de oferecer a repetição. A chave pendente fica em memória. A recuperação após fechar a página depende da consulta aos dez pedidos recentes. Antes da venda real, prever a recuperação de uma tentativa específica após reiniciar o navegador.

Para recuar, bloquear as operações de teste, retirar as permissões de execução do laboratório e reverter web e API juntas. Preservar a migração aditiva, os recibos e as revogações. A migração recusa a remoção das tabelas. Depois da restauração, conferir os dois históricos com sessões novas.

## ADR 032 · Rascunho e publicação por loja

Aceita em 22/12/2026. Uma editora precisa preparar uma nova oferta enquanto a torcida ainda compra nas condições publicadas. Uma edição privada não deve interromper a compra em outra aba. Uma publicação deve exigir nova conferência da pessoa que ainda não comprou.

O [catálogo](catalogo.md) mantém um rascunho privado por oferta e separa as revisões do painel e da vitrine. A primeira jornada cobre uma oferta já existente em cada uma das duas lojas locais. O [domínio](../api/src/marketplace/modules/commerce/domain/catalog.py) define as transições. A aplicação confere a autorização antes de recuperar recibos. O adaptador traduz conflitos específicos do banco e compara o estado gravado com o previsto antes de confirmar a transação.

O [vínculo de publicação](../api/migrations/versions/0017_catalog.py) é uma permissão comercial explícita. Também exige sessão vigente e permissão de edição na mesma loja. Conceder apenas a edição do nome da loja não concede publicação. A troca de vínculo revoga sessões. A carga local preserva revogações. As tabelas têm políticas de isolamento forçadas. A aplicação acessa o catálogo por funções com permissões restritas.

O PostgreSQL bloqueia a oferta antes do rascunho. Uma gravação do rascunho avança somente a revisão privada. A publicação e a retirada atualizam a oferta e avançam as duas revisões na mesma transação. Uma alteração direta da oferta que avance a revisão pública também invalida a prévia de publicação. A compra anterior conserva os termos que foram aceitos.

A chave identifica a decisão de uma pessoa em uma loja. Repetir exatamente o comando recupera o resultado original, mesmo depois de outras decisões. O painel consulta novamente o catálogo para exibir a revisão mais recente. Divergências na chave ou na revisão exigem nova conferência. Se houver falha, bloquear a publicação, revogar a execução das funções comerciais e recuar API e web em conjunto. Preservar a migração 0017, o histórico e os rascunhos. Corrigir os dados em uma migração posterior, se necessário.

## ADR 033 · Identidade da camisa e grade de tamanhos

Aceita em 22/12/2026. A loja pode lançar uma visitante sem interromper a venda da titular. Uma decisão de publicação identifica a loja, o SKU e a revisão daquela camisa. A grade de tamanhos é definida no cadastro. A ordenação P, M, G, GG permite reconhecer duas escolhas equivalentes mesmo se as caixas forem marcadas em outra ordem. O [domínio](../api/src/marketplace/modules/commerce/domain/catalog.py) recusa duplicatas. A compra valida o identificador da oferta, código, revisão e tamanho tanto na aplicação quanto na gravação.

A [migração 0018](../api/migrations/versions/0018_products.py) substitui a unicidade da oferta ativa por loja pela unicidade do código na loja. O rascunho é identificado pela loja e pelo identificador da oferta. A chave da operação continua única por loja e pessoa. Incluí-la na chave do produto permitiria repetir uma intenção em outra camisa. A criação concorrente disputa o código no índice único. Se duas peças diferentes disputarem a mesma operação, a transação perdedora reverte também a inserção provisória. A gravação de uma oferta existente bloqueia primeiro a oferta e depois o rascunho.

A consulta pública e a do painel ordenam pelo código em colação C. O cursor é exclusivo. A leitura de uma linha extra permite informar se há outra página sem contar a tabela. A primeira página pública acompanha o HTML da vitrine. As demais usam o cliente gerado. O painel consulta com sessão e descarta a edição ao encerrar o acesso. A lista é viva. Uma peça publicada antes do cursor atual aparece ao recomeçar a consulta.

Na prova com o PostgreSQL isolado, a API 0.12.0 gravou o rascunho antes da migração. A API 0.13.0 leu a grade completa e recuperou a mesma confirmação. Repetimos o comando pela versão anterior e novamente pela nova depois de refazer o provisionamento. O banco conservou uma só decisão na revisão 0018. As funções anteriores do catálogo continuam apontando para `ORLA-27`. Para recuar, interromper novas publicações e compras do laboratório, reverter web e API juntas e preservar a revisão 0018. A versão anterior não oferece os modelos adicionais na vitrine. Conferir a titular, os recibos e as permissões antes de reabrir. Não restaurar o índice de oferta única sobre uma loja que já publicou a segunda camisa. Uma correção do banco deve seguir por nova migração.

## ADR 034 · Agrupamento de PRs por etapa

Aceita em 22/12/2026 na v020. Esta decisão atualiza a unidade de entrega do manual. O paralelismo, os testes e as medições da [ADR 027](#adr-027--paralelismo-e-medição-da-ci) continuam valendo.

**Motivo.** Cada integração de código exige esperar pela CI do PR e, depois do squash, pela nova execução e pela conferência das imagens da main. Repetíamos essas esperas mesmo quando as alterações podiam entrar e recuar juntas. Decidimos reduzir o número de PRs ao mínimo necessário para acelerar a entrega.

**Custo aceito.** Um PR grande não é a escolha ideal para revisão. É mais difícil verificar as interações entre mudanças, localizar uma regressão e reverter uma parte isolada após o squash. Para reduzir esse risco, mantemos commits pequenos por comportamento, registramos a falha inicial e a prova de cada jornada e ensaiamos o retorno do conjunto.

**Regra.** Buscar um único PR para todo o trabalho compatível que resta de cada etapa. Reunir as camadas, o contrato, as telas, os testes, a recuperação e a documentação. Corrigir no mesmo PR. Separar apenas quando uma dependência exigir prova prévia na main, o risco exigir implantação ou retorno independente, houver uma autorização distinta ou o trabalho for alheio ao conjunto. Explicar cada divisão no PR. A saída da etapa continua condicionada às evidências da main protegida.

Medir jornadas por PR, duração da espera, novas tentativas e tempo somado dos runners em entregas comparáveis. Uma queda na quantidade de PRs, por si só, não mede a economia. Ver o [procedimento de integração](entrega.md#agrupamento-por-etapa).

## ADR 035 · Retenção de uma oferta

Aceita em 22/12/2026. A plataforma pode retirar uma oferta específica e preservar a atividade da loja. A editora mantém o rascunho e decide se a camisa voltará à venda depois que a central liberar a publicação. Compras anteriores mantêm os dados aceitos. A operadora só pode consultar a versão pública ou a última oferta retida.

A plataforma controla autorização e prova de identidade. O comércio controla a publicação e a compra. O [domínio da plataforma](../api/src/marketplace/modules/platform/domain/listings.py) delimita as decisões possíveis. A [aplicação](../api/src/marketplace/modules/platform/application/listings.py) vincula a prova à sessão, origem, operadora, geração da permissão e conteúdo exato da consulta ou decisão. Um erro depois do consumo da prova mantém esse consumo ao encerrar a transação. A central nunca recebe permissão de publicar.

Na [migração 0019](../api/migrations/versions/0019_listings.py), `listing_scope` é independente do poder de suspender lojas. Cada página exibe até 12 ofertas ordenadas pelo endereço e SKU. A sessão guarda os alvos visíveis e a geração de moderação de cada loja. O banco confere a permissão, a página, o endereço, o perfil, a oferta e a revisão ao emitir o desafio e ao gravar a decisão. Revalida o prazo após a espera pelos bloqueios. A operação produz um recibo, avança a revisão e retira a oferta da vitrine na mesma transação. O banco impede a publicação enquanto a retenção estiver ativa, inclusive pelo caminho antigo. O recibo comercial guarda a situação na hora de cada comando.

Se houver divergência, interromper decisões da central e escritas de catálogo e compra. Preservar os recibos, as retenções e a revisão 0019. Uma versão anterior não explica o bloqueio à editora. Recuar web e API em conjunto, com as escritas afetadas fechadas, conferir cada loja e corrigir o banco por uma migração posterior. Reabrir somente depois das provas de [isolamento e recuperação](catalogo.md#como-conferir-a-retenção). Não remover a proteção do banco para reabrir vendas.

## ADR 036 · Confirmação da venda direta

Aceita na entrega 03. Na [venda direta](pedidos.md), duas abas podem confirmar a mesma intenção com chaves distintas. Uma chave por operação cobre o reenvio de uma mensagem. A intenção da revisão identifica a compra entre mensagens. Ao obter o bloqueio do carrinho, a aplicação verifica se outra aba já confirmou e só devolve o mesmo pedido se a revisão, o destino e o total corresponderem. Os comandos usam `READ COMMITTED` para enxergar o resultado depois da espera.

A [vitrine](vitrine.md) carrega catálogo público por loja. O servidor guarda a intenção, a revisão, a variante e a estampa de cada linha. A revisão precisa concordar com a disponibilidade, as regras comerciais e o prazo do cupom no fechamento. [Carrinho](carrinho.md), pedido, reserva, obrigação financeira e registro do trabalho pendente participam da mesma transação. A simulação ocorre depois. O custo é coordenar os bloqueios e manter um banco transacional comum. Os adaptadores dos módulos colaboram por meio de portas em [integrations](../api/src/marketplace/integrations/orders.py).

A leitura do histórico e do detalhe combina mais de uma consulta. Usar `REPEATABLE READ` para manter reserva e pagamento no mesmo instante. A primeira prova concorrente leu uma reserva pendente com dinheiro já recebido. O teste agora suspende a leitura, confirma o recebimento em outra conexão e exige duas visões coerentes. O controle da sessão usa bloqueios compartilhados. O acesso autenticado atualiza a última atividade da sessão. Duas abas podem disputar essa escrita mesmo ao consultar. Se o PostgreSQL interromper a leitura por conflito de serialização, a aplicação inicia outra transação com nova autenticação, até três tentativas ao todo. Ao esgotá-las, devolve 409. Esse caminho não repete comandos de compra, cobrança ou ajuste. Comissão e líquido da confecção aparecem apenas no acesso comercial.

O navegador registra localmente o identificador da intenção pendente. Ao trocar a conta, apaga essa referência. A ausência de armazenamento mantém a consulta pelo histórico. O uso de uma chave nova após uma falha de rede não resolve a incerteza. A pessoa consulta o resultado antes de decidir. O [ensaio em duas abas](../web/e2e/orders.spec.ts) força a chegada tardia de uma lista vazia.

## ADR 037 · Reserva, recebimento e ajuste

Aceita na entrega 03. O estoque é reservado por variante e tamanho. Cada linha tem um identificador estável, distinto do SKU, para que a devolução de uma camisa mantenha a estampa da outra. O [cancelamento](estoque.md) reduz a quantidade e libera a peça. O abatimento altera apenas o valor. Ambos comprometem o saldo antes do envio ao simulador. Um estorno recusado preserva a dívida e o ajuste original.

A [tentativa de cobrança](financeiro.md) registra o primeiro envio ao simulador, inclusive quando a resposta se perde. Uma reserva expirada sem emissão não pode gerar recebimento. Um movimento tardio de uma cobrança que chegou a ser enviada exige conciliação. Um segundo movimento externo tem identidade própria. A conciliação por loja e dia compara movimentos individuais e a comissão, inclusive nos casos de suspensão. A integração com provedor externo continua pendente de acesso autorizado.

As migrações [0020](../api/migrations/versions/0020_carts.py), [0021](../api/migrations/versions/0021_payments.py), [0022](../api/migrations/versions/0022_checkout.py) e [0023](../api/migrations/versions/0023_stock.py) acrescentam as estruturas na ordem dos vínculos. O caminho simplificado de compra preserva os dados anteriores. A aplicação nova depende da sequência completa. Antes de recuar, fechar as escritas de venda, catálogo e suspensão, pausar o processamento afetado e preservar os registros. Recuar os serviços em conjunto, manter o esquema e corrigir por migração posterior. Uma versão antiga não sabe operar os novos compromissos. Validar a restauração isolada, a disponibilidade e o extrato antes de reabrir.

## ADR 038 · Atribuição por inscrição

Aceita na entrega 04. Uma jogadora pode comprar a titular e a reserva com o mesmo número. Outra atleta do mesmo time precisa escolher um número livre. Se a chave contivesse o SKU, duas pessoas poderiam ter a 10 em cores diferentes. Se a chave fosse da loja, uma equipe impediria a escolha da outra.

A [proposta](campanhas.md) fixa a política de exclusividade. Os [índices do elenco](elenco.md) limitam uma atribuição ativa por inscrição e, quando houver exclusividade, uma inscrição ativa por número no elenco. A troca libera a atribuição anterior e tenta a nova em uma subtransação. Uma recusa mantém o número anterior. Guardar a liberação, a data, o motivo e o responsável custa espaço e permite conferir a história. Revisitar a decisão se houver elencos simultâneos por categoria na mesma campanha.

Duas escolhas de pessoas diferentes podem progredir ao mesmo tempo. Uma resposta chegou a misturar inscrições antigas e números novos. Agora a escrita termina antes da consulta de retorno. Essa consulta usa uma única visão consistente. Uma resposta perdida admite repetição da operação com a mesma chave, corpo e campanha. O servidor valida o acesso atual e devolve a visão atual. A [prova concorrente](../api/tests/test_campaigns_postgres.py) interrompe a leitura exatamente entre a primeira escolha e a consulta de números.

## ADR 039 · Mínimo e saldo na entrega conjunta

Aceita na entrega 04. A loja conta uma unidade elegível por linha paga ainda devida. As duas camisas de uma compra podem pertencer a grupos diferentes. Um kit de goleira contribui com um conjunto e altera três contagens por tamanho. O agregado financeiro em reais não identifica essas obrigações. A [grade](../api/src/marketplace/modules/campaigns/domain/grid.py) depende de linhas e inscrições, sem depender do provedor.

A revisão da proposta identifica preços e condições. A da inscrição protege a edição individual. A da grade só avança com a mudança de peças devidas. O [teste de duas atendentes](../api/tests/test_team_flow_postgres.py) exige que o segundo cancelamento da mesma linha seja rejeitado, mesmo que haja saldo em outra. Um abatimento reduz o valor disponível, mantendo a peça. Um estorno recusado preserva a dívida e a trava financeira.

No prazo, expirar as cobranças não conciliadas ao conferir, recompor os grupos e cancelar em conjunto quando o mínimo for inviável. Reservar a devolução de cada saldo elegível, respeitando abatimentos e disputas. Esse compromisso obriga a loja a acompanhar cada pendência. A campanha só termina cancelada quando as peças e devoluções estiverem resolvidas. Reavaliar com outra versão de proposta se houver contratação explícita de entregas parciais.


## ADR 040 · O aceite pertence à prova e à grade

Aceita na entrega 05. Uma revisão 3 azul e uma revisão 3 branca podem existir ao mesmo tempo. A [decisão de arte](../api/src/marketplace/modules/artwork/domain/proofs.py) confere identidade, grupo, quantidade e revisão de cada prova contra a mesma grade. O servidor produz frente, costas e alternativa textual a partir desse conjunto. O ETag forte cobre a leitura inteira, inclusive a fase e a revisão da ordem. Se a bancada emitir a ordem entre leitura e publicação, a editora terá de conferir novamente e confirmar a suspensão.

Cada nova operação informa o ETag em `If-Match`. A chave de idempotência identifica a intenção inteira, inclusive essa etiqueta. Depois de conferir a permissão atual, um reenvio idêntico pode recuperar o recibo original. O frontend relê a situação vigente. Na aprovação por grupo, uma mudança só de patrocinador invalida o aceite daquele grupo. Na aprovação conjunta, invalida o conjunto. Alterar a grade exige novo aceite.

A sessão da mesma pessoa pode aparecer em três painéis. Cada consulta atualiza a atividade da sessão. Com `Repeatable Read`, a terceira tentativa de abertura ainda podia perder a disputa por essa linha. A [integração](../api/src/marketplace/integrations/workshop.py) usa `Read Committed` para aguardar essa atualização e, após o encerramento das adesões, protege a leitura da campanha com `FOR SHARE`. A prova, a grade e a ordem ficam estáveis contra os escritores da mesma campanha. O comando de autorização exige a trava mais forte e confere os fatos de novo.

## ADR 041 · Reserva, emissão e decisão física

Aceita na entrega 05. Uma ordem original por campanha e loja. A [coordenação](../api/src/marketplace/modules/production/application/service.py) usa a mesma transação para conferir o pagamento e a grade, reservar [material e horas](capacidade.md), registrar a ordem, seu evento e o recibo. A campanha fornece a primeira trava. As travas compartilhadas da agenda impedem que campanhas diferentes ocupem a mesma vaga. O identificador da ordem permanece durante as retomadas.

Uma emissão ou retomada guarda uma cópia da composição na linha do evento. Cada registro de bancada identifica a revisão e as peças selecionadas. Os eventos permitem reconstruir a decisão com data, custo e responsável. Essa escolha exige controlar o tamanho do histórico por campanha e rever a leitura integral da fila antes de ampliar os lotes. Para a primeira confecção, a mesma editora habilitada publica e opera a bancada. Separar essas permissões requer confirmar a divisão de responsabilidades com a loja.

Uma suspensão alcança os inícios e resultados já registrados. Conservar a origem da peça permite decidir se o corte aconteceu, se ainda serve ou se precisa ser refeito. Quando uma peça cortada perde sua linha, registrar perda e custo. Uma refação preserva o consumo anterior e liga a peça nova à anterior. O retorno de um recibo de início nunca concede uma segunda autorização. A [prova de duas estações](../api/tests/test_factory_postgres.py) usa sessões distintas.

## ADR 042 · Autorização de atendimento por ocorrência

**Problema.** Duas empresas podem se chamar Vila FC, ter a mesma titular e emitir o pedido 42. Uma delas pode sofrer um incidente enquanto a outra opera. A sessão da loja suspensa já foi revogada. Atribuir à equipe o acesso geral às contas das clientes aumentaria o alcance de uma credencial comprometida.

**Decisão.** O host central cria sua própria sessão. A fila da titular exige conta da loja de origem. A permissão da responsável inclui loja, pedido, ocorrência e sessão. Ela vence em cinco minutos ou no encerramento da sessão, o que vier antes. Cada acesso exige atribuição, motivo e confirmação de senha. Um incidente também exige o registro da conferência por canal independente. A [política de domínio](../api/src/marketplace/modules/support/domain/case.py) separa os poderes da titular e da equipe e recusa o encerramento com pendência financeira.

A [integração](../api/src/marketplace/integrations/support.py) usa a transação do atendimento até o fim do lançamento. O [banco](../api/migrations/versions/0034_case_payments.py) confere se o acesso ao mesmo pedido foi registrado naquela transação. A autorização financeira da central só vale para consulta e devolução. Repetir uma requisição exige acesso vigente e preserva o vencimento. A resposta à titular omite o motivo interno e a parcela da empresa.

**Consequências.** O número serve para localizar o pedido. A chave estável inclui a empresa. Operações repetidas devolvem a posição vigente, e dois abatimentos de mesmo valor precisam de referências diferentes. As funções financeiras já instaladas conservam assinatura, corpo e permissões, com uma condição adicional de acesso. Se a condição original divergir do esperado a migração falha. O [ensaio de homônimas](../api/tests/test_support_postgres.py) cobre essa fronteira e a revogação por incidente. A conferência humana da identidade continua externa ao software.

## ADR 043 · Separar entrega da peça, estorno e repasse

**Problema.** Uma única linha pode representar três peças. Entregar duas deixa uma obrigação física. Uma devolução parcial depois de um repasse muda quanto cabe à loja, sem desfazer a transferência registrada.

**Decisão.** A [expedição](expedicao.md) identifica cada unidade e registra os protocolos externos de despacho ou retirada. A reposição referencia a unidade anterior. A [regra de repasse](../api/src/marketplace/modules/payments/domain/payouts.py) usa a entrega, o saldo financeiro confirmado, as pendências, as contestações e os lançamentos anteriores. Comissão e parcela são calculadas sobre o total líquido em centavos. Cada confirmação tem sua própria revisão e chave de repetição.

**Consequências.** É possível identificar a peça ausente e conciliar cada diferença depois de uma devolução. O histórico anterior continua legível. A [disputa entre operadoras](../api/tests/test_settlements_postgres.py) permite que só uma confirmação da mesma revisão produza efeito. A restauração precisa abranger tanto as peças quanto os lançamentos. A conferência externa continua indispensável se a entrega física tiver ocorrido depois do último ponto recuperado.

## ADR 044 · Recuperação por jornada

**Problema.** A consulta de um pedido pode funcionar enquanto o servidor antigo ainda envia mensagens, uma conta recupera poderes revogados ou um lote volta duas vezes à bancada.

**Decisão.** A entrega 07 retoma a [ADR 015](#adr-015--primeiro-ensaio-de-recuperação). Isolar a instalação anterior por um controle externo, buscar um ponto comum entre PostgreSQL e cada revisão das artes e restaurar em ambiente auxiliar. A [operação](operacao.md) exige provas independentes de identidade, movimentação financeira, trabalho físico e expedição antes de liberar cada jornada. Conservar o bloqueio quando a evidência faltar. Recuperar a proposta ausente de uma loja por chave e conteúdo verificados, mantendo as vendas posteriores.

**Limites.** O ensaio usa relógio de negócio simulado e cópias locais descartáveis. A guarda independente, a retenção fora do servidor, a decisão humana e os custos precisam de validação antes de assumir compromisso comercial. Reabrir esta decisão se a arte passar a aceitar anexos, o provedor mudar ou houver mais de uma região.

## ADR 045 · Medidas de operação sem informação de cliente

**Problema.** A indisponibilidade do provedor pode gerar uma resposta bem formada. A fila pode parar sem haver nova chamada HTTP. Ambos exigem uma forma de distinguir recusa comercial de falha técnica.

**Decisão.** Instrumentar os adaptadores e os pontos de entrada com [OpenTelemetry](https://opentelemetry.io/docs/languages/python/instrumentation/). Restringir a saída a eventos de formato fixo. Medir os pedidos elegíveis, as recusas, o atraso vencido e as tentativas esgotadas separadamente. Um registro de integração incerta dispara o alerta mesmo se a API tiver respondido. A rotina de leitura da [fila](../api/migrations/versions/0035_queue_health.py) só entrega agregados ao despachante.

**Consequências.** Uma pessoa consegue investigar pelo identificador de rastreio sem enviar o conteúdo da compra ao monitor. É necessário proteger também os registros operacionais. A observação externa continua necessária durante uma pane que silencie a aplicação. Reavaliar ao adotar coletor remoto ou receber notificações externas.

## ADR 046 · Participação explícita no simulador de carga

**Problema.** O piloto de dez lojas devolveu conflito nas 100 tentativas de compra. A política de pagamento só reconhecia os dois endereços de demonstração.

**Decisão.** Preservar o comportamento padrão. A [revisão 0036](../api/migrations/versions/0036_payment_labs.py) permite à preparação vincular explicitamente uma loja e um dos dez endereços internos à simulação. A tabela nasce vazia, com isolamento por loja. Exigir o par exato e os controles anteriores de sessão, papel e identidade. O cliente HTTP, o despachante e o trabalhador não podem efetuar o cadastro.

**Consequências.** O [ensaio](carga.md) chega ao mesmo código de compra com dez lojas. Nada autoriza uma conta de pagamento real. Uma integração comercial exige uma decisão própria sobre credenciais, eventos, disputa de valores e evidência do provedor.

## ADR 047 · Coleções públicas entre lojas

Aceita em 23 de dezembro de 2026 no laboratório da etapa 08.

**Problema.** A busca da loja separava as ofertas corretamente. Na central, quem buscava a mesma camiseta em duas confecções encontrava o formulário de cadastro de vendedores. Ler tabelas comerciais por uma conexão privilegiada criaria outro caminho de autorização.

**Decisão.** A [consulta de coleções](../api/src/marketplace/modules/commerce/application/marketplace.py) usa a mesma oferta pública e a mesma disponibilidade da loja. A composição registra Aurora e Maré como participantes do ensaio. A central percorre apenas esses endereços, abrindo [uma transação sem sessão por loja](../api/src/marketplace/integrations/carts.py). Uma loja inativa some do resultado. Erros de banco interrompem a leitura. A resposta HTTP não pode ser armazenada. A ordenação e o cursor usam endereço e código da oferta. Um mesmo SKU em outra loja continua acessível.

**Consequências.** A página mostra no máximo doze ofertas. Cada loja tem sua própria leitura consistente. Uma venda ou suspensão concorrente pode mudar a disponibilidade entre visitas. A loja de destino relê a publicação e valida a revisão antes da compra. A quantidade de consultas cresce com o número de participantes. Para ampliar a rede, medir o custo da busca e estudar um índice público com retirada verificável antes de substituir a leitura direta. Adicionar um vendedor à central requer validar sua ativação, endereço e política de catálogo.

## ADR 048 · Dia de confirmação da devolução

Aceita em 23 de dezembro de 2026 para a conferência do simulador.

**Problema.** O primeiro aviso de um estorno pode registrar uma resposta perdida. Quando a confirmação chega depois da meia-noite UTC, a ordenação pela primeira tentativa mantém uma divergência mesmo com o valor devolvido.

**Decisão.** Na [revisão 0037](../api/migrations/versions/0037_refund_day.py), limitar as evidências ao fechamento consultado e preferir a primeira confirmação efetiva do movimento. Enquanto só houver avisos de incerteza, manter o alerta. Os avisos, os lançamentos e as permissões da função são preservados. A migração interrompe a execução se encontrar uma definição inesperada.

**Consequências.** A [regressão de virada do ano](../api/tests/test_daily_reconciliation_postgres.py) verifica o fechamento original e o seguinte por conciliação e por confirmação direta. Um reenvio não transfere a data do movimento. A volta ao binário anterior conserva a função corrigida. Reverter a função traria novamente a divergência e exigiria revisão dos fechamentos em aberto.

## ADR 049 · Relatório conferido antes da exportação

**Problema.** O relatório pode mudar entre a conferência do saldo e o pedido de arquivo. A pessoa responsável também pode perder o acesso financeiro nesse intervalo.

**Decisão.** A [consulta por período](relatorios.md) recebe datas UTC e o custo médio estimado. O servidor exige uma nova verificação da autorização, da loja e da revisão ao gerar o CSV. A [migração 0038](../api/migrations/versions/0038_reports.py) registra a operação e a referência da consulta.

**Consequências.** Um arquivo de até 31 dias sai na mesma requisição. Quem precisa de um período maior deve consultar intervalos sucessivos sem sobreposição. A margem depende do custo informado. A reconciliação financeira usa os movimentos efetivos e preserva os centavos originais.

## ADR 050 · Autorização para compor a média da loja

**Problema.** Uma avaliação de entrega pode ter sido enviada apenas para a equipe de atendimento. A compra não autoriza publicar a nota nem identificar a compradora.

**Decisão.** A [migração 0039](../api/migrations/versions/0039_ratings.py) cria uma entrada para moderação somente quando a própria titular escolhe compartilhar a nota na confirmação da avaliação. A fila exige permissão específica por loja. A ação de publicar ou reter usa a prova de presença da operadora, vinculada à loja, nota, revisão, decisão e motivo.

**Consequências.** As notas antigas continuam privadas. A [vitrine](avaliacoes.md) recebe apenas a contagem e a soma das estrelas publicadas da loja atual. A média é calculada na interface. Reter a nota retira sua contribuição. Uma tentativa de reaproveitar a confirmação exige nova prova.

## ADR 051 · Autoria de uma revisão de uniforme

**Problema.** Uma editora pode ser a capitã do próprio time. Ter os dois papéis permitia que ela aceitasse a arte que acabara de publicar.

**Decisão.** A [migração 0040](../api/migrations/versions/0040_art_authors.py) reconstrói a autoria a partir da publicação mais recente de cada grupo. Na primeira prova vale a pessoa que publicou a proposta aceita. O serviço e o banco verificam cada grupo pedido. No aceite conjunto, basta uma revisão de autoria da capitã para bloquear o conjunto. Uma profissional de criação pode [revisar e republicar](arte-web.md) com o mesmo patrocínio, sem receber acesso ao elenco, aos recibos ou à bancada.

**Consequências.** Uma decisão de aceite não transfere autoria. A leitura preserva os comprovantes antigos e deixa de tratar um aceite próprio como condição suficiente para um novo corte. O fluxo da capitã exibe o próximo passo por inscrição sem revelar a movimentação financeira das colegas. A recuperação precisa manter os diários de propostas e de artes.
