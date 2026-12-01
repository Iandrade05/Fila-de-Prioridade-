"""
experimento_legal.py — Conformidade legal x combate à inanição.

Compara as duas políticas de prioridade possíveis no simulador, com a mesma
semente aleatória:

    ESTRITA        — teto por faixa. O envelhecimento ordena dentro da cor,
                     mas nunca inverte a ordem do protocolo de Manchester.
                     É a leitura fiel do Acolhimento com Classificação de
                     Risco (Portaria GM/MS nº 2.048/2002).

    ESCALONAMENTO  — teto único de 999. A espera pode levar um paciente de
                     uma faixa à outra. Combate a inanição com mais força,
                     ao custo de inverter a ordem clínica após horas de
                     espera.

A pergunta: o que cada política custa, em pacientes?

Execução:  python experimento_legal.py
"""

from __future__ import annotations

from regras import CORES, ORDEM_CORES, TETOS, calcular_criticidade
from simulador import Clinica

SEMENTE = 42
MINUTOS = 480
CENARIO = {"vermelho": 0.0, "laranja": 3.0, "amarelo": 9.0, "verde": 2.0, "azul": 4.0}
SALAS = 2


def executar(teto_por_faixa: bool) -> Clinica:
    clinica = Clinica(
        taxas_por_hora=dict(CENARIO),
        n_consultorios=SALAS,
        envelhecimento=True,
        teto_por_faixa=teto_por_faixa,
        semente=SEMENTE,
    )
    clinica.semear_fila()
    clinica.avancar(MINUTOS)
    return clinica


def main() -> None:
    print(f"Cenário saturado · semente {SEMENTE} · {MINUTOS} min · {SALAS} consultórios")
    print("Chegadas/hora: " + " · ".join(f"{CORES[c].nome} {CENARIO[c]:g}" for c in ORDEM_CORES))
    print()

    print("Quando a ordem de Manchester pode ser invertida")
    print("| Cor | Teto estrito | Criticidade máx. com escalonamento | "
          "Ultrapassa um laranja recém-triado após |")
    print("|---|---|---|---|")
    for cor in ("amarelo", "verde", "azul"):
        minutos = 0
        while calcular_criticidade(cor, 0, minutos, True, False) < CORES["laranja"].peso:
            minutos += 1
            if minutos > 5000:
                break
        print(f"| {CORES[cor].nome} | {TETOS[cor]} | "
              f"{calcular_criticidade(cor, 50, 100000, True, False)} | {minutos} min |")

    estrita, escal = executar(True), executar(False)
    print()
    print("Atendimentos por cor")
    print("| Cor | Política estrita | Com escalonamento |")
    print("|---|---|---|")
    for cor in ORDEM_CORES:
        print(f"| {CORES[cor].nome} | {estrita.estatisticas[cor].atendidos} | "
              f"{escal.estatisticas[cor].atendidos} |")

    print()
    print("| Indicador | Política estrita | Com escalonamento |")
    print("|---|---|---|")
    print(f"| Total atendido | {estrita.total_atendidos} | {escal.total_atendidos} |")
    for nome, c in (("Política estrita", estrita), ("Com escalonamento", escal)):
        famintas = [CORES[x].nome for x in ORDEM_CORES
                    if c.estatisticas[x].atendidos == 0 and c.fila.contar_por_cor()[x] > 0]
        print(f"| Cores em inanição ({nome}) | " +
              (", ".join(famintas) if famintas else "nenhuma") + " | |")


if __name__ == "__main__":
    main()
