"""
Estruturas de dados da fila: o paciente e a fila de prioridade (heap binario).

A fila e' implementada sobre um heap binario de minimo (modulo heapq), que
garante insercao e remocao em O(log n). Como a criticidade muda com o tempo
por causa do envelhecimento, a fila expoe um metodo de reordenacao que
reconstroi o heap em O(n) a cada minuto simulado.
"""

# Permite usar anotacoes de tipo modernas (ex.: "int | None", "list[Paciente]")
# mesmo em versoes de Python que ainda nao as avaliam nativamente. Com isso,
# as anotacoes viram strings e so' sao interpretadas quando necessario.
from __future__ import annotations

import heapq        # Implementacao de heap binario de MINIMO da biblioteca padrao.
import itertools    # Usado para gerar um contador sequencial (itertools.count).
from dataclasses import dataclass, field  # Gera __init__, __repr__ e __eq__ automaticamente.

# Funcoes e constantes de regra de negocio, definidas em regras.py:
#   CORES ................ dicionario com as cores da triagem (ex.: vermelho, amarelo...)
#   calcular_criticidade . calcula a prioridade numerica de um paciente
#   sla_em_risco ......... indica se a espera esta perto de estourar o prazo
#   sla_estourado ........ indica se a espera ja ultrapassou o prazo da cor
from regras import CORES, calcular_criticidade, sla_em_risco, sla_estourado


# =============================================================================
# PACIENTE
# =============================================================================

@dataclass
class Paciente:
    """
    Um paciente dentro do fluxo da clinica.

    Atributos:
        id_ticket: numero sequencial da senha (T-001, T-002, ...).
        cor: cor atribuida na triagem; nunca muda depois.
        bonus_legal: pontos fixos de prioridade legal (0, 30 ou 50).
        minuto_entrada: minuto em que entrou na fila de espera.
        criticidade: prioridade atual, recalculada a cada minuto.
        etapa: chegada | triagem | espera | atendimento | saida.
        minuto_saida: minuto em que terminou a consulta (None enquanto esta na clinica).
        espera_final: tempo de espera registrado no momento em que foi chamado.
        no_prazo: True se essa espera ficou dentro do SLA da cor, False se nao.
    """

    # --- Identificacao e classificacao (definidas na chegada/triagem) ---
    id_ticket: int                    # Numero da senha; tambem serve de desempate final.
    cor: str                          # Chave da cor de risco (deve existir em CORES).
    bonus_legal: int = 0              # Prioridade legal (idosos, gestantes etc.): 0, 30 ou 50.

    # --- Estado dentro do fluxo (mudam ao longo da simulacao) ---
    minuto_entrada: int | None = None # None = ainda nao entrou na fila de espera.
    criticidade: int = 0              # Valor usado para ordenar a fila; maior = mais urgente.
    etapa: str = "chegada"            # Em que ponto do atendimento o paciente esta.

    # --- Dados de saida, preenchidos no fim do atendimento (para relatorios) ---
    minuto_saida: int | None = None   # minuto em que deixou o consultorio
    espera_final: int | None = None   # espera apurada no momento da chamada
    no_prazo: bool | None = None      # se essa espera ficou dentro do SLA

    # Desempate estavel para pacientes criados no mesmo minuto.
    # field(default_factory=...) chama a funcao a cada novo Paciente criado.
    # Como o contador (itertools.count()) e' criado UMA unica vez, quando a
    # classe e' definida, todos os pacientes compartilham a mesma sequencia:
    # o primeiro recebe 0, o segundo 1, e assim por diante.
    # repr=False esconde esse campo interno ao imprimir o objeto.
    _ordem: int = field(default_factory=itertools.count().__next__, repr=False)

    # ---------------------------------------------------------------- regras

    def recalcular_criticidade(
        self, minuto_atual: int, envelhecimento: bool, teto_por_faixa: bool = True
    ) -> int:
        """Atualiza e devolve a criticidade do paciente no minuto informado."""
        # A criticidade depende da cor, do bonus legal e de quanto tempo o
        # paciente ja esperou (se o envelhecimento estiver ligado, a prioridade
        # sobe com a espera). "teto_por_faixa" limita esse crescimento para que
        # um paciente de cor menos grave nao ultrapasse a faixa de cima.
        # O calculo em si fica em regras.py; aqui so' guardamos o resultado.
        self.criticidade = calcular_criticidade(
            self.cor, self.bonus_legal, self.tempo_espera(minuto_atual),
            envelhecimento, teto_por_faixa,
        )
        return self.criticidade

    def tempo_espera(self, minuto_atual: int) -> int:
        """Minutos aguardando desde a entrada na fila (0 se ainda nao entrou)."""
        # Se o paciente ainda nao entrou na fila, nao ha espera a contar.
        if self.minuto_entrada is None:
            return 0
        # max(0, ...) evita valores negativos caso minuto_atual seja
        # anterior ao minuto de entrada (protecao contra uso incorreto).
        return max(0, minuto_atual - self.minuto_entrada)

    def estourou_sla(self, minuto_atual: int) -> bool:
        """True se a espera atual ja passou do prazo maximo da cor do paciente."""
        return sla_estourado(self.cor, self.tempo_espera(minuto_atual))

    def em_risco(self, minuto_atual: int) -> bool:
        """True se a espera esta se aproximando do prazo maximo (alerta preventivo)."""
        return sla_em_risco(self.cor, self.tempo_espera(minuto_atual))

    @property
    def ticket(self) -> str:
        """Identificador da senha no formato usado no log de auditoria."""
        # :03d formata o numero com 3 digitos, completando com zeros: 7 -> "007".
        return f"T-{self.id_ticket:03d}"

    @property
    def tem_prioridade_legal(self) -> bool:
        """True se o paciente tem algum direito legal de prioridade."""
        return self.bonus_legal > 0

    # ------------------------------------------------------------ ordenacao

    def chave_ordenacao(self) -> tuple[int, int, int]:
        """
        Chave de comparacao do heap.

        A criticidade entra negada porque heapq e' um heap de MINIMO: negar
        o valor faz o paciente mais critico ficar no topo. Os desempates
        seguem, nesta ordem, a ordem de chegada na fila e o numero da senha,
        o que torna a fila estavel e auditavel.
        """
        # Tuplas sao comparadas elemento a elemento, da esquerda para a direita:
        #   1o) -criticidade   -> maior criticidade vira o menor numero (vem antes)
        #   2o) minuto_entrada -> em empate, quem entrou primeiro vem antes
        #                         ("or 0" trata o caso None como minuto 0)
        #   3o) id_ticket      -> em novo empate, a senha menor vem antes
        return (-self.criticidade, self.minuto_entrada or 0, self.id_ticket)

    def __lt__(self, outro: "Paciente") -> bool:
        # Operador "<". O heapq, o sorted() e o min() usam esse metodo para
        # decidir qual paciente vem primeiro. Basta comparar as chaves.
        return self.chave_ordenacao() < outro.chave_ordenacao()

    def __str__(self) -> str:
        # Representacao legivel usada em logs e telas, ex.: "T-007 (Vermelho)".
        return f"{self.ticket} ({CORES[self.cor].nome})"


# =============================================================================
# FILA DE PRIORIDADE
# =============================================================================

class FilaPrioridade:
    """
    Fila de prioridade de pacientes, sobre um heap binario.

    Complexidade das operacoes:
        inserir ................. O(log n)
        remover_proximo ......... O(log n)
        consultar_proximo ....... O(1)
        envelhecer .............. O(n)   (recalculo + heapify)
        em_ordem ................ O(n log n)
    """

    def __init__(self) -> None:
        # O heap e' uma lista comum que o modulo heapq mantem organizada:
        # o elemento _heap[0] e' sempre o "menor" segundo __lt__, ou seja,
        # o paciente mais prioritario. O restante NAO esta totalmente ordenado.
        self._heap: list[Paciente] = []

    # ------------------------------------------------------------ operacoes

    def inserir(self, paciente: Paciente) -> None:
        """Insere um paciente mantendo a propriedade de heap."""
        # heappush adiciona no fim da lista e "sobe" o elemento ate a posicao
        # correta, trocando com o pai enquanto for mais prioritario.
        heapq.heappush(self._heap, paciente)

    def remover_proximo(self) -> Paciente | None:
        """Remove e devolve o paciente de maior criticidade."""
        # Fila vazia: nao ha ninguem para chamar.
        if not self._heap:
            return None
        # heappop retira o topo e reorganiza o heap para o proximo assumir.
        return heapq.heappop(self._heap)

    def consultar_proximo(self) -> Paciente | None:
        """Devolve o proximo paciente sem remove-lo da fila."""
        # O topo do heap esta sempre na posicao 0, por isso a consulta e' O(1).
        return self._heap[0] if self._heap else None

    def remover_proximo_entre(self, cores: frozenset[str]) -> Paciente | None:
        """
        Remove o paciente de maior criticidade DENTRE as cores informadas.

        Usado pelos consultorios reservados para emergencia, que so' podem
        chamar determinadas classificacoes de risco. Como o alvo nao e'
        necessariamente o topo do heap, a busca percorre a estrutura inteira
        e a reconstroi depois da remocao: O(n). E' aceitavel porque o numero
        de salas reservadas e' pequeno e a operacao ocorre no maximo uma vez
        por sala a cada minuto.
        """
        # 1) Filtra apenas os pacientes cujas cores a sala pode atender.
        candidatos = [p for p in self._heap if p.cor in cores]
        if not candidatos:
            return None
        # 2) Entre os candidatos, pega o mais prioritario (o "menor" pelo __lt__).
        escolhido = min(candidatos)          # usa __lt__ do Paciente
        # 3) Tira o escolhido da lista. Isso pode quebrar a propriedade de heap,
        #    porque o elemento pode estar em qualquer posicao...
        self._heap.remove(escolhido)
        # 4) ...entao o heap e' reconstruido do zero.
        heapq.heapify(self._heap)
        return escolhido

    def envelhecer(
        self, minuto_atual: int, envelhecimento: bool, teto_por_faixa: bool = True
    ) -> None:
        """
        Recalcula a criticidade de todos e reconstroi o heap.

        E' necessario porque a prioridade muda com o tempo: um heap so'
        mantem a sua propriedade se as chaves nao mudarem "pelas costas".
        Reconstruir custa O(n), mais barato que remover e reinserir todos
        os elementos, que custaria O(n log n).
        """
        # 1) Atualiza a criticidade de cada paciente conforme o tempo ja esperado.
        for paciente in self._heap:
            paciente.recalcular_criticidade(minuto_atual, envelhecimento, teto_por_faixa)
        # 2) Como as chaves mudaram, a ordem interna pode estar invalida:
        #    heapify reorganiza a lista inteira de uma vez.
        heapq.heapify(self._heap)

    # ------------------------------------------------------------- consultas

    def em_ordem(self) -> list[Paciente]:
        """Devolve a fila inteira na ordem de chamada, sem alterar o heap."""
        # sorted() cria uma NOVA lista ordenada (usando __lt__); o heap
        # original fica intacto. Util para exibir a fila em um painel.
        return sorted(self._heap)

    def contar_por_cor(self) -> dict[str, int]:
        """Quantidade de pacientes aguardando, por cor de triagem."""
        # Comeca com zero para todas as cores, para que cores sem pacientes
        # tambem aparecam no resultado.
        contagem = {cor: 0 for cor in CORES}
        for paciente in self._heap:
            contagem[paciente.cor] += 1
        return contagem

    def esta_vazia(self) -> bool:
        """True se nao ha nenhum paciente aguardando."""
        return not self._heap

    def __len__(self) -> int:
        # Permite usar len(fila) para saber quantos pacientes estao esperando.
        return len(self._heap)

    def __iter__(self):
        # Permite usar "for p in fila". Atencao: percorre na ordem INTERNA
        # do heap, que nao e' a ordem de chamada. Para a ordem correta,
        # use em_ordem().
        return iter(self._heap)
