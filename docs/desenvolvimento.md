# Ambiente de desenvolvimento

O primeiro clone precisa de Git, Docker para contêineres Linux, BuildKit e `docker compose`. O lançador Windows usa o shell do Git for Windows. Na primeira execução é preciso baixar as imagens, os pacotes Python e os pacotes npm. A referência verificada é Linux x86-64, Engine 29.10.2 e Compose 5.8.1.

```sh
git clone https://github.com/caranguejo-mg/grade-onze.git
cd grade-onze
./dev doctor
./dev up
./dev check
./dev down
```

No Windows, troque `./dev` por `.\dev.cmd`. O atalho Windows ainda precisa de ensaio nativo. O sistema não depende de runtimes do projeto na máquina.

| Ação | Efeito |
| --- | --- |
| `./dev review` | Simula a [decisão sobre uma loja](ativacao.md) já confirmada usando o papel de análise criado por `./dev up` |
| `./dev doctor` | Verifica acesso ao Engine e Compose, arquivo de configuração, arquitetura, espaço e serviços ativos |
| `./dev up` | Prepara `.env` privado no primeiro uso, constrói dependências, aguarda o banco e o servidor local e imprime o endereço |
| `./dev signals` | Lê os [sinais de operação](operacao.md) dos dois minutos anteriores, após `./dev up`. Sai com erro se houver alerta |
| `./dev probe` | Consulta de fora dos processos a prontidão da API e a página inicial de cada vitrine local |
| `./dev fence-test` | [Impede o retorno da máquina anterior](isolamento.md) em redes internas efêmeras. Pode exigir duas faixas livres |
| `./dev rollback-test` | [Reverte depois da primeira compra](reversao.md). Exige o histórico do Git da entrega 02 em diante |
| `./dev restore-test` | Banco descartável, bloqueio de migração, integração, WAL, acessos, [conferência física](recuperacao-fisica.md) e reparo seletivo |
| `./dev load pilot` ou `./dev load` | Executa respectivamente o piloto técnico de 45 segundos ou o [ensaio de 30 minutos](carga.md), sem usar as lojas locais |
| `./dev versions` | Mostra as versões efetivas de Python, FastAPI, Ruff, Node, Vite+ e clsx |
| `./dev fmt` | Formata fontes com Ruff e Vite+. Revise o diff |
| `./dev lint` | Verifica formato, lint, tipos e imports |
| `./dev arch` | Executa as regras sobre as fontes e tenta violá-las em pacotes descartáveis |
| `./dev test` | Roda pytest e Vitest. Selecione `api` ou `web` para uma área |
| `./dev check` | Executa a qualidade, os testes rápidos, as três contraprovas do Vite+ e o detector visual da fundação |
| `./dev down` | Para a composição sem apagar o banco |

## Diagnóstico

Abra [a vitrine](http://aurora.localhost:5173/). Se a porta estiver ocupada, defina `WEB_PORT=5174` no `.env` local. Se o navegador não resolver `aurora.localhost` e `mare.localhost`, associe ambos a `127.0.0.1` no resolvedor local. O PostgreSQL fica na rede Docker.

Se o Docker informar `all predefined address pools have been fully subnetted`, verifique as redes locais e da VPN. Defina `DEV_SUBNET` no shell com uma faixa privada livre, por exemplo `export DEV_SUBNET=10.253.114.0/28` se disponível. Mantenha essa mesma configuração ao subir e parar o projeto. A composição opcional usa a faixa indicada. Preservar as redes de outros projetos.

Depois de `./dev up`, use `./dev probe`. O teste de saúde do contêiner web consulta o cliente do Vite. A sonda abre as duas vitrines, com limite de cinco segundos por consulta. Se a API responder e as lojas falharem, registre o resultado, confira os serviços e repita a sonda sem recriar os dados. Uma falha persistente impede avançar. Consulte [os sinais de operação](operacao.md) e investigue o servidor web e sua comunicação com a API.

O ensaio `./dev restore-test` usa uma rede para os testes e cria mais duas durante a [prova de isolamento](isolamento.md). Se faltar espaço nas redes automáticas, confira as faixas do Docker, da máquina e da VPN. Escolha três faixas privadas livres e distintas entre si e da rede de desenvolvimento. Por exemplo, se as três faixas abaixo estiverem livres, execute na raiz do clone de ensaio.

```sh
TEST_SUBNET=10.253.119.176/28 \
FENCE_LIVE_SUBNET=10.253.120.16/28 \
FENCE_HELD_SUBNET=10.253.120.32/28 \
./dev restore-test
```

Se a criação da cópia-base falhar por falta de leitura de `/opt/grade-recovery/archive.sh`, confira as permissões de `scripts/recovery` no clone. O PostgreSQL lê esse diretório num volume somente leitura. Um clone criado com `umask 077` pode impedir a leitura pelo usuário do contêiner. Use em uma cópia nova as permissões usuais do Git para esses scripts públicos. Mantenha `.env`, arquivos locais e credenciais privados. Não execute o banco como root.

Com um clone persistente, guarde o `.env` local junto do ambiente. Regenerar a senha não muda um banco inicializado. Evite compartilhar a saída expandida de Compose ou dados de sessão. Dados de demonstração ficam fora de produção.

A partir de `0002_tasks`, `./dev up` acrescenta ao `.env` as credenciais locais ausentes de despacho e execução, provisiona os papéis antes da migração e inicia o trabalhador. A API mantém sua conexão separada. Ao editar o trabalhador, repita `./dev up` para reconstruir a imagem. Veja [como verificar a fila e retomar uma implantação](tarefas.md).

## Ensaio T10

Na entrega 03, use `sh scripts/t10.sh` na raiz de um clone confiável. O [script](../scripts/t10.sh) usa o commit local em `HEAD` e ignora edições pendentes. Reserva um diretório em `/tmp` com espaço no nome, clona sem vínculos físicos com o original e cria duas branches locais de ensaio. Usa um projeto Compose exclusivo, um novo `.env` e portas dinâmicas em `127.0.0.1`. Se as faixas automáticas estiverem esgotadas, informe em `T10_SUBNET` uma faixa livre para esse ensaio. A revisão B precisa de acesso aos registros de pacotes para gerar os lockfiles e reconstruir as imagens.

Na primeira passagem por A, a [prova por HTTP](../scripts/t10_order.py) edita Aurora para Orla Onze, compra uma camisa e simula o pagamento. Em A → B → A, `./dev up` reutiliza o PostgreSQL. O script compara os manifestos e os lockfiles com as versões instaladas nos serviços em execução. Também confere o contrato servido, executa `./dev contract-check` e verifica a versão no cliente Orval. A primeira passagem também chama `./dev reconcile` para a venda da Aurora e para um dia sem movimentos da Maré. A versão do contrato ganha o sufixo `-t10` apenas em B. O resumo do nome, revisão, ETag e recibo inteiro precisa permanecer idêntico, com pagamento confirmado e estoque comprometido. Não há cotação, cobrança ou envio real.

Ao sair, o script encerra somente o projeto de ensaio e remove o clone temporário. Se a limpeza pelo Compose falhar, preserve o diretório e confira o identificador exibido antes de intervir. A compilação pode manter camadas no cache do Docker. O ensaio é local e sob demanda.

### Roteiro manual da fundação

Em um clone descartável com espaço no caminho, criar duas branches de ensaio a partir da mesma base. Na segunda, variar Ruff de 0.17.8 para 0.17.7 e clsx de 2.1.1 para 2.1.0. Para reproduzir, editar a versão de Ruff no manifesto e gerar os dois lockfiles usando as imagens de desenvolvimento já construídas na primeira branch.

```sh
docker compose -f compose.yaml -f compose.dev.yaml run --rm --no-deps api uv lock
docker compose -f compose.yaml -f compose.dev.yaml run --rm --no-deps web npm install --package-lock-only --ignore-scripts --save-exact clsx@2.1.0
```

Registrar os manifestos e lockfiles apenas na branch de ensaio. Alternar A → B → A com `git switch` e `./dev up`. Conferir a saída das versões e consultar também o pacote no servidor em execução. Usar uma tabela de prova somente no banco descartável.

```sh
docker compose -f compose.yaml -f compose.dev.yaml exec -T web node -p 'require("./node_modules/clsx/package.json").version'
docker compose -f compose.yaml -f compose.dev.yaml exec -T db psql -U setup -d grade -c 'SELECT n FROM probe'
```

Em 01.2 a tabela foi criada na primeira passagem com `CREATE TABLE probe(n int primary key)` e `INSERT INTO probe VALUES (7)`. A consulta retornou 7 em todas as trocas. Para repetir com a loja, altere o nome na Aurora. Na revisão B mude também a versão da API e registre os arquivos de `./dev contract`. A cada troca confirme o nome, a revisão da loja e `./dev contract-check`. O nome deve sobreviver à carga idempotente, e o contrato e o TypeScript devem corresponder à branch ativa.

## API e dados de exemplo

`./dev up` também provisiona os papéis locais, aplica o Alembic e preserva as lojas existentes na carga de demonstração. Confira [Aurora](http://aurora.localhost:5173/api/storefront) e [Maré](http://mare.localhost:5173/api/storefront). Para a conta fictícia `lia@example.test`, a senha é gerada no primeiro uso em `DEMO_PASSWORD` no arquivo local ignorado pelo Git. Não copie esse arquivo para o repositório, para relatórios ou para produção. [Fluxo de edição](lojas.md).

| Ação | Efeito |
| --- | --- |
| `./dev migrate` | Aplica as migrações e a carga local idempotente |
| `./dev contract` | Exporta `contracts/openapi.json` a partir da API e regenera o cliente Orval. O gerador limpa o diretório de saída. Revise o diff nos dois destinos |
| `./dev contract-check` | Compara o contrato da API e regenera o cliente em pasta temporária para detectar divergências |
| `./dev integration` | Cria um projeto Compose único, migra, carrega dados próprios e testa API e banco |
| `./dev restore-test` | Executa a integração, verifica a cópia-base e repete WAL até o ponto escolhido no auxiliar |

`./dev check` passou a incluir a conferência de contrato e a integração. O banco de teste usa memória e nenhuma porta da máquina. Em estações com faixas automáticas esgotadas, use `TEST_SUBNET` com uma faixa livre diferente de `DEV_SUBNET`. O script encerra somente os recursos com o nome aleatório da execução.

## Central de vendedores

`./dev up` também mostra o endereço do [cadastro de vendedor](http://central.localhost:5173/). Se a porta for diferente, use a que o comando indicar. No Compose de desenvolvimento, API e web usam `MARKETPLACE_HOST=central.localhost`. O [roteiro da central](vendedores.md) usa e-mail fictício e mostra como repetir uma tentativa cujo retorno foi interrompido. A base de teste é descartada a cada execução.

## Caixa de e-mail local

Ao executar `./dev up`, abra o endereço indicado em **E-mail de teste** no mesmo computador. O Compose escolhe uma porta livre em `127.0.0.1` para a interface do [Mailpit](https://mailpit.axllent.org/docs/install/docker/). Para escolher uma porta fixa, defina `MAIL_PORT` no ambiente antes de subir. A porta SMTP 1025 fica interna. O serviço de teste usa armazenamento temporário e [limites de idade e quantidade](https://mailpit.axllent.org/docs/configuration/runtime-options/) de uma hora e 40 mensagens. O código de confirmação de contato expira em 15 minutos mesmo se a mensagem ainda estiver visível. `./dev down` descarta a caixa e preserva o volume PostgreSQL.

Use uma estação de desenvolvimento confiável e apenas e-mails fictícios, como `camisas@example.test`. A caixa local é compartilhada por quem tiver acesso à porta da máquina. Não habilite encaminhamento externo. O adaptador de teste só é montado em desenvolvimento ou teste com a central local. A composição de produção exclui o Mailpit e deixa a emissão desativada. A CI também usa o simulador, sem publicar portas. [Como confirmar o contato](vendedores.md#confirmar-o-contato) e [recuperar a senha de uma conta convidada](recuperacao.md).

## Operação local da loja

Depois da atualização, execute `./dev up` para preparar o papel de análise no banco existente. A senha é gerada no arquivo local ignorado. O [roteiro de aprovação](ativacao.md) usa `./dev review` em um contêiner temporário sem porta publicada. Para ensaiar outro subdomínio local, inclua o nome completo na lista `STORE_HOSTS` separada por vírgulas sem espaços, preserve os endereços já atendidos e suba os serviços novamente. A primeira execução do comando não habilita uma conta para a titular.

Depois do parecer de aprovação, `./dev invite` envia ou revoga o [convite da titular](ativacao.md#convite-da-titular) em um contêiner temporário. O código desse convite vale por 30 minutos. Use apenas a caixa fictícia local. A conta fica inativa até o [primeiro acesso](ativacao.md#primeiro-acesso). Depois do aceite, entre no painel para consultar a loja.

Com a titular ativa, `./dev team-invite` e `dev.cmd team-invite` emitem ou revogam um [convite de equipe](ativacao.md#convite-de-equipe). O simulador pede um endereço fictício com domínio `.test`. Os comandos usam o serviço temporário de análise. O contrato HTTP só permite aceitar o convite, sem atribuir funções de administração.

Para simular as decisões sobre integrantes que já aceitaram o convite, use `./dev team` ou `dev.cmd team`. O [roteiro de equipe](equipe.md) descreve a confirmação e a consulta de uma decisão quando a resposta se perde. Após a atualização do clone, execute `./dev up` para aplicar a migração 0011 e habilitar as funções exclusivas do simulador.
