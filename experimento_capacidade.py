"""
experimento_capacidade.py — Efeito da capacidade sobre o cumprimento de SLA.

Executa a mesma simulação em três configurações, com a MESMA semente:

    A) 3 consultórios comuns
    B) 6 consultórios comuns
    C) 6 consultórios, sendo 1 reservado para emergências

Como a semente é fixa, as chegadas e os sorteios são idênticos nos três casos:
qualquer diferença vem exclusivamente da configuração de capacidade.

Responde a duas perguntas do relatório:
    1. Quanta capacidade a clínica precisa para sair do colapso?
    2. Aumentar a capacidade total garante atendimento imediato de emergência?

Execução:  python experimento_capacidade.py
"""

from __future__ import annotations

from regras import CORES, ORDEM_CORES
from simulador import Clinica

SEMENTE = 42
MINUTOS = 480

# Cenário com presença relevante de emergências, para que a pergunta 2
# tenha dados suficientes.
TAXAS = {"vermelho": 2.0, "laranja": 4.0, "amarelo": 9.0, "verde": 6.0, "azul": 4.0}

CONFIGURACOES = [
    ("A) 3 salas comuns", 3, 0),
    ("B) 6 salas comuns", 6, 0),
    ("C) 6 salas, 1 reservada", 6, 1),
]


def executar(n_salas: int, n_reservados: int) -> Clinica:
    clinica = Clinica(
        taxas_por_hora=dict(TAXAS),
        n_consultorios=n_salas,
        n_reservados=n_reservados,
        envelhecimento=True,
        semente=SEMENTE,
    )
    clinica.semear_fila()
    clinica.avancar(MINUTOS)
    return clinica


def pct(est) -> str:
    return "—" if est.percentual_no_prazo is None else f"{est.percentual_no_prazo:.0f}%"


def main() -> None:
    print(f"Semente: {SEMENTE} | duração: {MINUTOS} min | "
          f"chegadas/hora: " + " · ".join(f"{CORES[c].nome} {TAXAS[c]:g}" for c in ORDEM_CORES))
    print()

    resultados = [(rotulo, executar(s, r)) for rotulo, s, r in CONFIGURACOES]

    print("Cumprimento de SLA por cor")
    print("| Cor | " + " | ".join(r for r, _ in resultados) + " |")
    print("|---|" + "---|" * len(resultados))
    for cor in ORDEM_CORES:
        celulas = " | ".join(pct(c.estatisticas[cor]) for _, c in resultados)
        print(f"| {CORES[cor].nome} | {celulas} |")

    print("\nIndicadores globais")
    print("| Indicador | " + " | ".join(r for r, _ in resultados) + " |")
    print("|---|" + "---|" * len(resultados))

    def linha(nome, f):
        print(f"| {nome} | " + " | ".join(f(c) for _, c in resultados) + " |")

    linha("Atendidos", lambda c: str(c.total_atendidos))
    linha("No prazo (global)", lambda c: "—" if c.percentual_no_prazo is None
          else f"{c.percentual_no_prazo:.0f}%")
    linha("Na fila ao fechar", lambda c: str(len(c.fila)))

    def emergencias_imediatas(c: Clinica) -> str:
        est = c.estatisticas["vermelho"]
        if not est.atendidos:
            return "—"
        return f"{est.no_prazo}/{est.atendidos}"

    linha("Vermelhos no prazo", emergencias_imediatas)
    linha("Espera máx. vermelho", lambda c: f"{c.estatisticas['vermelho'].espera_maxima} min"
          if c.estatisticas['vermelho'].atendidos else "—")


if __name__ == "__main__":
    main()
