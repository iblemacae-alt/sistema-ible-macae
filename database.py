import os
import sqlite3
from datetime import datetime, timezone, timedelta
import streamlit as st

DB_NAME = "escola.db"
FUSO_BR = timezone(timedelta(hours=-3))


def agora_br():
    return datetime.now(FUSO_BR)


def _obter_credenciais_turso():
    url = os.environ.get("TURSO_DATABASE_URL", "")
    token = os.environ.get("TURSO_AUTH_TOKEN", "")
    try:
        if not url and "TURSO_DATABASE_URL" in st.secrets:
            url = st.secrets["TURSO_DATABASE_URL"]
        if not token and "TURSO_AUTH_TOKEN" in st.secrets:
            token = st.secrets["TURSO_AUTH_TOKEN"]
    except Exception:
        pass
    url = url.strip()
    if url.startswith("libsql://"):
        url = url.replace("libsql://", "https://", 1)
    return url, token.strip()


class _RowDict(dict):
    """Permite acessar colunas tanto por nome (row['nome']) quanto por índice (row[0])."""
    def __init__(self, columns, values):
        super().__init__(zip(columns, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class _TursoHttpCursor:
    def __init__(self, client):
        self._client = client
        self._rows = []
        self._idx = 0
        self._lastrowid = None
        self._rowcount = -1

    @property
    def lastrowid(self):
        return self._lastrowid

    @property
    def rowcount(self):
        return self._rowcount

    def execute(self, sql, params=()):
        args = list(params) if params else []
        rs = self._client.execute(sql, args)
        self._lastrowid = getattr(rs, "last_insert_rowid", None)
        self._rowcount = getattr(rs, "rows_affected", -1)

        cols = list(getattr(rs, "columns", []) or [])
        raw_rows = list(getattr(rs, "rows", []) or [])
        if cols:
            self._rows = [_RowDict(cols, list(r)) for r in raw_rows]
        else:
            self._rows = []
        self._idx = 0
        return self

    def executemany(self, sql, seq_of_params):
        for params in seq_of_params:
            self.execute(sql, params)
        return self

    def fetchone(self):
        if self._idx < len(self._rows):
            r = self._rows[self._idx]
            self._idx += 1
            return r
        return None

    def fetchall(self):
        if self._idx < len(self._rows):
            res = self._rows[self._idx:]
            self._idx = len(self._rows)
            return res
        return []


class _TursoHttpConn:
    def __init__(self, url, token):
        import libsql_client
        self._client = libsql_client.create_client_sync(url=url, auth_token=token)

    def cursor(self):
        return _TursoHttpCursor(self._client)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        try:
            self._client.close()
        except Exception:
            pass


def conectar():
    url, token = _obter_credenciais_turso()
    if url and token:
        return _TursoHttpConn(url, token)

    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def registrar_log(usuario_info, modulo, acao, detalhes=""):
    """Grava no banco de dados qualquer ação realizada por um usuário no sistema."""
    try:
        conn = conectar()
        cursor = conn.cursor()
        data_hora = agora_br().strftime("%d/%m/%Y %H:%M:%S")
        u_id = usuario_info.get("id") if isinstance(usuario_info, dict) else None
        u_nome = usuario_info.get("nome", "SISTEMA") if isinstance(usuario_info, dict) else str(usuario_info)
        u_cargo = usuario_info.get("cargo", "-") if isinstance(usuario_info, dict) else "-"

        cursor.execute("""
            INSERT INTO logs_sistema (data_hora, usuario_id, usuario_nome, usuario_cargo, modulo, acao, detalhes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (data_hora, u_id, str(u_nome).upper(), str(u_cargo).upper(), str(modulo).upper(), str(acao).upper(), str(detalhes).upper()))
        conn.commit()
        conn.close()
    except Exception:
        pass


def inicializar_banco():
    conn = conectar()
    cursor = conn.cursor()

    # Tabela de Funcionários / Usuários (Tela 5)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS funcionarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        endereco TEXT,
        bairro TEXT,
        cidade TEXT,
        uf TEXT,
        cep TEXT,
        cpf_cnpj TEXT,
        telefone TEXT,
        celular TEXT,
        data_nascimento TEXT,
        data_admissao TEXT,
        data_demissao TEXT,
        observacao TEXT,
        cargo TEXT NOT NULL,
        usuario TEXT UNIQUE NOT NULL,
        senha TEXT NOT NULL,
        inativo INTEGER DEFAULT 0
    )
    """)

    # Tabela de Alunos (Tela 3)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS alunos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        foto_path TEXT,
        nome TEXT NOT NULL,
        nascimento TEXT,
        endereco TEXT,
        bairro TEXT,
        cep TEXT,
        cidade TEXT,
        uf TEXT,
        cpf TEXT,
        rg TEXT,
        email TEXT,
        telefone TEXT,
        celular TEXT,
        pai TEXT,
        mae TEXT,
        mesmo_beneficiario INTEGER DEFAULT 0,
        cont_nome TEXT,
        cont_nascimento TEXT,
        cont_cpf TEXT,
        cont_rg TEXT,
        cont_endereco TEXT,
        cont_bairro TEXT,
        cont_cep TEXT,
        cont_cidade TEXT,
        cont_uf TEXT,
        cont_email TEXT,
        cont_telefone TEXT,
        cont_celular TEXT,
        cont_pai TEXT,
        cont_mae TEXT,
        curso TEXT,
        carga_horaria INTEGER DEFAULT 92,
        inicio_previsto TEXT,
        dia_semana_curso TEXT,
        horario_curso TEXT,
        valor_total_cheio REAL DEFAULT 0.0,
        valor_matricula REAL DEFAULT 0.0,
        qtd_parcelas INTEGER DEFAULT 12,
        valor_parcela REAL DEFAULT 0.0,
        dia_vencimento INTEGER DEFAULT 10,
        origem TEXT,
        suborigem TEXT,
        data_cadastro TEXT,
        situacao TEXT DEFAULT 'ATIVO',
        observacao TEXT
    )
    """)

    novas_colunas = [
        ("carga_horaria", "INTEGER DEFAULT 92"),
        ("inicio_previsto", "TEXT"),
        ("dia_semana_curso", "TEXT"),
        ("horario_curso", "TEXT"),
        ("valor_total_cheio", "REAL DEFAULT 0.0"),
    ]
    for col, tipo in novas_colunas:
        try:
            cursor.execute(f"ALTER TABLE alunos ADD COLUMN {col} {tipo}")
        except Exception:
            pass

    # Tabela de Contratos / Períodos (Renovação de Matrícula)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS aluno_contratos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        aluno_id INTEGER NOT NULL,
        periodo_num INTEGER DEFAULT 1,
        tipo_contrato TEXT DEFAULT 'MATRICULA INICIAL',
        curso TEXT,
        carga_horaria INTEGER DEFAULT 92,
        inicio_previsto TEXT,
        dia_semana_curso TEXT,
        horario_curso TEXT,
        valor_total_cheio REAL DEFAULT 0.0,
        valor_matricula REAL DEFAULT 0.0,
        qtd_parcelas INTEGER DEFAULT 13,
        valor_parcela REAL DEFAULT 0.0,
        dia_vencimento INTEGER DEFAULT 10,
        data_contrato TEXT,
        status_contrato TEXT DEFAULT 'VIGENTE',
        observacao TEXT
    )
    """)

    # Tabela de Parcelas do Aluno
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS aluno_parcelas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        aluno_id INTEGER NOT NULL,
        contrato_id INTEGER DEFAULT 0,
        numero_parcela INTEGER NOT NULL,
        vencimento TEXT NOT NULL,
        valor REAL NOT NULL DEFAULT 0.0,
        pago INTEGER NOT NULL DEFAULT 0,
        data_pagamento TEXT
    )
    """)

    try:
        cursor.execute("ALTER TABLE aluno_parcelas ADD COLUMN contrato_id INTEGER DEFAULT 0")
    except Exception:
        pass

    # Tabela de Feriados e Recessos (Tela 10)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS feriados (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        data_inicio TEXT NOT NULL,
        data_fim TEXT NOT NULL,
        descricao TEXT NOT NULL
    )
    """)

    # Tabela de Turmas (Tela 6)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS turmas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        descricao TEXT NOT NULL,
        curso TEXT NOT NULL,
        instrutor_id INTEGER,
        sala TEXT,
        dia_semana TEXT NOT NULL,
        horario TEXT NOT NULL,
        data_abertura TEXT,
        data_inicio TEXT NOT NULL,
        data_termino TEXT,
        qtd_aulas INTEGER DEFAULT 41,
        vagas INTEGER DEFAULT 15,
        min_alunos INTEGER DEFAULT 8,
        status TEXT DEFAULT 'ATIVA',
        data_conclusao TEXT DEFAULT '',
        observacao_encerramento TEXT DEFAULT ''
    )
    """)

    for col_t, tipo_t in [("data_conclusao", "TEXT DEFAULT ''"), ("observacao_encerramento", "TEXT DEFAULT ''")]:
        try:
            cursor.execute(f"ALTER TABLE turmas ADD COLUMN {col_t} {tipo_t}")
        except Exception:
            pass

    # Tabela de Alunos vinculados na Turma
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS turma_alunos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        turma_id INTEGER NOT NULL,
        aluno_id INTEGER NOT NULL,
        data_inclusao TEXT,
        UNIQUE(turma_id, aluno_id)
    )
    """)

    # Tabela de Módulos da Turma
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS turma_modulos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        turma_id INTEGER NOT NULL,
        ordem INTEGER NOT NULL,
        nome_modulo TEXT NOT NULL,
        qtd_aulas INTEGER NOT NULL
    )
    """)

    # Tabela de Frequência do Diário (Tela 9)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS diario_frequencia (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        turma_id INTEGER NOT NULL,
        aluno_id INTEGER NOT NULL,
        aula_num INTEGER NOT NULL,
        data_aula TEXT,
        status TEXT NOT NULL,
        UNIQUE(turma_id, aluno_id, aula_num)
    )
    """)

    # Tabela de Notas por Módulo do Diário (Tela 9)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS diario_notas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        turma_id INTEGER NOT NULL,
        aluno_id INTEGER NOT NULL,
        modulo_nome TEXT NOT NULL,
        prova TEXT DEFAULT '',
        recuperacao TEXT DEFAULT '',
        segunda_chamada TEXT DEFAULT '',
        UNIQUE(turma_id, aluno_id, modulo_nome)
    )
    """)

    # Tabela de Observações da Coordenação (Tela 9)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS diario_observacoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        turma_id INTEGER NOT NULL,
        data_obs TEXT NOT NULL,
        visto TEXT,
        observacao TEXT NOT NULL
    )
    """)

    # Tabela de Irregularidades Lançadas pelo Professor (RPI / IR)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rpi_professor (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        data_registro TEXT NOT NULL,
        professor_id INTEGER NOT NULL,
        turma_id INTEGER NOT NULL,
        aluno_id INTEGER NOT NULL,
        irregularidades TEXT NOT NULL,
        observacao TEXT DEFAULT ''
    )
    """)

    # Tabela de Auditoria / Logs do Sistema (Exclusivo Administrador)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS logs_sistema (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        data_hora TEXT NOT NULL,
        usuario_id INTEGER,
        usuario_nome TEXT NOT NULL,
        usuario_cargo TEXT NOT NULL,
        modulo TEXT NOT NULL,
        acao TEXT NOT NULL,
        detalhes TEXT
    )
    """)

    # Cria o usuário administrador padrão se não existir ninguém cadastrado
    cursor.execute("SELECT COUNT(*) FROM funcionarios")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
        INSERT INTO funcionarios (nome, cargo, usuario, senha, data_admissao, inativo)
        VALUES (?, ?, ?, ?, ?, ?)
        """, (
            "ADMINISTRADOR GERAL",
            "Administrador",
            "ADMIN",
            "1234",
            agora_br().strftime("%d/%m/%Y"),
            0
        ))

    conn.commit()
    conn.close()


if __name__ == "__main__":
    inicializar_banco()
    print("Banco de dados atualizado com sucesso!")