"""
Estruturas de dados da fila: o paciente e a fila de prioridade (heap binario).

A fila e' implementada sobre um heap binario de minimo (modulo heapq), que
garante insercao e remocao em O(log n). Como a criticidade muda com o tempo
por causa do envelhecimento, a fila expoe um metodo de reordenacao que
reconstroi o heap em O(n) a cada minuto simulado.
"""

from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass, field

from regras import CORES, calcular_criticidade, sla_em_risco, sla_estourado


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
    """

    id_ticket: int
    cor: str
    bonus_legal: int = 0
    minuto_entrada: int | None = None
    criticidade: int = 0
    etapa: str = "chegada"
    minuto_saida: int | None = None   # minuto em que deixou o consultorio
    espera_final: int | None = None   # espera apurada no momento da chamada
    no_prazo: bool | None = None      # se essa espera ficou dentro do SLA

    # Desempate estavel para pacientes criados no mesmo minuto.
    _ordem: int = field(default_factory=itertools.count().__next__, repr=False)

    # ---------------------------------------------------------------- regras

    def recalcular_criticidade(
        self, minuto_atual: int, envelhecimento: bool, teto_por_faixa: bool = True
    ) -> int:
        """Atualiza e devolve a criticidade do paciente no minuto informado."""
        self.criticidade = calcular_criticidade(
            self.cor, self.bonus_legal, self.tempo_espera(minuto_atual),
            envelhecimento, teto_por_faixa,
        )
        return self.criticidade

    def tempo_espera(self, minuto_atual: int) -> int:
        """Minutos aguardando desde a entrada na fila (0 se ainda nao entrou)."""
        if self.minuto_entrada is None:
            return 0
        return max(0, minuto_atual - self.minuto_entrada)

    def estourou_sla(self, minuto_atual: int) -> bool:
        return sla_estourado(self.cor, self.tempo_espera(minuto_atual))

    def em_risco(self, minuto_atual: int) -> bool:
        return sla_em_risco(self.cor, self.tempo_espera(minuto_atual))

    @property
    def ticket(self) -> str:
        """Identificador da senha no formato usado no log de auditoria."""
        return f"T-{self.id_ticket:03d}"

    @property
    def tem_prioridade_legal(self) -> bool:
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
        return (-self.criticidade, self.minuto_entrada or 0, self.id_ticket)

    def __lt__(self, outro: "Paciente") -> bool:
        return self.chave_ordenacao() < outro.chave_ordenacao()

    def __str__(self) -> str:
        return f"{self.ticket} ({CORES[self.cor].nome})"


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
        self._heap: list[Paciente] = []

    # ------------------------------------------------------------ operacoes

    def inserir(self, paciente: Paciente) -> None:
        """Insere um paciente mantendo a propriedade de heap."""
        heapq.heappush(self._heap, paciente)

    def remover_proximo(self) -> Paciente | None:
        """Remove e devolve o paciente de maior criticidade."""
        if not self._heap:
            return None
        return heapq.heappop(self._heap)

    def consultar_proximo(self) -> Paciente | None:
        """Devolve o proximo paciente sem remove-lo da fila."""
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
        candidatos = [p for p in self._heap if p.cor in cores]
        if not candidatos:
            return None
        escolhido = min(candidatos)          # usa __lt__ do Paciente
        self._heap.remove(escolhido)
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
        for paciente in self._heap:
            paciente.recalcular_criticidade(minuto_atual, envelhecimento, teto_por_faixa)
        heapq.heapify(self._heap)

    # ------------------------------------------------------------- consultas

    def em_ordem(self) -> list[Paciente]:
        """Devolve a fila inteira na ordem de chamada, sem alterar o heap."""
        return sorted(self._heap)

    def contar_por_cor(self) -> dict[str, int]:
        """Quantidade de pacientes aguardando, por cor de triagem."""
        contagem = {cor: 0 for cor in CORES}
        for paciente in self._heap:
            contagem[paciente.cor] += 1
        return contagem

    def esta_vazia(self) -> bool:
        return not self._heap

    def __len__(self) -> int:
        return len(self._heap)

    def __iter__(self):
        return iter(self._heap)
