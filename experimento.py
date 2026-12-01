"""
experimento.py — Experimento controlado de inanição (starvation).

Executa a mesma simulação duas vezes, com a MESMA semente aleatória, mudando
apenas o mecanismo de envelhecimento. Como a semente é fixa, as chegadas, os
sorteios de prioridade legal e as durações de consulta são idênticos nas duas
execuções: qualquer diferença nos resultados vem exclusivamente da política de
prioridade.

É a evidência que sustenta a seção de resultados do relatório técnico.

Execução:  python experimento.py
"""

from __future__ import annotations

from regras import CENARIOS, CORES, ORDEM_CORES
from simulador import Clinica

SEMENTE = 42
MINUTOS = 480          # 8 horas de operação (07:00 às 15:00)
CENARIO = "Teste de inanicao"


def executar(envelhecimento: bool) -> Clinica:
    """Roda a simulação completa com ou sem o bônus de espera."""
    base = CENARIOS[CENARIO]
    clinica = Clinica(
        taxas_por_hora={cor: base[cor] for cor in ORDEM_CORES},
        n_consultorios=base["consultorios"],
        envelhecimento=envelhecimento,
        # Política COM ESCALONAMENTO de propósito: é nela que o envelhecimento
        # atravessa as faixas de cor, e portanto onde o efeito sobre a inanição
        # entre classificações pode ser medido. Sob a política estrita (o padrão
        # do sistema) o envelhecimento ordena apenas dentro da própria cor —
        # a comparação entre as duas políticas está em experimento_legal.py.
        teto_por_faixa=False,
        semente=SEMENTE,
    )
    clinica.semear_fila()
    clinica.avancar(MINUTOS)
    return clinica


def linha(valor) -> str:
    return "—" if valor is None else (f"{valor:.1f}" if isinstance(valor, float)
                                      else str(valor))


def main() -> None:
    com = executar(envelhecimento=True)
    sem = executar(envelhecimento=False)

    print("Política: com escalonamento (teto único) — ver experimento_legal.py")
    print(f"Cenário: {CENARIO} | semente: {SEMENTE} | duração: {MINUTOS} min "
          f"({MINUTOS // 60} h) | consultórios: {com.n_consultorios}")
    print(f"Horário simulado final: {com.hora}\n")

    print("| Cor | Atendidos COM envelhecimento | Atendidos SEM | "
          "Espera média COM (min) | Espera média SEM (min) |")
    print("|---|---|---|---|---|")
    for cor in ORDEM_CORES:
        a, b = com.estatisticas[cor], sem.estatisticas[cor]
        print(f"| {CORES[cor].nome} | {a.atendidos} | {b.atendidos} | "
              f"{linha(a.espera_media)} | {linha(b.espera_media)} |")

    print(f"\n| Indicador | COM envelhecimento | SEM envelhecimento |")
    print("|---|---|---|")
    print(f"| Total atendido | {com.total_atendidos} | {sem.total_atendidos} |")
    print(f"| Dentro do SLA | {linha(com.percentual_no_prazo)}% | "
          f"{linha(sem.percentual_no_prazo)}% |")
    print(f"| Ainda na fila ao fechar | {len(com.fila)} | {len(sem.fila)} |")
    print(f"| Eventos de auditoria | {len(com.log)} | {len(sem.log)} |")

    famintas_com = [CORES[c].nome for c in ORDEM_CORES
                    if com.estatisticas[c].atendidos == 0 and com.fila.contar_por_cor()[c] > 0]
    famintas_sem = [CORES[c].nome for c in ORDEM_CORES
                    if sem.estatisticas[c].atendidos == 0 and sem.fila.contar_por_cor()[c] > 0]
    print(f"\nCores em inanição (presentes na fila e nunca atendidas):")
    print(f"  COM envelhecimento: {', '.join(famintas_com) or 'nenhuma'}")
    print(f"  SEM envelhecimento: {', '.join(famintas_sem) or 'nenhuma'}")


if __name__ == "__main__":
    main()
