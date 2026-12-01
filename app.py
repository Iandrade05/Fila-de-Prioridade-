"""
app.py — Interface Streamlit do simulador da fila de prioridade.

Projeto A3 — Filas de prioridade em uma clínica de ortopedia.
Execução:  streamlit run app.py

A tela principal é o "palco": o percurso do paciente pela clínica, da
chegada até a saída, com uma coluna por etapa. A cada minuto simulado as
fichas avançam de coluna, deixando visível onde a fila se acumula.
"""

from __future__ import annotations

import time

import pandas as pd
import streamlit as st

from db import ConfiguracaoBanco, RepositorioLog
from regras import CENARIOS, CORES, ORDEM_CORES, faixa_criticidade, texto_sla
from simulador import Clinica

st.set_page_config(page_title="Fila da Clínica de Ortopedia", page_icon="🩺",
                   layout="wide")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400&display=swap');

:root {
  --surface:#FDFCF9; --linha:#D3CFC6; --tinta:#1C2024; --apagado:#5E646C;
  --destaque:#2B63A6; --palco:#F0EEE8;
}

/* Tipografia alinhada aos slides do projeto */
html, body, .stApp { font-family:'Inter', sans-serif; }
/* Os ícones do Streamlit são ligaduras de uma fonte de símbolos: se a fonte do
   texto vencer, o nome do ícone aparece escrito na tela. */
[data-testid="stIconMaterial"], span[translate="no"],
.material-symbols-rounded, .material-icons {
  font-family:'Material Symbols Rounded', 'Material Icons' !important; }
h1, h2, h3 { font-family:'Space Grotesk', sans-serif !important; letter-spacing:-.01em; }
h1 { font-size:2.1rem !important; }

/* Tira o excesso de espaço no topo e o rodapé do Streamlit */
.block-container { padding-top:2.2rem; padding-bottom:2rem; max-width:1500px; }
footer, #MainMenu { visibility:hidden; }

/* ---------------------------------------------------------- indicadores */
.kpis { display:grid; grid-template-columns:repeat(5, 1fr); gap:12px; margin:4px 0 22px 0; }
.kpi { background:var(--surface); border:1px solid var(--linha); border-radius:12px;
       padding:12px 14px; }
.kpi .rotulo { font-size:11px; letter-spacing:.07em; text-transform:uppercase;
       color:var(--apagado); font-weight:600; }
.kpi .valor { font-family:'Space Grotesk', sans-serif; font-size:30px; font-weight:600;
       line-height:1.15; font-variant-numeric:tabular-nums; }
.kpi .nota { font-size:12px; color:var(--apagado); min-height:16px; }

/* ---------------------------------------------------------------- palco */
.palco { display:grid; grid-template-columns:0.8fr 0.8fr 2.7fr 1.5fr 0.8fr; gap:10px; }
.zona { border:1px solid var(--linha); border-radius:12px; background:var(--surface);
        padding:12px 10px; height:268px; display:flex; flex-direction:column; }
.zona.espera { background:var(--palco); }
.zona .topo { display:flex; align-items:center; gap:7px; margin-bottom:2px; }
.zona .passo { width:19px; height:19px; border-radius:50%; background:var(--destaque);
        color:var(--surface); font-size:11px; font-weight:600; display:flex;
        align-items:center; justify-content:center; flex:none; }
.zona h4 { margin:0; font-size:11px; letter-spacing:.07em; text-transform:uppercase;
        color:var(--apagado); font-weight:600; }
.zona .conta { font-size:12px; color:var(--apagado); margin:0 0 10px 26px; }
.corpo { flex:1; overflow-y:auto; overflow-x:hidden; margin:0 -4px; }
.corpo::-webkit-scrollbar { width:6px; }
.corpo::-webkit-scrollbar-thumb { background:var(--linha); border-radius:3px; }
.fichas { display:flex; flex-wrap:wrap; gap:7px; align-content:flex-start;
        padding:4px; }

/* A ficha e' composta de dois circulos concentricos: o interno carrega a cor
   da TRIAGEM e o anel externo so' aparece quando o envelhecimento ja' promoveu
   o paciente para uma faixa de prioridade mais alta. */
.ficha-wrap { width:44px; height:44px; border-radius:50%; border:2px solid transparent;
        display:flex; align-items:center; justify-content:center; position:relative;
        flex:none; box-sizing:border-box; }
.ficha { width:34px; height:34px; border-radius:50%; display:flex; align-items:center;
        justify-content:center; font-size:12px; font-weight:600; color:#FDFCF9;
        font-variant-numeric:tabular-nums; letter-spacing:-.02em; cursor:default;
        box-sizing:border-box; }
.ficha.clara { color:#1C2024; }
.ficha-wrap.legal::after { content:""; position:absolute; right:0; top:1px; width:11px;
        height:11px; border-radius:50%; background:var(--tinta);
        border:2px solid var(--surface); box-sizing:border-box; }
.ficha-wrap.estourou { outline:2px solid #C62828; outline-offset:1px; }
.ficha-wrap.saindo { opacity:.38; }

.sala { display:flex; flex-direction:column; gap:7px; }
.consulta { border:1px solid var(--linha); border-radius:9px; padding:7px 9px;
        display:flex; align-items:center; gap:9px; background:var(--surface); }
.consulta .rotulo { font-size:11px; color:var(--apagado); line-height:1.35; }
.consulta .rotulo b { color:var(--tinta); font-size:12px; }
.vazio { color:#A9AEB4; font-style:italic; font-size:12px; }

/* --------------------------------------------------------------- legenda */
.legenda { display:flex; flex-wrap:wrap; gap:8px 20px; font-size:12.5px;
        color:var(--apagado); margin:12px 0 24px 0; }
.legenda span { display:inline-flex; align-items:center; gap:7px; }
.amostra { width:17px; height:17px; border-radius:50%; flex:none; display:inline-block; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------- estado

def iniciar(cenario: str = "Dia calmo") -> None:
    """Cria uma clínica nova a partir de um cenário e guarda no estado."""
    base = CENARIOS[cenario]
    taxas = {cor: base[cor] for cor in ORDEM_CORES}
    clinica = Clinica(
        taxas_por_hora=taxas,
        n_consultorios=base["consultorios"],
        n_reservados=st.session_state.get("n_reservados", 0),
        envelhecimento=st.session_state.get("envelhecimento", True),
        teto_por_faixa=st.session_state.get("teto_por_faixa", True),
    )
    clinica.semear_fila()
    repositorio = st.session_state.get("repositorio")
    if repositorio is not None and repositorio.conectado:
        clinica.observadores.append(repositorio.registrar)
    # Os sliders guardam estado próprio: sem atualizar as chaves, eles
    # sobrescreveriam as taxas do cenário recém-escolhido.
    for cor in ORDEM_CORES:
        st.session_state[f"taxa_{cor}"] = float(taxas[cor])
    st.session_state.clinica = clinica
    st.session_state.cenario = cenario


if "clinica" not in st.session_state:
    st.session_state.envelhecimento = True
    st.session_state.rodando = False
    iniciar()

clinica: Clinica = st.session_state.clinica


# ---------------------------------------------------------------- sidebar

with st.sidebar:
    st.header("Controles")

    cenario = st.selectbox("Cenário", list(CENARIOS), key="sel_cenario",
                           index=list(CENARIOS).index(st.session_state.cenario))
    if cenario != st.session_state.cenario:
        iniciar(cenario)
        st.rerun()

    st.subheader("Chegadas por hora")
    for cor in ORDEM_CORES:
        coluna_slider, coluna_botao = st.columns([4, 1])
        with coluna_slider:
            clinica.taxas[cor] = st.slider(
                CORES[cor].nome, 0.0, 12.0, step=0.5, key=f"taxa_{cor}",
            )
        with coluna_botao:
            st.write("")
            if st.button("+1", key=f"add_{cor}",
                         help=f"Adicionar um paciente {CORES[cor].nome} agora"):
                clinica.adicionar_paciente_agora(cor)

    st.subheader("Operação")
    consultorios = st.slider("Consultórios", 1, 8, clinica.n_consultorios)
    reservados = st.slider(
        "Reservados para emergência", 0, max(0, consultorios - 1),
        min(clinica.n_reservados, max(0, consultorios - 1)),
        help="Salas que só chamam pacientes vermelhos. Reservar capacidade é a "
             "única forma de garantir atendimento imediato: aumentar o total de "
             "salas reduz a espera, mas não impede que todas estejam ocupadas "
             "quando a emergência chega.",
    )
    if consultorios != clinica.n_consultorios or reservados != clinica.n_reservados:
        clinica.definir_consultorios(consultorios, reservados)

    estrita = st.toggle(
        "Política estrita (conforme classificação de risco)",
        value=clinica.teto_por_faixa,
        help="Ligada: o envelhecimento ordena dentro da cor e nunca inverte a ordem "
             "de Manchester — leitura fiel da Portaria GM/MS nº 2.048/2002. "
             "Desligada: a espera pode levar o paciente de uma faixa à outra, "
             "combatendo a inanição ao custo de inverter a ordem clínica.",
    )
    if estrita != clinica.teto_por_faixa:
        clinica.teto_por_faixa = estrita
        st.session_state.teto_por_faixa = estrita
        clinica.fila.envelhecer(clinica.minuto, clinica.envelhecimento, estrita)

    envelhecimento = st.toggle(
        "Envelhecimento (bônus de espera)", value=clinica.envelhecimento,
        help="Desligue para demonstrar a inanição: as cores baixas deixam de ser chamadas.",
    )
    if envelhecimento != clinica.envelhecimento:
        clinica.envelhecimento = envelhecimento
        st.session_state.envelhecimento = envelhecimento
        clinica.fila.envelhecer(clinica.minuto, envelhecimento, clinica.teto_por_faixa)

    st.subheader("Simulação")
    coluna_a, coluna_b = st.columns(2)
    with coluna_a:
        rotulo = "Pausar" if st.session_state.rodando else "Rodar"
        if st.button(rotulo, type="primary", width="stretch"):
            st.session_state.rodando = not st.session_state.rodando
            st.rerun()
    with coluna_b:
        if st.button("Reiniciar", width="stretch"):
            st.session_state.rodando = False
            iniciar(st.session_state.cenario)
            st.rerun()

    velocidade = st.select_slider("Velocidade", options=[0.5, 1, 2, 4], value=1,
                                  format_func=lambda v: f"{v}×".replace(".", ","))
    minutos = st.number_input("Avançar manualmente (min)", 1, 240, 15, step=5)
    if st.button("Avançar", width="stretch"):
        clinica.avancar(int(minutos))
        st.rerun()

    with st.expander("Banco de dados (PostgreSQL)"):
        repositorio: RepositorioLog | None = st.session_state.get("repositorio")
        if repositorio is not None and repositorio.conectado:
            st.success(f"Conectado — {repositorio.gravados} eventos gravados")
        else:
            host = st.text_input("Host", "localhost")
            porta = st.number_input("Porta", 1, 65535, 5432)
            banco = st.text_input("Banco", "clinica")
            usuario = st.text_input("Usuário", "postgres")
            senha = st.text_input("Senha", type="password")
            if st.button("Conectar"):
                repositorio = RepositorioLog(
                    ConfiguracaoBanco(host, int(porta), banco, usuario, senha)
                )
                if repositorio.conectar():
                    st.session_state.repositorio = repositorio
                    clinica.observadores.append(repositorio.registrar)
                    st.rerun()
                else:
                    st.error(repositorio.ultimo_erro)
            st.caption("Sem conexão o simulador funciona igual; "
                       "os INSERTs ficam só na tela.")


# ---------------------------------------------------------------- cabeçalho

st.title("Fila de prioridade — clínica de ortopedia")
st.caption(
    "Acompanhe o percurso do paciente: ele chega, passa pela triagem e ganha a cor de "
    "risco, espera a vez, entra no consultório e vai embora. O preenchimento da ficha "
    "mostra a prioridade atual; o anel, a cor dada na triagem."
)

pior, maior_espera = clinica.maior_espera_atual()
indicadores = [
    ("Horário simulado", clinica.hora, "abertura às 07:00"),
    ("Na fila", str(len(clinica.fila)), "aguardando atendimento"),
    ("Atendidos", str(clinica.total_atendidos), "consultas concluídas"),
    ("No prazo",
     "—" if clinica.percentual_no_prazo is None else f"{clinica.percentual_no_prazo:.0f}%",
     f"{clinica.total_no_prazo} dentro do SLA" if clinica.total_atendidos else "sem dados ainda"),
    ("Maior espera agora", f"{maior_espera} min" if pior else "—",
     f"paciente {pior.ticket} · {CORES[pior.cor].nome}" if pior else "fila vazia"),
]
st.markdown(
    '<div class="kpis">'
    + "".join(
        f'<div class="kpi"><div class="rotulo">{rotulo}</div>'
        f'<div class="valor">{valor}</div><div class="nota">{nota}</div></div>'
        for rotulo, valor, nota in indicadores
    )
    + "</div>",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------- palco

def ficha_html(paciente, triado: bool = True, saindo: bool = False,
               em_atendimento: bool = False) -> str:
    """
    Monta a ficha que representa um paciente.

    O círculo interno carrega a cor da TRIAGEM — ela nunca muda, e é a
    informação que o protocolo de Manchester define. O anel externo só
    aparece quando o envelhecimento já promoveu o paciente para uma faixa
    de prioridade mais alta, e usa a cor dessa nova faixa. Assim dá para
    ver de relance tanto a classificação original quanto o efeito do bônus
    de espera, sem que uma esconda a outra.
    """
    classes_wrap, classes_ficha = ["ficha-wrap"], ["ficha"]

    if not triado:
        fundo, anel = "#A9AEB4", None
        titulo = f"{paciente.ticket} — aguardando triagem"
    else:
        fundo = CORES[paciente.cor].hex
        atual = faixa_criticidade(paciente.criticidade)
        anel = CORES[atual].hex if atual != paciente.cor else None
        if paciente.cor == "amarelo":
            classes_ficha.append("clara")
        titulo = (f"{paciente.ticket} — triagem: {CORES[paciente.cor].nome}"
                  f" · prioridade atual: {CORES[atual].nome}"
                  f" · criticidade {paciente.criticidade}"
                  f" · esperando há {paciente.tempo_espera(clinica.minuto)} min")

    if paciente.tem_prioridade_legal:
        classes_wrap.append("legal")
        titulo += f" · prioridade legal +{paciente.bonus_legal}"
    if saindo:
        classes_wrap.append("saindo")
    elif triado and not em_atendimento and paciente.estourou_sla(clinica.minuto):
        # O contorno de SLA estourado só vale para quem AINDA espera: ao ser
        # chamado, o SLA do paciente já foi apurado e gravado no log.
        classes_wrap.append("estourou")

    borda = f"border-color:{anel};" if anel else ""
    return (f'<div class="{" ".join(classes_wrap)}" style="{borda}" title="{titulo}">'
            f'<div class="{" ".join(classes_ficha)}" style="background:{fundo}">'
            f"{paciente.id_ticket}</div></div>")


def zona(passo: int, titulo: str, conta: str, conteudo: str, extra: str = "") -> str:
    """Monta uma coluna do palco, numerada pela ordem do percurso."""
    return (f'<div class="zona {extra}">'
            f'<div class="topo"><span class="passo">{passo}</span><h4>{titulo}</h4></div>'
            f'<div class="conta">{conta}</div>'
            f'<div class="corpo">{conteudo}</div></div>')


chegada = "".join(ficha_html(p, triado=False) for p in clinica.chegando)
triagem = "".join(ficha_html(p) for p in clinica.triagem)

ordenada = clinica.fila.em_ordem()
espera = "".join(ficha_html(p) for p in ordenada)

linhas = []
for consultorio in clinica.consultorios:
    if consultorio.paciente is not None:
        linhas.append(
            f'<div class="consulta">{ficha_html(consultorio.paciente, em_atendimento=True)}'
            f'<span class="rotulo"><b>Sala {consultorio.numero}'
            f'{" 🚨" if consultorio.reservado else ""}</b><br>'
            f"em atendimento</span></div>"
        )
    else:
        if consultorio.fechando:
            rotulo = "fechando"
        elif consultorio.reservado:
            rotulo = "livre · reservada"
        else:
            rotulo = "livre"
        linhas.append(
            f'<div class="consulta"><span class="rotulo"><b>Sala '
            f'{consultorio.numero}</b></span><span class="vazio">{rotulo}</span></div>'
        )
consultorios_html = '<div class="sala">' + "".join(linhas) + "</div>"

saida = "".join(ficha_html(p, saindo=True) for p in clinica.saindo)
ocupados = sum(1 for c in clinica.consultorios if c.paciente is not None)

st.markdown(
    '<div class="palco">'
    + zona(1, "Chegada", f"{len(clinica.chegando)} na porta",
           f'<div class="fichas">{chegada}</div>')
    + zona(2, "Triagem", f"{len(clinica.triagem)} em classificação",
           f'<div class="fichas">{triagem}</div>')
    + zona(3, "Sala de espera &rarr; ordem de chamada", f"{len(ordenada)} aguardando",
           f'<div class="fichas">{espera}</div>', extra="espera")
    + zona(4, "Consultórios",
           f"{ocupados} de {len(clinica.consultorios)} ocupados"
           + (f" · {clinica.n_reservados} reservada(s)" if clinica.n_reservados else ""),
           consultorios_html)
    + zona(5, "Saída", f"{clinica.total_atendidos} já foram embora",
           f'<div class="fichas">{saida}</div>')
    + "</div>",
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="legenda">'
    '<span><i class="amostra" style="background:#A9AEB4"></i>Cinza: ainda sem triagem</span>'
    '<span><i class="amostra" style="background:#2B63A6"></i>Cor do círculo: '
    "classificação dada na triagem</span>"
    '<span><i class="amostra" style="background:#2B63A6;box-shadow:0 0 0 2px #FDFCF9,'
    '0 0 0 4px #2E7D46"></i>Anel externo: prioridade subiu pelo tempo de espera</span>'
    '<span><i class="amostra" style="background:#5E646C"></i>Ponto escuro: '
    "prioridade legal</span>"
    '<span><i class="amostra" style="background:#E8892F;outline:2px solid #C62828;'
    'outline-offset:2px"></i>Contorno vermelho: SLA estourado</span>'
    "</div>",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------- indicadores

tabela = pd.DataFrame(clinica.resumo_por_cor())
tabela["SLA"] = [texto_sla(cor) for cor in ORDEM_CORES]
# Colunas sem dado ainda ficam em branco, e não como o texto "None".
for coluna in ("No prazo (%)", "Espera media (min)", "Espera max. (min)"):
    tabela[coluna] = pd.to_numeric(tabela[coluna], errors="coerce")
tabela = tabela.rename(columns={
    "Espera media (min)": "Espera média (min)",
    "Espera max. (min)": "Espera máx. (min)",
})

coluna_tabela, coluna_grafico = st.columns([1.55, 1])

with coluna_tabela:
    st.subheader("Indicadores de SLA por cor")
    st.dataframe(
        tabela, hide_index=True, width="stretch",
        column_config={
            "No prazo (%)": st.column_config.NumberColumn("No prazo", format="%.0f%%"),
            "Espera média (min)": st.column_config.NumberColumn(format="%.1f"),
        },
    )

with coluna_grafico:
    st.subheader("Composição da fila")
    try:
        import altair as alt

        nomes = [CORES[c].nome for c in ORDEM_CORES]
        paleta = [CORES[c].hex for c in ORDEM_CORES]
        grafico = (
            alt.Chart(tabela)
            .mark_bar(cornerRadiusEnd=4, height=22)
            .encode(
                x=alt.X("Na fila:Q", title="pacientes aguardando"),
                y=alt.Y("Cor:N", sort=nomes, title=None),
                color=alt.Color("Cor:N", scale=alt.Scale(domain=nomes, range=paleta),
                                legend=None),
                tooltip=["Cor", "Na fila", "Atendidos", "SLA"],
            )
            .properties(height=210)
        )
        st.altair_chart(grafico, width="stretch")
    except Exception:  # fallback caso o Altair falte
        st.bar_chart(tabela.set_index("Cor")[["Na fila"]])


# ---------------------------------------------------------------- auditoria

cabecalho_log, botao_log = st.columns([3, 1])
with cabecalho_log:
    st.subheader("Log de auditoria (log_fila)")
    st.caption(f"{len(clinica.log)} eventos registrados desde a abertura.")
with botao_log:
    st.write("")
    st.download_button(
        "Baixar logs .sql",
        data=clinica.exportar_sql(),
        file_name="logs_simulacao.sql",
        mime="application/sql",
        width="stretch",
        help="Arquivo executável com todos os INSERTs da simulação, "
             "para rodar contra o banco criado por schema.sql.",
        disabled=not clinica.log,
    )

eventos = clinica.log_recente(20)
if eventos:
    with st.container(height=260):
        st.code("\n".join(f"-- {e.hora}\n{e.para_sql()}" for e in eventos), language="sql")
else:
    st.caption("Nenhum evento ainda.")


# ---------------------------------------------------------------- auto play

if st.session_state.rodando:
    clinica.avancar_minuto()
    time.sleep(0.6 / velocidade)
    st.rerun()
