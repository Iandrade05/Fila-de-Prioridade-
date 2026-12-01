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

Organização dos arquivos
.
├── app.py                      interface Streamlit
├── regras.py                   cores, pesos, SLAs e cálculo de criticidade
├── fila.py                     Paciente e FilaPrioridade
├── simulador.py                motor da simulação e auditoria
├── db.py                       persistência em PostgreSQL (opcional)
├── experimento.py
├── experimento_capacidade.py
├── experimento_legal.py
├── schema.sql                  tabelas, índices e view
├── logs.sql                    log de auditoria
├── consultas.sql               consultas de análise
├── requirements.txt
├── .gitignore
├── .streamlit/config.toml      tema da interface
└── docs/
Os três experimento_*.py são os testes controlados descritos na seção anterior. O logs.sql versionado aqui é só um exemplo do formato: na entrega ele é substituído pelo arquivo que o próprio simulador exporta.

Dentro de docs/ ficam o relatório técnico, com o problema, as regras de negócio, a justificativa do algoritmo e os resultados dos experimentos; o dicionário de classes e métodos, que detalha cada atributo, cada método e a complexidade de cada operação da fila; e o diagrama de classes UML, com os modificadores de acesso e os relacionamentos entre as onze classes.

Se algo der errado
ModuleNotFoundError: streamlit — o ambiente virtual não está ativo, ou as dependências não foram instaladas. Confira se a linha do terminal começa com (.venv) e rode pip install -r requirements.txt.

A página abre em branco. Normalmente é o servidor rodando em outra pasta. Confira com cd (sem argumentos no Windows) se você está em Sergio A3 final.

Mudei o código e a tela não mudou. O Streamlit recarrega o app.py sozinho, mas não os módulos que ele importa. Se você mexeu em fila.py, regras.py, simulador.py ou db.py, pare o servidor com Ctrl + C e suba de novo.

ConnectionResetError: [WinError 10054] no terminal. É o navegador fechando a conexão, normalmente porque a aba foi fechada ou recarregada. A simulação não é afetada e dá para ignorar.

O Streamlit subiu na porta 8502. Já tem um servidor ocupando a 8501. Feche a janela do terminal antigo e rode de novo.

Equipe
André Assis, Enzo Couto, Elvis Júnior, Ian Andrade, Igor Ichikawa
André Assis · Enzo Couto · Elvis Júnior · Ian Andrade · Igor Ichikawa

Projeto desenvolvido para a avaliação A3 de Algoritmos & Programação Orientada a Objetos — [__ instituição], [__ semestre].
