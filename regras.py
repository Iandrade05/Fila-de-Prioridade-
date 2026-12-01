"""
Regras de negocio da fila de prioridade da clinica de ortopedia.

Concentra aqui tudo que e' "politica de atendimento": as cores do protocolo
de Manchester, os pesos de criticidade, os SLAs, o bonus de prioridade legal
e o envelhecimento (bonus de espera). Separar essas regras do resto do
sistema permite ajusta-las sem tocar na estrutura de dados da fila.
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Cor:
    """Uma classificacao de risco do protocolo de Manchester."""

    chave: str          # identificador interno, em minusculas
    nome: str           # nome exibido na interface
    rotulo_sql: str     # valor gravado na coluna cor do banco
    peso: int           # peso base de criticidade
    sla_min: int        # tempo maximo de espera, em minutos (0 = imediato)
    atendimento_min: int  # duracao media da consulta, em minutos
    hex: str            # cor usada na interface


# Ordem oficial, do mais grave para o menos grave.
CORES: dict[str, Cor] = {
    "vermelho": Cor("vermelho", "Vermelho", "VERMELHO", 1000, 0, 25, "#C62828"),
    "laranja": Cor("laranja", "Laranja", "LARANJA", 400, 10, 18, "#E8892F"),
    "amarelo": Cor("amarelo", "Amarelo", "AMARELO", 200, 60, 12, "#E9C03A"),
    "verde": Cor("verde", "Verde", "VERDE", 100, 120, 8, "#2E7D46"),
    "azul": Cor("azul", "Azul", "AZUL", 50, 240, 6, "#2B63A6"),
}

ORDEM_CORES: list[str] = ["vermelho", "laranja", "amarelo", "verde", "azul"]

# Teto de criticidade POR FAIXA. Cada cor e' limitada a um ponto abaixo do
# peso da cor imediatamente mais grave, de modo que o envelhecimento jamais
# inverte a ordem clinica do protocolo de Manchester.
#
# Fundamentacao: a Portaria GM/MS n. 2.048/2002 e o Acolhimento com
# Classificacao de Risco exigem ordenacao por gravidade; o Estatuto da Pessoa
# Idosa (Lei n. 13.466/2017, art. 15, par. 7) condiciona a preferencia legal a
# ausencia de emergencia. Sem este teto, um paciente azul alcancaria a faixa
# laranja apos 350 minutos de espera e seria chamado antes de um laranja
# recem-triado — o que contraria a classificacao de risco.
#
# O vermelho nao tem teto: nada o ultrapassa.
# Limite da politica com escalonamento: um ponto abaixo do peso do vermelho.
TETO_EMERGENCIA = CORES["vermelho"].peso - 1

TETOS: dict[str, int | None] = {}
for _i, _chave in enumerate(ORDEM_CORES):
    TETOS[_chave] = None if _i == 0 else CORES[ORDEM_CORES[_i - 1]].peso - 1

# Cenarios prontos para demonstracao (chegadas por hora e nº de consultorios).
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

HORA_ABERTURA = 7 * 60  # a simulacao comeca as 07:00


def sortear_bonus_legal(gerador: random.Random | None = None) -> int:
    """
    Sorteia o bonus de prioridade legal de um paciente que chega.

    Reproduz a distribuicao usada no estudo de caso:
      - 5% recebem +50  (prioridade especial: idoso 80+, gestante de risco)
      - 15% recebem +30 (prioridade comum: idoso 60+, PCD, crianca de colo)
      - 80% recebem 0   (sem prioridade legal)

    O bonus e' fixo por paciente: e' sorteado na chegada e nunca muda.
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
    Calcula a criticidade atual de um paciente.

        criticidade = peso da cor + bonus legal + minutos de espera

    O terceiro termo e' o *envelhecimento* (bonus de espera): cada minuto
    na fila soma um ponto, o que impede a inanicao dos pacientes de menor
    gravidade. Quando o envelhecimento esta desligado, a criticidade fica
    estatica e as cores baixas podem nunca ser chamadas.

    O argumento teto_por_faixa escolhe a POLITICA DE PRIORIDADE:

    - True  — politica estrita. Cada cor e' limitada ao teto da sua faixa
      (TETOS): um verde nunca passa de 199, um amarelo nunca de 399. O
      envelhecimento ordena DENTRO da classificacao de risco e jamais
      inverte a ordem clinica entre cores. E' a leitura fiel do Acolhimento
      com Classificacao de Risco.

    - False — politica com escalonamento. O unico limite e' o do vermelho
      (TETO_EMERGENCIA): a espera pode levar um paciente de uma faixa a
      outra. Combate a inanicao com mais forca, ao custo de inverter a
      ordem de Manchester depois de algumas horas de espera.

    O vermelho nunca tem teto em nenhuma das duas: nada o ultrapassa.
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
    Converte uma criticidade numerica na cor equivalente.

    Serve para mostrar na interface a prioridade *atual* do paciente: um
    azul que esperou 120 minutos aparece com o preenchimento de um amarelo,
    mesmo mantendo a cor original da triagem.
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
    """Indica se a espera ja ultrapassou o SLA da cor."""
    sla = CORES[cor].sla_min
    if sla == 0:  # vermelho: atendimento imediato
        return minutos_esperando > 0
    return minutos_esperando > sla


def sla_em_risco(cor: str, minutos_esperando: int) -> bool:
    """Indica se a espera passou de 80% do SLA sem ter estourado ainda."""
    sla = CORES[cor].sla_min
    if sla == 0:
        return False
    return not sla_estourado(cor, minutos_esperando) and minutos_esperando >= 0.8 * sla


def texto_sla(cor: str) -> str:
    """Formata o SLA da cor para exibicao."""
    sla = CORES[cor].sla_min
    return "imediato" if sla == 0 else f"{sla} min"


def formatar_hora(minuto: int) -> str:
    """Converte o minuto da simulacao em horario de relogio (HH:MM)."""
    total = HORA_ABERTURA + minuto
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"
