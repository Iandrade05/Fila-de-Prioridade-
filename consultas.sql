-- ============================================================================
-- consultas.sql — Consultas de auditoria sobre o log da fila
-- Projeto A3 — Filas de prioridade em clínica de ortopedia
--
-- Ordem de execução:
--   1) schema.sql    — cria as tabelas, índices e a view
--   2) logs.sql      — carrega os eventos gerados pelo simulador
--   3) consultas.sql — este arquivo, para analisar o que foi carregado
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 2. CONSULTAS DE SLA
-- ---------------------------------------------------------------------------

-- 2.1 SLA consolidado por cor (usa a visao criada no schema).
SELECT * FROM vw_sla_por_cor;

-- 2.2 Mesma apuracao, escrita por extenso, para o relatorio.
SELECT
    cor,
    COUNT(*)                                               AS atendidos,
    COUNT(*) FILTER (WHERE no_prazo)                       AS dentro_do_sla,
    COUNT(*) FILTER (WHERE NOT no_prazo)                   AS fora_do_sla,
    ROUND(AVG(espera_min), 1)                              AS espera_media_min,
    MAX(espera_min)                                        AS espera_maxima_min,
    ROUND(100.0 * COUNT(*) FILTER (WHERE no_prazo) / COUNT(*), 1) AS percentual_no_prazo
FROM log_fila
WHERE evento = 'SAIDA'
GROUP BY cor
ORDER BY MIN(sla_min);

-- 2.3 Pacientes que estouraram o SLA, do pior para o menos grave.
SELECT ticket_id, cor, espera_min, sla_min,
       espera_min - sla_min AS atraso_min, registrado_em
FROM log_fila
WHERE evento = 'SAIDA' AND no_prazo = FALSE
ORDER BY atraso_min DESC
LIMIT 20;


-- ---------------------------------------------------------------------------
-- 3. EVIDENCIA DO ENVELHECIMENTO (BONUS DE ESPERA)
-- ---------------------------------------------------------------------------

-- 3.1 Quanto a criticidade subiu entre a entrada e a saida de cada paciente.
--     A diferenca e' exatamente o bonus acumulado por tempo de espera.
SELECT
    e.ticket_id,
    e.cor,
    e.criticidade        AS criticidade_entrada,
    s.criticidade        AS criticidade_saida,
    s.criticidade - e.criticidade AS ganho_por_espera,
    s.espera_min
FROM log_fila e
JOIN log_fila s ON s.ticket_id = e.ticket_id AND s.evento = 'SAIDA'
WHERE e.evento = 'ENTRADA'
ORDER BY ganho_por_espera DESC;

-- 3.2 Teste de inanicao: pacientes que entraram na fila e ainda nao sairam.
--     Com o envelhecimento desligado, as cores baixas se acumulam aqui.
SELECT e.ticket_id, e.cor, e.criticidade, e.registrado_em
FROM log_fila e
WHERE e.evento = 'ENTRADA'
  AND NOT EXISTS (
        SELECT 1 FROM log_fila s
        WHERE s.ticket_id = e.ticket_id AND s.evento = 'SAIDA'
  )
ORDER BY e.registrado_em;

-- 3.3 Tempo medio de espera por cor, comparando quem tem e quem nao tem
--     prioridade legal (exige o join com paciente).
SELECT
    l.cor,
    CASE WHEN p.bonus_legal > 0 THEN 'com prioridade legal'
         ELSE 'sem prioridade legal' END AS grupo,
    COUNT(*)                   AS atendidos,
    ROUND(AVG(l.espera_min), 1) AS espera_media_min
FROM log_fila l
JOIN paciente p ON p.ticket_id = l.ticket_id
WHERE l.evento = 'SAIDA'
GROUP BY l.cor, grupo
ORDER BY l.cor, grupo;


-- ---------------------------------------------------------------------------
-- 4. OPERACAO
-- ---------------------------------------------------------------------------

-- 4.1 Movimento por hora do dia.
SELECT date_trunc('hour', registrado_em) AS hora,
       COUNT(*) FILTER (WHERE evento = 'ENTRADA') AS entradas,
       COUNT(*) FILTER (WHERE evento = 'SAIDA')   AS saidas
FROM log_fila
GROUP BY hora
ORDER BY hora;

-- 4.2 Ultimos eventos registrados (tela de auditoria).
SELECT registrado_em, ticket_id, evento, cor, criticidade, espera_min, no_prazo
FROM log_fila
ORDER BY id DESC
LIMIT 20;

-- 4.3 Limpeza para reiniciar a simulacao (NAO usar em producao:
--     log_fila e' append-only por definicao de auditoria).
-- TRUNCATE TABLE log_fila RESTART IDENTITY;
