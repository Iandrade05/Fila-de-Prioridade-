"""
Camada de persistencia: grava o log de auditoria no PostgreSQL.

A simulacao funciona sem banco nenhum. Quando o banco esta configurado,
cada evento gerado pela Clinica tambem vira uma linha em log_fila. Se a
conexao falhar, a simulacao continua e o erro fica guardado para a
interface mostrar - auditoria indisponivel nao pode parar o atendimento.

Dependencia opcional:  pip install psycopg2-binary
"""

from __future__ import annotations

import os
from dataclasses import dataclass

try:  # a biblioteca e' opcional
    import psycopg2
    PSYCOPG_DISPONIVEL = True
except ImportError:  # pragma: no cover
    psycopg2 = None
    PSYCOPG_DISPONIVEL = False


SQL_INSERIR = """
INSERT INTO log_fila
    (ticket_id, evento, cor, criticidade, espera_min, sla_min, no_prazo, minuto_sim)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s);
"""


@dataclass
class ConfiguracaoBanco:
    """Dados de conexao. Por padrao le as variaveis de ambiente PG*."""

    host: str = os.getenv("PGHOST", "localhost")
    porta: int = int(os.getenv("PGPORT", "5432"))
    banco: str = os.getenv("PGDATABASE", "clinica")
    usuario: str = os.getenv("PGUSER", "postgres")
    senha: str = os.getenv("PGPASSWORD", "")

    def para_dsn(self) -> dict:
        return {
            "host": self.host,
            "port": self.porta,
            "dbname": self.banco,
            "user": self.usuario,
            "password": self.senha,
        }


class RepositorioLog:
    """
    Grava eventos de auditoria em log_fila.

    Uso tipico:

        repo = RepositorioLog(ConfiguracaoBanco())
        if repo.conectar():
            clinica.observadores.append(repo.registrar)
    """

    def __init__(self, config: ConfiguracaoBanco | None = None) -> None:
        self.config = config or ConfiguracaoBanco()
        self._conexao = None
        self.ultimo_erro: str | None = None
        self.gravados = 0

    @property
    def conectado(self) -> bool:
        return self._conexao is not None

    def conectar(self) -> bool:
        """Abre a conexao. Devolve False e guarda a mensagem em caso de erro."""
        if not PSYCOPG_DISPONIVEL:
            self.ultimo_erro = "psycopg2 nao instalado (pip install psycopg2-binary)"
            return False
        try:
            self._conexao = psycopg2.connect(**self.config.para_dsn())
            self._conexao.autocommit = True
            self.ultimo_erro = None
            return True
        except Exception as erro:
            self._conexao = None
            self.ultimo_erro = str(erro)
            return False

    def registrar(self, evento) -> None:
        """
        Observador chamado pela Clinica a cada evento.

        Recebe um EventoLog e grava a linha correspondente. Falhas sao
        registradas em ultimo_erro, nunca propagadas.
        """
        if not self.conectado:
            return
        try:
            with self._conexao.cursor() as cursor:
                cursor.execute(
                    SQL_INSERIR,
                    (
                        evento.ticket,
                        evento.evento,
                        evento.cor,
                        evento.criticidade,
                        evento.espera_min,
                        evento.sla_min,
                        evento.no_prazo,
                        evento.minuto,
                    ),
                )
            self.gravados += 1
        except Exception as erro:
            self.ultimo_erro = str(erro)

    def fechar(self) -> None:
        if self._conexao is not None:
            try:
                self._conexao.close()
            finally:
                self._conexao = None
