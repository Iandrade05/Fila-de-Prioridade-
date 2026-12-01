"""
Regras de negócio da fila de prioridade da clínica de ortopedia.

Centraliza as classificações de risco, os pesos de criticidade,
os SLAs, a prioridade legal e o envelhecimento da fila.
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Cor:
    """
    Representa uma classificação de risco do protocolo de Manchester.
    Armazena as características de cada cor.
    O frozen=True impede a alteração dos atributos após a criação.
    """

    chave: str             # Identificador interno
    nome: str              # Nome exibido na interface
    rotulo_sql: str        # Identificador no banco de dados
    peso: int              # Peso base de criticidade
    sla_min: int           # Tempo máximo de espera
    atendimento_min: int   # Duração média da consulta
    hex: str               # Cor utilizada na interface


# Classificações de risco, da maior para a menor gravidade.
CORES: dict[str, Cor] = {
    "vermelho": Cor("vermelho", "Vermelho", "VERMELHO", 1000, 0, 25, "#C62828"),
    "laranja": Cor("laranja", "Laranja", "LARANJA", 400, 10, 18, "#E8892F"),
    "amarelo": Cor("amarelo", "Amarelo", "AMARELO", 200, 60, 12, "#E9C03A"),
    "verde": Cor("verde", "Verde", "VERDE", 100, 120, 8, "#2E7D46"),
    "azul": Cor("azul", "Azul", "AZUL", 50, 240, 6, "#2B63A6"),
}

ORDEM_CORES: list[str] = ["vermelho", "laranja", "amarelo", "verde", "azul"]

# Teto de criticidade por faixa.
# Na política estrita, cada cor é limitada a um ponto abaixo
# do peso da classificação imediatamente mais grave.
#
# Fundamentação adotada pelo projeto:
# Portaria GM/MS n. 2.048/2002, Acolhimento com Classificação
# de Risco e Estatuto da Pessoa Idosa (Lei n. 13.466/2017).
#
# O vermelho não possui teto.
# Na política com escalonamento, as demais cores possuem
# um limite geral de 999 pontos.

TETO_EMERGENCIA = CORES["vermelho"].peso - 1

TETOS: dict[str, int | None] = {}
for _i, _chave in enumerate(ORDEM_CORES):
    TETOS[_chave] = None if _i == 0 else CORES[ORDEM_CORES[_i - 1]].peso - 1


# Cenários de simulação: chegadas por hora e número de consultórios.
CENARIOS: dict[str, dict] = {
    "Dia calmo": {
        "vermelho": 0.5, "laranja": 2.0, "amarelo": 4.0,
        "verde": 5.0, "azul": 3.0, "consultorios": 3,
    },
    "Horario de pico": {
        "vermelho": 1.0, "laranja": 4.0, "amarelo": 8.0,
        "verde": 8.0, "azul": 5.0, "consultorios": 3,
    },
    "Teste de inanicao": {
        "vermelho": 0.0, "laranja": 3.0, "amarelo": 9.0,
        "verde": 2.0, "azul": 4.0, "consultorios": 2,
    },
}

HORA_ABERTURA = 7 * 60  # A simulação começa às 07:00.


def sortear_bonus_legal(gerador: random.Random | None = None) -> int:
    """
    Sorteia o bônus de prioridade legal na chegada do paciente.

    Distribuição utilizada na simulação:
    - 5% recebem 50 pontos (prioridade especial).
    - 15% recebem 30 pontos (prioridade comum).
    - 80% não recebem bônus.

    O bônus permanece fixo durante a simulação.
    """
    rnd = gerador or random
    sorteio = rnd.random()
    if sorteio < 0.05:
        return 50
    if sorteio < 0.20:
        return 30
    return 0


def calcular_criticidade(
    cor: str,
    bonus_legal: int,
    minutos_esperando: int,
    envelhecimento: bool,
    teto_por_faixa: bool = True,
) -> int:
    """
    Calcula a prioridade atual do paciente pela soma do peso
    da classificação de risco, bônus legal e bônus de espera.

    Quando o envelhecimento está habilitado, cada minuto de
    espera acrescenta um ponto à criticidade.

    Política estrita (teto_por_faixa=True):
        Respeita o limite de cada classificação de risco,
        preservando a ordem clínica entre as cores.

    Política com escalonamento (teto_por_faixa=False):
        Permite ultrapassar outras faixas de criticidade,
        buscando reduzir a inanição na fila.

    Em ambas as políticas, o vermelho mantém a maior prioridade.
    """
    base = CORES[cor].peso + bonus_legal
    if envelhecimento:
        base += max(0, minutos_esperando)
    if cor == "vermelho":
        return base
    teto = TETOS[cor] if teto_por_faixa else TETO_EMERGENCIA
    return base if teto is None else min(teto, base)


def faixa_criticidade(criticidade: int) -> str:
    """
    Converte a pontuação de criticidade em uma cor equivalente.

    Utilizada para representar visualmente a prioridade atual
    do paciente, sem alterar sua classificação original.
    """
    if criticidade >= 1000:
        return "vermelho"
    if criticidade >= 400:
        return "laranja"
    if criticidade >= 200:
        return "amarelo"
    if criticidade >= 100:
        return "verde"
    return "azul"


def sla_estourado(cor: str, minutos_esperando: int) -> bool:
    """
    Verifica se o paciente ultrapassou o prazo máximo de espera
    correspondente à sua classificação de risco.

    Retorna True quando o prazo é ultrapassado.
    Para o vermelho, qualquer espera indica atraso.
    """
    sla = CORES[cor].sla_min
    if sla == 0:
        return minutos_esperando > 0
    return minutos_esperando > sla


def sla_em_risco(cor: str, minutos_esperando: int) -> bool:
    """
    Verifica se o paciente atingiu pelo menos 80% do prazo
    máximo de espera, sem ultrapassá-lo.

    Permite identificar pacientes próximos do limite de SLA.
    """
    sla = CORES[cor].sla_min
    if sla == 0:
        return False
    return not sla_estourado(cor, minutos_esperando) and minutos_esperando >= 0.8 * sla


def texto_sla(cor: str) -> str:
    """
    Formata o prazo de atendimento para exibição na interface.
    Retorna 'imediato' para o vermelho ou o prazo em minutos.
    """
    sla = CORES[cor].sla_min
    return "imediato" if sla == 0 else f"{sla} min"


def formatar_hora(minuto: int) -> str:
    """
    Converte o tempo decorrido na simulação em horário HH:MM,
    considerando o início do funcionamento da clínica às 07:00.
    """
    total = HORA_ABERTURA + minuto
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"
