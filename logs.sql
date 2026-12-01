-- ============================================================================
-- logs.sql — Log de auditoria da fila (entrada e saída)
-- Projeto A3 — Filas de prioridade em clínica de ortopedia
--
-- ATENÇÃO: este arquivo é SUBSTITUÍDO pelo export do simulador.
-- Na aplicação, clique em "Baixar logs .sql" e salve o arquivo por cima
-- deste. O conteúdo abaixo é apenas um exemplo do formato gerado, para o
-- caso de alguém abrir o repositório antes de rodar a simulação.
--
-- Pré-requisito: executar schema.sql antes.
-- ============================================================================

BEGIN;

-- Entrada na fila, logo após a triagem.
-- espera_min e no_prazo ficam NULL: o SLA só fecha na saída.
INSERT INTO log_fila (ticket_id, evento, cor, criticidade, espera_min, sla_min, no_prazo)
VALUES ('T-001', 'ENTRADA', 'AMARELO', 230, NULL, 60, NULL);

-- Saída da fila, no momento da chamada ao consultório.
INSERT INTO log_fila (ticket_id, evento, cor, criticidade, espera_min, sla_min, no_prazo)
VALUES ('T-001', 'SAIDA', 'AMARELO', 274, 44, 60, TRUE);

COMMIT;
