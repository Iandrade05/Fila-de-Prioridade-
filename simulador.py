"""
Motor de simulacao da clinica: consultorios, relogio, estatisticas e auditoria.

A classe Clinica avanca a simulacao minuto a minuto. Cada chamada a
avancar_minuto() executa, nesta ordem:

    1. quem estava na triagem entra na fila de espera   -> evento ENTRADA
    2. quem estava chegando passa para a triagem
    3. novos pacientes chegam, conforme as taxas por hora
    4. consultorios ocupados descontam um minuto e liberam quem terminou
    5. a fila envelhece (recalculo de criticidade + heapify)
    6. consultorios livres chamam os proximos da fila        -> evento SAIDA
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from fila import FilaPrioridade, Paciente
from regras import (
    CORES,
    ORDEM_CORES,
    formatar_hora,
    sortear_bonus_legal,
)


@dataclass
class Consultorio:
    """Um consultorio da clinica, ocupado por no maximo um paciente."""

    numero: int
    paciente: Paciente | None = None
    minutos_restantes: int = 0
    fechando: bool = False
    reservado: bool = False   # so' atende as cores de emergencia

    @property
    def livre(self) -> bool:
        return self.paciente is None

    @property
    def disponivel(self) -> bool:
        """Livre e nao marcado para fechar."""
        return self.livre and not self.fechando


@dataclass
class EstatisticaCor:
    """Acumuladores de SLA de uma cor."""

    atendidos: int = 0
    no_prazo: int = 0
    soma_espera: int = 0
    espera_maxima: int = 0

    def registrar(self, espera: int, no_prazo: bool) -> None:
        self.atendidos += 1
        self.no_prazo += int(no_prazo)
        self.soma_espera += espera
        self.espera_maxima = max(self.espera_maxima, espera)

    @property
    def espera_media(self) -> float | None:
        if not self.atendidos:
            return None
        return self.soma_espera / self.atendidos

    @property
    def percentual_no_prazo(self) -> float | None:
        if not self.atendidos:
            return None
        return 100 * self.no_prazo / self.atendidos


@dataclass
class EventoLog:
    """Uma linha do log de auditoria, pronta para virar INSERT."""

    minuto: int
    ticket: str
    evento: str                 # ENTRADA | SAIDA
    cor: str                    # rotulo SQL da cor
    criticidade: int
    espera_min: int | None
    sla_min: int
    no_prazo: bool | None

    def para_sql(self) -> str:
        """Monta o INSERT correspondente ao evento (usado na interface)."""
        espera = "NULL" if self.espera_min is None else str(self.espera_min)
        prazo = "NULL" if self.no_prazo is None else ("TRUE" if self.no_prazo else "FALSE")
        return (
            "INSERT INTO log_fila (ticket_id, evento, cor, criticidade, "
            "espera_min, sla_min, no_prazo) VALUES "
            f"('{self.ticket}', '{self.evento}', '{self.cor}', {self.criticidade}, "
            f"{espera}, {self.sla_min}, {prazo});"
        )

    @property
    def hora(self) -> str:
        return formatar_hora(self.minuto)


class Clinica:
    """
    Estado completo da simulacao.

    Parametros:
        taxas_por_hora: chegadas esperadas por hora, por cor.
        n_consultorios: quantidade de consultorios em operacao.
        envelhecimento: liga/desliga o bonus de espera.
        semente: semente do gerador aleatorio (reprodutibilidade).
    """

    LIMITE_LOG = 50_000       # teto de seguranca do historico em memoria
    # Apenas o vermelho. Incluir o laranja na sala reservada a ocupa com
    # casos que nao exigem atendimento imediato, e a garantia se perde:
    # medido em experimento_capacidade.py, 85% contra 100% de cumprimento.
    CORES_EMERGENCIA = frozenset({"vermelho"})
    MINUTOS_NA_SAIDA = 4      # por quanto tempo o paciente atendido fica visivel

    def __init__(
        self,
        taxas_por_hora: dict[str, float] | None = None,
        n_consultorios: int = 3,
        n_reservados: int = 0,
        envelhecimento: bool = True,
        teto_por_faixa: bool = True,
        semente: int | None = None,
    ) -> None:
        self._rnd = random.Random(semente)
        self.minuto = 0
        self.proximo_id = 1
        self.envelhecimento = envelhecimento
        self.teto_por_faixa = teto_por_faixa
        self.n_reservados = 0
        self.taxas = dict(taxas_por_hora or {cor: 0.0 for cor in ORDEM_CORES})

        self.chegando: list[Paciente] = []
        self.triagem: list[Paciente] = []
        self.saindo: list[Paciente] = []   # atendidos, ainda visiveis na tela
        self.fila = FilaPrioridade()
        self.consultorios: list[Consultorio] = []
        self.definir_consultorios(n_consultorios, n_reservados)

        self.estatisticas: dict[str, EstatisticaCor] = {
            cor: EstatisticaCor() for cor in ORDEM_CORES
        }
        self.log: list[EventoLog] = []
        self.observadores: list = []  # callbacks chamados a cada evento (ex.: banco)

    # ------------------------------------------------------------ montagem

    def definir_consultorios(self, quantidade: int, reservados: int | None = None) -> None:
        """
        Ajusta o numero de consultorios e quantos deles sao reservados.

        Os consultorios reservados sao sempre os ultimos da lista e so'
        chamam pacientes das cores de emergencia. Reservar capacidade e' a
        unica forma de garantir atendimento imediato: aumentar o numero
        total de salas reduz a espera media, mas nao impede que todas
        estejam ocupadas no instante em que uma emergencia chega.

        Reduzir nao interrompe atendimento em andamento: o consultorio
        excedente e' marcado como "fechando" e so' sai da lista quando o
        paciente dele termina a consulta.
        """
        quantidade = max(1, quantidade)
        self.n_consultorios = quantidade
        if reservados is not None:
            self.n_reservados = max(0, min(reservados, quantidade - 1))
        while len(self.consultorios) < quantidade:
            self.consultorios.append(Consultorio(numero=len(self.consultorios) + 1))
        for indice, consultorio in enumerate(self.consultorios):
            consultorio.fechando = indice >= quantidade
            consultorio.reservado = quantidade - self.n_reservados <= indice < quantidade
        self._podar_consultorios()

    def _podar_consultorios(self) -> None:
        """Remove do fim os consultorios fechados que ja' esvaziaram."""
        while len(self.consultorios) > self.n_consultorios:
            ultimo = self.consultorios[-1]
            if not ultimo.livre:
                break
            self.consultorios.pop()

    def semear_fila(self, quantidade: int = 14) -> None:
        """
        Popula a sala de espera antes do inicio, como se a clinica ja'
        estivesse aberta ha' algum tempo. Util para a demonstracao nao
        comecar com a tela vazia.
        """
        amostra = ["amarelo"] * 2 + ["verde"] * 3 + ["azul"] * 3 + ["laranja"]
        for _ in range(quantidade):
            paciente = self._criar_paciente(self._rnd.choice(amostra))
            paciente.minuto_entrada = -self._rnd.randint(0, 90)
            paciente.etapa = "espera"
            paciente.recalcular_criticidade(
                self.minuto, self.envelhecimento, self.teto_por_faixa)
            self.fila.inserir(paciente)

    # ------------------------------------------------------------- pacientes

    def _criar_paciente(self, cor: str) -> Paciente:
        paciente = Paciente(
            id_ticket=self.proximo_id,
            cor=cor,
            bonus_legal=sortear_bonus_legal(self._rnd),
        )
        self.proximo_id += 1
        return paciente

    def adicionar_paciente_agora(self, cor: str) -> Paciente:
        """Insere manualmente um paciente da cor escolhida (botao '+1')."""
        paciente = self._criar_paciente(cor)
        self.chegando.append(paciente)
        return paciente

    def _sortear_chegadas(self) -> None:
        """
        Gera as chegadas do minuto.

        A taxa anunciada e' por hora; dividida por 60 vira a media de
        chegadas por minuto. A parte fracionaria e' resolvida por sorteio,
        o que aproxima um processo de Poisson sem exigir biblioteca extra.
        """
        for cor in ORDEM_CORES:
            media = self.taxas.get(cor, 0.0) / 60
            quantidade = int(media)
            if self._rnd.random() < media - quantidade:
                quantidade += 1
            for _ in range(quantidade):
                self.chegando.append(self._criar_paciente(cor))

    # ---------------------------------------------------------------- relogio

    def avancar_minuto(self) -> None:
        """Executa um minuto da simulacao."""
        self.minuto += 1

        # 1. triagem -> fila de espera
        for paciente in self.triagem:
            paciente.minuto_entrada = self.minuto
            paciente.etapa = "espera"
            paciente.recalcular_criticidade(
                self.minuto, self.envelhecimento, self.teto_por_faixa)
            self.fila.inserir(paciente)
            self._registrar(paciente, "ENTRADA", espera=None, no_prazo=None)

        # 2. chegada -> triagem
        #    E' na triagem que o paciente recebe a cor de risco, entao e' aqui
        #    que a criticidade inicial passa a existir (peso da cor + bonus
        #    legal). Sem isso ele ficaria com criticidade zero ate' entrar na
        #    fila, e apareceria na tela com a prioridade errada.
        self.triagem = self.chegando
        for paciente in self.triagem:
            paciente.etapa = "triagem"
            paciente.recalcular_criticidade(
                self.minuto, self.envelhecimento, self.teto_por_faixa)
        self.chegando = []

        # 3. novas chegadas
        self._sortear_chegadas()

        # 4. consultorios descontam o minuto e liberam quem terminou
        for consultorio in self.consultorios:
            if consultorio.paciente is not None:
                consultorio.minutos_restantes -= 1
                if consultorio.minutos_restantes <= 0:
                    paciente = consultorio.paciente
                    paciente.etapa = "saida"
                    paciente.minuto_saida = self.minuto
                    if paciente.espera_final is not None:
                        self.estatisticas[paciente.cor].registrar(
                            paciente.espera_final, bool(paciente.no_prazo)
                        )
                    self.saindo.append(paciente)
                    consultorio.paciente = None
        self._podar_consultorios()

        # 4b. quem ja' esta ha' tempo demais na saida deixa a tela
        limite = self.minuto - self.MINUTOS_NA_SAIDA
        self.saindo = [p for p in self.saindo if (p.minuto_saida or 0) > limite]

        # 5. envelhecimento da fila
        self.fila.envelhecer(self.minuto, self.envelhecimento, self.teto_por_faixa)

        # 6. chamadas — salas comuns primeiro, reservadas depois
        for consultorio in self.consultorios:
            if not consultorio.disponivel or self.fila.esta_vazia():
                continue
            if consultorio.reservado:
                paciente = self.fila.remover_proximo_entre(self.CORES_EMERGENCIA)
            else:
                paciente = self.fila.remover_proximo()
            if paciente is not None:
                self._chamar(consultorio, paciente)

    def avancar(self, minutos: int) -> None:
        """Executa varios minutos de uma vez."""
        for _ in range(max(0, minutos)):
            self.avancar_minuto()

    def _chamar(self, consultorio: Consultorio, paciente: Paciente) -> None:
        """Leva o paciente ao consultorio e fecha o SLA dele."""
        espera = paciente.tempo_espera(self.minuto)
        sla = CORES[paciente.cor].sla_min
        no_prazo = espera <= sla

        # O SLA e' apurado na CHAMADA (e' quando a espera termina), mas so'
        # entra nas estatisticas quando a consulta acaba. Assim o contador de
        # "atendidos" nunca mostra alguem que ainda esta no consultorio.
        paciente.espera_final = espera
        paciente.no_prazo = no_prazo

        duracao_base = CORES[paciente.cor].atendimento_min
        consultorio.paciente = paciente
        consultorio.minutos_restantes = max(
            2, round(duracao_base * (0.7 + self._rnd.random() * 0.6))
        )
        paciente.etapa = "atendimento"
        self._registrar(paciente, "SAIDA", espera=espera, no_prazo=no_prazo)

    # ---------------------------------------------------------------- auditoria

    def _registrar(
        self, paciente: Paciente, evento: str, espera: int | None, no_prazo: bool | None
    ) -> None:
        """Cria o evento de auditoria e avisa os observadores (ex.: banco)."""
        registro = EventoLog(
            minuto=self.minuto,
            ticket=paciente.ticket,
            evento=evento,
            cor=CORES[paciente.cor].rotulo_sql,
            criticidade=paciente.criticidade,
            espera_min=espera,
            sla_min=CORES[paciente.cor].sla_min,
            no_prazo=no_prazo,
        )
        self.log.append(registro)
        if len(self.log) > self.LIMITE_LOG:
            del self.log[: len(self.log) - self.LIMITE_LOG]
        for observador in self.observadores:
            try:
                observador(registro)
            except Exception:
                # A auditoria nao pode derrubar a simulacao; falhas de banco
                # sao tratadas na camada de persistencia.
                pass

    def exportar_sql(self) -> str:
        """
        Gera o conteudo de um arquivo .sql executavel com TODO o historico
        da simulacao: um INSERT por evento de entrada e de saida da fila.

        E' o artefato de auditoria exigido pelo projeto — o arquivo pode ser
        rodado contra o banco criado por schema.sql e reproduz, linha a linha,
        o que aconteceu na fila durante a execucao.
        """
        cabecalho = [
            "-- =====================================================================",
            "-- logs_simulacao.sql — auditoria gerada pelo simulador da fila",
            "-- Projeto A3 — Filas de prioridade em clinica de ortopedia",
            f"-- Horario simulado final: {self.hora}",
            f"-- Eventos registrados: {len(self.log)}",
            f"-- Envelhecimento (bonus de espera): "
            f"{'ligado' if self.envelhecimento else 'desligado'}",
            f"-- Consultorios em operacao: {self.n_consultorios}",
            "-- Pre-requisito: executar schema.sql antes deste arquivo.",
            "-- =====================================================================",
            "",
            "BEGIN;",
            "",
        ]
        corpo = [f"-- {evento.hora}\n{evento.para_sql()}" for evento in self.log]
        rodape = ["", "COMMIT;", ""]
        return "\n".join(cabecalho + corpo + rodape)

    def log_recente(self, quantidade: int = 15) -> list[EventoLog]:
        """Ultimos eventos, do mais novo para o mais antigo."""
        return list(reversed(self.log[-quantidade:]))

    # ---------------------------------------------------------------- metricas

    @property
    def hora(self) -> str:
        return formatar_hora(self.minuto)

    @property
    def total_atendidos(self) -> int:
        return sum(e.atendidos for e in self.estatisticas.values())

    @property
    def total_no_prazo(self) -> int:
        return sum(e.no_prazo for e in self.estatisticas.values())

    @property
    def percentual_no_prazo(self) -> float | None:
        if not self.total_atendidos:
            return None
        return 100 * self.total_no_prazo / self.total_atendidos

    def maior_espera_atual(self) -> tuple[Paciente | None, int]:
        """Paciente que esta esperando ha' mais tempo e a espera dele."""
        pior, maior = None, -1
        for paciente in self.fila:
            espera = paciente.tempo_espera(self.minuto)
            if espera > maior:
                pior, maior = paciente, espera
        return pior, max(0, maior)

    def resumo_por_cor(self) -> list[dict]:
        """Tabela de SLA por cor, pronta para exibicao."""
        na_fila = self.fila.contar_por_cor()
        linhas = []
        for cor in ORDEM_CORES:
            est = self.estatisticas[cor]
            linhas.append(
                {
                    "Cor": CORES[cor].nome,
                    "SLA": CORES[cor].sla_min,
                    "Na fila": na_fila[cor],
                    "Atendidos": est.atendidos,
                    "No prazo (%)": est.percentual_no_prazo,
                    "Espera media (min)": est.espera_media,
                    "Espera max. (min)": est.espera_maxima if est.atendidos else None,
                }
            )
        return linhas
