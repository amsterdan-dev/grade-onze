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
