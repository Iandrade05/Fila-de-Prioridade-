# Fila-de-Prioridade-
Fila de Prioridade — Clínica de Ortopedia
Simulador de fila de prioridade hospitalar com protocolo de Manchester, envelhecimento temporal contra inanição (starvation), medição de SLA por classificação de risco e log de auditoria em SQL.

Projeto A3 — Algoritmos & Programação Orientada a Objetos. Stack: Python + Streamlit.

O que o sistema faz
Pacientes chegam à clínica, são classificados por risco na triagem, aguardam em uma fila de prioridade e são chamados aos consultórios. A fila não é por ordem de chegada: é ordenada por criticidade, calculada como

criticidade = peso da cor + bônus de prioridade legal + minutos de espera
O terceiro termo é o mecanismo de justiça. Sem ele, pacientes de baixa gravidade nunca são chamados enquanto casos mais graves continuarem chegando. O simulador permite ligar e desligar esse mecanismo e observar a diferença ao vivo.

Requisitos
Python 3.10 ou superior (o código usa a sintaxe int | None)
PostgreSQL — opcional, apenas para gravar os logs em banco
Instalação
1. Clone o repositório e entre na pasta

git clone [__ URL do repositório]
cd [__ nome da pasta]
2. Crie e ative um ambiente virtual

Windows (Prompt de Comando):

python -m venv .venv
.venv\Scripts\activate
Linux / macOS:

python3 -m venv .venv
source .venv/bin/activate
Com o ambiente ativo, a linha do terminal começa com (.venv).

3. Instale as dependências

pip install -r requirements.txt
Execução
streamlit run app.py
O navegador abre automaticamente em http://localhost:8501. Para encerrar, pressione Ctrl + C no terminal.

Como usar
Todos os controles ficam na barra lateral.

Controle	O que faz
Cenário	Carrega um conjunto pronto de parâmetros: Dia calmo, Horário de pico ou Teste de inanição
Chegadas por hora	Ajusta a taxa de chegada de cada cor; o botão +1 insere um paciente imediatamente
Consultórios	Número de salas em operação
Reservados para emergência	Salas que só chamam pacientes vermelhos
Envelhecimento	Liga e desliga o bônus de espera — é o interruptor da demonstração de inanição
Rodar / Pausar	Simulação contínua
Avançar	Executa um número fixo de minutos de uma vez
Velocidade	De 0,5× a 4×
Lendo a tela
A tela principal mostra o percurso do paciente em cinco etapas: chegada, triagem, sala de espera, consultórios e saída.

Cada paciente é uma ficha circular:

Elemento	Significado
Círculo cinza	Ainda não passou pela triagem
Cor do círculo	Classificação dada na triagem — nunca muda
Anel externo colorido	A prioridade subiu de faixa pelo tempo de espera
Anel vermelho	SLA estourado
Ponto escuro no canto	Paciente com prioridade legal
Passe o mouse sobre uma ficha para ver senha, cor, criticidade e tempo de espera.

Demonstrando a inanição
O roteiro que evidencia o problema e a solução:

Selecione o cenário Teste de inanição
Deixe o Envelhecimento ligado e clique em Rodar
Avance 2 ou 3 horas simuladas e observe a tabela de SLA: todas as cores têm atendimentos
Desligue o Envelhecimento e clique em Reiniciar
Avance o mesmo tempo. As linhas de verde e azul ficam zeradas — esses pacientes estão na fila e nunca são chamados
Gerando o arquivo de auditoria
O botão Baixar logs .sql, ao lado do log de auditoria, gera um arquivo executável com todos os eventos da simulação:

logs_simulacao.sql
Cada movimento da fila vira uma linha:

ENTRADA — o paciente entra na sala de espera após a triagem
SAIDA — o paciente é chamado ao consultório e o SLA é apurado
Para carregar no banco:

psql -U postgres -d clinica -f schema.sql    # cria as tabelas (uma vez)
psql -U postgres -d clinica -f logs.sql      # carrega os eventos
psql -U postgres -d clinica -f consultas.sql # analisa os resultados
Gravando direto no banco (opcional)
Na barra lateral, abra Banco de dados (PostgreSQL), informe host, porta, banco, usuário e senha, e clique em Conectar. A partir daí cada evento também é gravado em log_fila enquanto a simulação roda.

Sem conexão o simulador funciona igual — os INSERTs ficam apenas na tela e no arquivo exportado.

Experimentos reproduzíveis
Dois scripts rodam experimentos controlados com semente aleatória fixa, de modo que os resultados do relatório podem ser conferidos por qualquer pessoa:

python experimento.py             # efeito do envelhecimento sobre a inanição
python experimento_capacidade.py  # efeito da capacidade sobre o SLA
Ambos imprimem tabelas prontas em Markdown.

Estrutura do projeto
.
├── app.py                      Interface Streamlit
├── regras.py                   Cores, pesos, SLAs e cálculo de criticidade
├── fila.py                     Paciente e FilaPrioridade (heap binário)
├── simulador.py                Motor da simulação e auditoria
├── db.py                       Persistência opcional em PostgreSQL
├── experimento.py              Experimento 1 — envelhecimento
├── experimento_capacidade.py   Experimento 2 — capacidade
├── schema.sql                  Tabelas, índices e view
├── logs.sql                    Log de auditoria (substituído pelo export)
├── consultas.sql               Consultas de análise
├── requirements.txt            Dependências
├── .streamlit/config.toml      Tema da interface
└── docs/
    ├── relatorio_tecnico.md    Relatório técnico
    ├── dicionario.md           Dicionário de classes e métodos
    └── diagrama_classes.png    Diagrama de classes UML
Documentação
Documento	Conteúdo
docs/relatorio_tecnico.md	Problema, regras de negócio, justificativa do algoritmo, experimentos e limitações
docs/dicionario.md	Todas as classes, métodos, estruturas de dados e complexidades
docs/diagrama_classes.png	Diagrama UML com atributos, métodos, modificadores de acesso e relacionamentos
Resolução de problemas
Sintoma	Causa provável
ModuleNotFoundError: streamlit	O ambiente virtual não está ativo, ou faltou pip install -r requirements.txt
Página em branco	O app.py não foi salvo, ou o servidor está rodando em outra pasta
A tela não reflete mudanças no código	Mudanças em fila.py, regras.py, simulador.py ou db.py exigem reiniciar o servidor (Ctrl + C e streamlit run app.py)
ConnectionResetError: [WinError 10054]	O navegador fechou a conexão. Inofensivo — não afeta a simulação
O Streamlit sobe na porta 8502	Já existe um servidor rodando na 8501. Encerre o anterior
Equipe
André Assis, Enzo Couto, Elvis Júnior, Ian Andrade, Igor Ichikawa

Projeto desenvolvido para a avaliação A3 de Algoritmos & Programação Orientada a Objetos — UNIFACS.
