-- ============================================================================
-- schema.sql - Estrutura do banco da fila de prioridade (PostgreSQL)
-- Projeto A3 - Filas de prioridade em clinica de ortopedia
-- ============================================================================

DROP TABLE IF EXISTS log_fila;
DROP TABLE IF EXISTS atendimento;
DROP TABLE IF EXISTS paciente;
DROP TABLE IF EXISTS consultorio;
DROP TABLE IF EXISTS classificacao_risco;

-- ---------------------------------------------------------------------------
-- Tabela de dominio: cores do protocolo de Manchester.
-- Guardar peso e SLA em tabela (e nao no codigo) permite auditar mudancas
-- de politica sem alterar a aplicacao.
-- ---------------------------------------------------------------------------
CREATE TABLE classificacao_risco (
    cor               VARCHAR(10)  PRIMARY KEY,
    descricao         VARCHAR(60)  NOT NULL,
    peso              INTEGER      NOT NULL,
    sla_min           INTEGER      NOT NULL,   -- 0 = atendimento imediato
    atendimento_min   INTEGER      NOT NULL,   -- duracao media da consulta
    CONSTRAINT ck_peso_positivo   CHECK (peso > 0),
    CONSTRAINT ck_sla_nao_negativo CHECK (sla_min >= 0)
);

INSERT INTO classificacao_risco (cor, descricao, peso, sla_min, atendimento_min) VALUES
    ('VERMELHO', 'Emergencia - risco iminente de vida', 1000,   0, 25),
    ('LARANJA',  'Muito urgente',                        400,  10, 18),
    ('AMARELO',  'Urgente',                              200,  60, 12),
    ('VERDE',    'Pouco urgente',                        100, 120,  8),
    ('AZUL',     'Nao urgente',                           50, 240,  6);

-- ---------------------------------------------------------------------------
-- Consultorios disponiveis.
-- ---------------------------------------------------------------------------
CREATE TABLE consultorio (
    id      SERIAL      PRIMARY KEY,
    numero  INTEGER     NOT NULL UNIQUE,
    ativo   BOOLEAN     NOT NULL DEFAULT TRUE
);

-- ---------------------------------------------------------------------------
-- Pacientes que receberam senha.
-- bonus_legal registra a prioridade prevista em lei (idoso, gestante, PCD).
-- ---------------------------------------------------------------------------
CREATE TABLE paciente (
    id              SERIAL       PRIMARY KEY,
    ticket_id       VARCHAR(10)  NOT NULL UNIQUE,
    nome            VARCHAR(120),
    cor             VARCHAR(10)  NOT NULL REFERENCES classificacao_risco (cor),
    bonus_legal     INTEGER      NOT NULL DEFAULT 0,
    chegada         TIMESTAMP    NOT NULL DEFAULT NOW(),
    entrada_fila    TIMESTAMP,
    CONSTRAINT ck_bonus_legal CHECK (bonus_legal IN (0, 30, 50))
);

-- ---------------------------------------------------------------------------
-- Atendimentos concluidos: fecha o calculo de SLA por paciente.
-- ---------------------------------------------------------------------------
CREATE TABLE atendimento (
    id              SERIAL     PRIMARY KEY,
    paciente_id     INTEGER    NOT NULL REFERENCES paciente (id),
    consultorio_id  INTEGER    REFERENCES consultorio (id),
    inicio          TIMESTAMP  NOT NULL DEFAULT NOW(),
    fim             TIMESTAMP,
    espera_min      INTEGER    NOT NULL,
    no_prazo        BOOLEAN    NOT NULL,
    CONSTRAINT ck_espera CHECK (espera_min >= 0)
);

-- ---------------------------------------------------------------------------
-- Log de auditoria: uma linha por evento relevante da fila.
-- Tabela append-only - nunca recebe UPDATE nem DELETE.
-- ---------------------------------------------------------------------------
CREATE TABLE log_fila (
    id           BIGSERIAL    PRIMARY KEY,
    ticket_id    VARCHAR(10)  NOT NULL,
    evento       VARCHAR(10)  NOT NULL,
    cor          VARCHAR(10)  NOT NULL REFERENCES classificacao_risco (cor),
    criticidade  INTEGER      NOT NULL,
    espera_min   INTEGER,              -- NULL no evento ENTRADA
    sla_min      INTEGER      NOT NULL,
    no_prazo     BOOLEAN,              -- NULL no evento ENTRADA
    minuto_sim   INTEGER,              -- minuto da simulacao
    registrado_em TIMESTAMP   NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_evento CHECK (evento IN ('ENTRADA', 'SAIDA'))
);

CREATE INDEX idx_log_fila_ticket    ON log_fila (ticket_id);
CREATE INDEX idx_log_fila_cor       ON log_fila (cor);
CREATE INDEX idx_log_fila_evento    ON log_fila (evento, registrado_em);
CREATE INDEX idx_paciente_cor       ON paciente (cor);

-- ---------------------------------------------------------------------------
-- Visao de apoio: SLA consolidado por cor, calculado so' sobre as saidas.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_sla_por_cor AS
SELECT
    c.cor,
    c.descricao,
    c.sla_min,
    COUNT(l.id)                                            AS atendidos,
    COUNT(*) FILTER (WHERE l.no_prazo)                     AS no_prazo,
    ROUND(AVG(l.espera_min), 1)                            AS espera_media_min,
    MAX(l.espera_min)                                      AS espera_maxima_min,
    ROUND(100.0 * COUNT(*) FILTER (WHERE l.no_prazo) / NULLIF(COUNT(l.id), 0), 1)
                                                           AS percentual_no_prazo
FROM classificacao_risco c
LEFT JOIN log_fila l ON l.cor = c.cor AND l.evento = 'SAIDA'
GROUP BY c.cor, c.descricao, c.sla_min, c.peso
ORDER BY c.peso DESC;
