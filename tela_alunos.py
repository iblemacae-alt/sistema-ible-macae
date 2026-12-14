import streamlit as st
import os
import base64
import calendar
from datetime import datetime
from database import conectar, registrar_log
from utils import (
    limpar_texto,
    validar_e_formatar_cpf,
    validar_e_formatar_telefone,
    validar_e_formatar_data,
    formatar_cep,
)

CURSOS_PADRAO = [
    "INFORMÁTICA",
    "INGLÊS",
    "LIBRAS",
    "GESTÃO ADMINISTRATIVA",
    "MONTAGEM E MANUTENÇÃO DE COMPUTADORES",
]

DIAS_SEMANA = [
    "SEGUNDA-FEIRA",
    "TERÇA-FEIRA",
    "QUARTA-FEIRA",
    "QUINTA-FEIRA",
    "SEXTA-FEIRA",
    "SÁBADO",
    "SEGUNDA E QUARTA",
    "TERÇA E QUINTA",
]

SITUACOES_ALUNO = ["ATIVO", "CONCLUÍDO", "TRANCADO", "CANCELADO", "INADIMPLENTE"]

ORIGENS_CADASTRO = [
    "INDICAÇÃO",
    "INSTAGRAM / FACEBOOK",
    "WHATSAPP",
    "PASSOU NA PORTA",
    "PANFLETO / OUTDOOR",
    "GOOGLE",
    "OUTROS",
]


def formatar_moeda_br(valor):
    return f"R$ {float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def somar_meses(data_base, meses):
    mes_total = data_base.month - 1 + meses
    ano = data_base.year + mes_total // 12
    mes = mes_total % 12 + 1
    ultimo_dia = calendar.monthrange(ano, mes)[1]
    dia = min(data_base.day, ultimo_dia)
    return datetime(ano, mes, dia)


def inicializar_estrutura_renovacao():
    """Cria tabela aluno_contratos, adiciona contrato_id em aluno_parcelas e migra contratos existentes."""
    if st.session_state.get("_estrutura_renovacao_ok"):
        return

    conn = conectar()
    cursor = conn.cursor()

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

    # Adiciona coluna contrato_id na tabela aluno_parcelas se ainda não existir
    cursor.execute("PRAGMA table_info(aluno_parcelas)")
    colunas_parc = [col[1] for col in cursor.fetchall()]
    if "contrato_id" not in colunas_parc:
        cursor.execute("ALTER TABLE aluno_parcelas ADD COLUMN contrato_id INTEGER DEFAULT 0")

    # Garante que todo aluno existente tenha ao menos o 1º contrato registrado
    cursor.execute("SELECT * FROM alunos")
    todos_alunos = [dict(r) for r in cursor.fetchall()]
    for al in todos_alunos:
        cursor.execute("SELECT id FROM aluno_contratos WHERE aluno_id = ? ORDER BY periodo_num ASC", (al["id"],))
        contratos_al = cursor.fetchall()
        if not contratos_al:
            cursor.execute("""
                INSERT INTO aluno_contratos (
                    aluno_id, periodo_num, tipo_contrato, curso, carga_horaria,
                    inicio_previsto, dia_semana_curso, horario_curso,
                    valor_total_cheio, valor_matricula, qtd_parcelas, valor_parcela,
                    dia_vencimento, data_contrato, status_contrato, observacao
                ) VALUES (?, 1, 'MATRICULA INICIAL', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'VIGENTE', ?)
            """, (
                al["id"],
                al.get("curso") or "",
                int(al.get("carga_horaria") or 92),
                al.get("inicio_previsto") or "",
                al.get("dia_semana_curso") or "",
                al.get("horario_curso") or "",
                float(al.get("valor_total_cheio") or 0.0),
                float(al.get("valor_matricula") or 0.0),
                int(al.get("qtd_parcelas") or 13),
                float(al.get("valor_parcela") or 0.0),
                int(al.get("dia_vencimento") or 10),
                al.get("data_cadastro") or datetime.now().strftime("%d/%m/%Y"),
                al.get("observacao") or "",
            ))
            primeiro_contrato_id = cursor.lastrowid
        else:
            primeiro_contrato_id = contratos_al[0]["id"]

        # Vincula parcelas antigas sem contrato_id ao 1º contrato do aluno
        cursor.execute("""
            UPDATE aluno_parcelas
            SET contrato_id = ?
            WHERE aluno_id = ? AND (contrato_id IS NULL OR contrato_id = 0)
        """, (primeiro_contrato_id, al["id"]))

    conn.commit()
    st.session_state["_estrutura_renovacao_ok"] = True
    conn.close()


def tela_alunos():
    inicializar_estrutura_renovacao()
    user = st.session_state.usuario_info

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("🎓 CADASTRO DE ALUNOS, MATRÍCULAS E RENOVAÇÕES")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()

    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nome, curso, situacao FROM alunos ORDER BY nome")
    lista_alunos = cursor.fetchall()

    opcoes_busca = ["➕ NOVO CADASTRO"] + [
        f"CÓD. {a['id']} - {limpar_texto(a['nome'])} ({limpar_texto(a['curso'] or 'SEM CURSO')}) [{limpar_texto(a['situacao'] or 'ATIVO')}]"
        for a in lista_alunos
    ]

    escolha = st.selectbox("🔍 LOCALIZAR ALUNO (OU SELECIONE NOVO CADASTRO):", opcoes_busca)

    dados = {}
    if escolha != "➕ NOVO CADASTRO":
        id_escolhido = int(escolha.split(" - ")[0].replace("CÓD. ", ""))
        cursor.execute("SELECT * FROM alunos WHERE id = ?", (id_escolhido,))
        row = cursor.fetchone()
        if row:
            dados = dict(row)
    conn.close()

    turmas_do_aluno = []
    contratos_aluno = []
    if dados.get("id"):
        conn_t = conectar()
        cur_t = conn_t.cursor()
        cur_t.execute("""
            SELECT t.descricao, t.dia_semana, t.horario
            FROM turma_alunos ta
            JOIN turmas t ON ta.turma_id = t.id
            WHERE ta.aluno_id = ?
            ORDER BY t.id DESC
        """, (dados["id"],))
        turmas_do_aluno = [dict(r) for r in cur_t.fetchall()]

        cur_t.execute("""
            SELECT * FROM aluno_contratos
            WHERE aluno_id = ?
            ORDER BY periodo_num DESC
        """, (dados["id"],))
        contratos_aluno = [dict(r) for r in cur_t.fetchall()]
        conn_t.close()

    with st.container(border=True):
        st.caption("⚠️ Padrão do sistema: textos são convertidos automaticamente para MAIÚSCULO e SEM ACENTOS ao gravar.")

        col_foto, col_dados = st.columns([1.2, 4.8])

        with col_foto:
            st.markdown("**FOTO DO ALUNO**")
            foto_atual = dados.get("foto_path", "") or ""
            if foto_atual.startswith("data:image") or (foto_atual and os.path.exists(foto_atual)):
                st.image(foto_atual, use_container_width=True)
            else:
                st.info("Sem foto")

            arquivo_foto = st.file_uploader(
                "Enviar Foto",
                type=["png", "jpg", "jpeg"],
                key=f"foto_up_{dados.get('id', 'novo')}",
                label_visibility="collapsed",
            )

        with col_dados:
            c1, c2, c3 = st.columns([1, 4, 1.5])
            with c1:
                st.text_input("MATRÍCULA", value=str(dados.get("id", "NOVO")), disabled=True)
            with c2:
                nome = st.text_input("NOME COMPLETO DO ALUNO *", value=dados.get("nome", "") or "")
            with c3:
                sit_atual = dados.get("situacao", "ATIVO") or "ATIVO"
                idx_sit = SITUACOES_ALUNO.index(sit_atual) if sit_atual in SITUACOES_ALUNO else 0
                situacao = st.selectbox("SITUAÇÃO", SITUACOES_ALUNO, index=idx_sit)

            c4, c5, c6, c7 = st.columns([2.2, 1.8, 1.8, 2.2])
            with c4:
                if turmas_do_aluno:
                    texto_turmas = " | ".join(
                        f"{t['descricao']} ({t['dia_semana']} - {t['horario']})"
                        for t in turmas_do_aluno
                    )
                    st.markdown(
                        f"""
                        <div style="
                            background-color: #e6f4ea;
                            border-left: 5px solid #1e8e3e;
                            color: #137333;
                            padding: 5px 8px;
                            border-radius: 4px;
                            font-weight: bold;
                            font-size: 12px;
                            margin-bottom: 6px;
                        ">
                            🏫 TURMA: {texto_turmas}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        """
                        <div style="
                            background-color: #fef7e0;
                            border-left: 5px solid #f9ab00;
                            color: #b06000;
                            padding: 5px 8px;
                            border-radius: 4px;
                            font-weight: bold;
                            font-size: 12px;
                            margin-bottom: 6px;
                        ">
                            ⚠️ SEM TURMA
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                nascimento = st.text_input(
                    "NASCIMENTO",
                    value=dados.get("nascimento", "") or "",
                    max_chars=10,
                    placeholder="01/01/2000",
                )
            with c5:
                cpf = st.text_input(
                    "CPF (11 DÍGITOS)",
                    value=dados.get("cpf", "") or "",
                    max_chars=14,
                    placeholder="000.000.000-00",
                )
            with c6:
                rg = st.text_input("RG", value=dados.get("rg", "") or "")
            with c7:
                email = st.text_input("E-MAIL", value=dados.get("email", "") or "")

            c8, c9, c10, c11 = st.columns([3, 2, 1.5, 1.5])
            with c8:
                endereco = st.text_input("ENDEREÇO", value=dados.get("endereco", "") or "")
            with c9:
                bairro = st.text_input("BAIRRO", value=dados.get("bairro", "") or "")
            with c10:
                cep = st.text_input(
                    "CEP",
                    value=dados.get("cep", "") or "",
                    max_chars=9,
                    placeholder="00000-000",
                )
            with c11:
                cidade = st.text_input("CIDADE", value=dados.get("cidade", "MACAE") or "MACAE")

            c12, c13, c14, c15, c16 = st.columns([0.8, 1.7, 1.7, 2.4, 2.4])
            with c12:
                uf = st.text_input("UF", value=dados.get("uf", "RJ") or "RJ", max_chars=2)
            with c13:
                telefone = st.text_input(
                    "TELEFONE",
                    value=dados.get("telefone", "") or "",
                    max_chars=14,
                    placeholder="(00) 0000-0000",
                )
            with c14:
                celular = st.text_input(
                    "CELULAR / WHATSAPP",
                    value=dados.get("celular", "") or "",
                    max_chars=15,
                    placeholder="(00) 00000-0000",
                )
            with c15:
                pai = st.text_input("NOME DO PAI", value=dados.get("pai", "") or "")
            with c16:
                mae = st.text_input("NOME DA MÃE", value=dados.get("mae", "") or "")

        st.divider()

        st.markdown("**📋 DADOS DO CONTRATANTE / RESPONSÁVEL FINANCEIRO**")
        mesmo_benef = st.checkbox(
            "O PRÓPRIO ALUNO É O CONTRATANTE (COPIAR DADOS DO ALUNO)",
            value=bool(dados.get("mesmo_beneficiario", 0)),
        )

        if mesmo_benef:
            cont_nome = nome
            cont_nascimento = nascimento
            cont_cpf = cpf
            cont_rg = rg
            cont_email = email
            cont_endereco = endereco
            cont_bairro = bairro
            cont_cep = cep
            cont_cidade = cidade
            cont_uf = uf
            cont_telefone = telefone
            cont_celular = celular
            cont_pai = pai
            cont_mae = mae
            st.info("Os dados do aluno serão utilizados como contratante ao salvar.")
        else:
            r1, r2, r3, r4 = st.columns([3.5, 1.5, 1.8, 1.5])
            with r1:
                cont_nome = st.text_input("NOME DO CONTRATANTE", value=dados.get("cont_nome", "") or "")
            with r2:
                cont_nascimento = st.text_input(
                    "NASC. CONTRATANTE",
                    value=dados.get("cont_nascimento", "") or "",
                    max_chars=10,
                    placeholder="01/01/1980",
                )
            with r3:
                cont_cpf = st.text_input(
                    "CPF CONTRATANTE",
                    value=dados.get("cont_cpf", "") or "",
                    max_chars=14,
                    placeholder="000.000.000-00",
                )
            with r4:
                cont_rg = st.text_input("RG CONTRATANTE", value=dados.get("cont_rg", "") or "")

            r5, r6, r7, r8, r9 = st.columns([3, 2, 1.5, 1.8, 0.8])
            with r5:
                cont_endereco = st.text_input("ENDEREÇO CONTRATANTE", value=dados.get("cont_endereco", "") or "")
            with r6:
                cont_bairro = st.text_input("BAIRRO CONTRATANTE", value=dados.get("cont_bairro", "") or "")
            with r7:
                cont_cep = st.text_input(
                    "CEP CONTRATANTE",
                    value=dados.get("cont_cep", "") or "",
                    max_chars=9,
                    placeholder="00000-000",
                )
            with r8:
                cont_cidade = st.text_input("CIDADE CONTRATANTE", value=dados.get("cont_cidade", "MACAE") or "MACAE")
            with r9:
                cont_uf = st.text_input("UF CONT.", value=dados.get("cont_uf", "RJ") or "RJ", max_chars=2)

            r10, r11, r12, r13, r14 = st.columns([2.2, 1.6, 1.6, 2.3, 2.3])
            with r10:
                cont_email = st.text_input("E-MAIL CONTRATANTE", value=dados.get("cont_email", "") or "")
            with r11:
                cont_telefone = st.text_input(
                    "TEL. CONTRATANTE",
                    value=dados.get("cont_telefone", "") or "",
                    max_chars=14,
                    placeholder="(00) 0000-0000",
                )
            with r12:
                cont_celular = st.text_input(
                    "CEL. CONTRATANTE",
                    value=dados.get("cont_celular", "") or "",
                    max_chars=15,
                    placeholder="(00) 00000-0000",
                )
            with r13:
                cont_pai = st.text_input("PAI DO CONTRATANTE", value=dados.get("cont_pai", "") or "")
            with r14:
                cont_mae = st.text_input("MÃE DO CONTRATANTE", value=dados.get("cont_mae", "") or "")

        st.divider()

        # ==========================================
        # SELETOR DE PERÍODO / RENOVAÇÃO (QUANDO ALUNO JÁ EXISTE)
        # ==========================================
        contrato_selecionado = {}
        eh_contrato_mais_recente = True

        if dados.get("id") and contratos_aluno:
            ch1, ch2 = st.columns([3.5, 1.5])
            with ch1:
                st.markdown(f"**📚 HISTÓRICO DE PERÍODOS / CONTRATOS ({len(contratos_aluno)} PERÍODO(S) REGISTRADO(S))**")
            with ch2:
                chave_abrir_ren = f"abrir_renovacao_{dados['id']}"
                if chave_abrir_ren not in st.session_state:
                    st.session_state[chave_abrir_ren] = False
                if st.button("🔄 RENOVAR MATRÍCULA (NOVO PERÍODO)", type="primary", use_container_width=True, key=f"btn_top_ren_{dados['id']}"):
                    st.session_state[chave_abrir_ren] = not st.session_state[chave_abrir_ren]

            # Formulário de Renovação de Matrícula
            if st.session_state.get(f"abrir_renovacao_{dados['id']}", False):
                proximo_periodo = max(c["periodo_num"] for c in contratos_aluno) + 1
                ultimo_contrato = contratos_aluno[0]

                with st.container(border=True):
                    st.markdown(f"#### 🔄 NOVA RENOVAÇÃO DE MATRÍCULA — {proximo_periodo}º PERÍODO")
                    st.caption("Os períodos e parcelas anteriores permanecem salvos no histórico para consulta e pesquisa.")

                    rn1, rn2, rn3, rn4 = st.columns([2.2, 1.2, 1.5, 1.8])
                    with rn1:
                        curso_ren_atual = ultimo_contrato.get("curso") or dados.get("curso") or CURSOS_PADRAO[1]
                        op_c_ren = CURSOS_PADRAO if curso_ren_atual in CURSOS_PADRAO else [curso_ren_atual] + CURSOS_PADRAO
                        ren_curso = st.selectbox("CURSO DA RENOVAÇÃO *", op_c_ren, index=op_c_ren.index(curso_ren_atual), key=f"ren_curso_{dados['id']}")
                    with rn2:
                        ren_ch = st.number_input("CARGA HORÁRIA (H)", min_value=1, max_value=2000, value=int(ultimo_contrato.get("carga_horaria") or 92), key=f"ren_ch_{dados['id']}")
                    with rn3:
                        ren_inicio = st.text_input("INÍCIO PREVISTO *", value=datetime.now().strftime("%d/%m/%Y"), max_chars=10, key=f"ren_ini_{dados['id']}")
                    with rn4:
                        dia_ren_padrao = ultimo_contrato.get("dia_semana_curso") or DIAS_SEMANA[0]
                        idx_d_ren = DIAS_SEMANA.index(dia_ren_padrao) if dia_ren_padrao in DIAS_SEMANA else 0
                        ren_dia = st.selectbox("DIA PREVISTO", DIAS_SEMANA, index=idx_d_ren, key=f"ren_dia_{dados['id']}")

                    rn5, rn6, rn7, rn8, rn9 = st.columns(5)
                    with rn5:
                        ren_horario = st.text_input("HORÁRIO PREVISTO", value=ultimo_contrato.get("horario_curso") or "", key=f"ren_hor_{dados['id']}")
                    with rn6:
                        ren_taxa = st.number_input("TAXA RENOVAÇÃO MATRÍCULA (R$) *", min_value=0.0, step=10.0, value=float(ultimo_contrato.get("valor_matricula") or 0.0), key=f"ren_taxa_{dados['id']}")
                    with rn7:
                        ren_total = st.number_input("VALOR TOTAL CHEIO (R$)", min_value=0.0, step=10.0, value=float(ultimo_contrato.get("valor_total_cheio") or 0.0), key=f"ren_tot_{dados['id']}")
                    with rn8:
                        ren_qtd_p = st.number_input("QTD. PARCELAS", min_value=1, max_value=48, value=13, key=f"ren_qtd_{dados['id']}")
                    with rn9:
                        ren_val_p = st.number_input("VALOR PARCELA (R$) *", min_value=0.0, step=10.0, value=float(ultimo_contrato.get("valor_parcela") or 0.0), key=f"ren_vp_{dados['id']}")

                    rn10, rn11, rn12 = st.columns([1.3, 1.7, 3.0])
                    with rn10:
                        ren_dia_venc = st.number_input("DIA VENCIMENTO", min_value=1, max_value=31, value=int(ultimo_contrato.get("dia_vencimento") or 10), key=f"ren_dv_{dados['id']}")
                    with rn11:
                        dia_p_ren = min(int(ren_dia_venc), 28)
                        dt_1a_ren_sug = f"{dia_p_ren:02d}/{datetime.now().month:02d}/{datetime.now().year}"
                        ren_dt_1a = st.text_input("DATA DA 1ª PARCELA *", value=dt_1a_ren_sug, max_chars=10, key=f"ren_1p_{dados['id']}")
                    with rn12:
                        ren_obs = st.text_input("OBSERVAÇÃO DA RENOVAÇÃO", placeholder=f"RENOVACAO {proximo_periodo}o PERIODO", key=f"ren_obs_{dados['id']}")

                    gerar_parcs_auto = st.checkbox(f"Gerar automaticamente as {int(ren_qtd_p)} parcelas do {proximo_periodo}º Período ao confirmar", value=True, key=f"ren_chk_gp_{dados['id']}")

                    rb1, rb2, _ = st.columns([1.5, 1.2, 3.3])
                    with rb1:
                        if st.button("✅ CONFIRMAR RENOVAÇÃO", type="primary", use_container_width=True, key=f"btn_conf_ren_{dados['id']}"):
                            ini_ok_f, ini_fmt = validar_e_formatar_data(ren_inicio)
                            p1_ok_f, p1_fmt = validar_e_formatar_data(ren_dt_1a)

                            erros_ren = []
                            if not ini_ok_f or not ini_fmt:
                                erros_ren.append("Informe uma data válida para o Início Previsto.")
                            if gerar_parcs_auto and (not p1_ok_f or not p1_fmt):
                                erros_ren.append("Informe uma data válida para a 1ª Parcela.")
                            if gerar_parcs_auto and float(ren_val_p) <= 0:
                                erros_ren.append("Informe um Valor da Parcela maior que R$ 0,00 para gerar as parcelas.")

                            if erros_ren:
                                for er in erros_ren:
                                    st.error(er)
                            else:
                                conn_r = conectar()
                                cur_r = conn_r.cursor()

                                # Marca contratos anteriores como RENOVADO
                                cur_r.execute("""
                                    UPDATE aluno_contratos
                                    SET status_contrato = 'RENOVADO'
                                    WHERE aluno_id = ? AND status_contrato = 'VIGENTE'
                                """, (dados["id"],))

                                # Insere o novo período
                                cur_r.execute("""
                                    INSERT INTO aluno_contratos (
                                        aluno_id, periodo_num, tipo_contrato, curso, carga_horaria,
                                        inicio_previsto, dia_semana_curso, horario_curso,
                                        valor_total_cheio, valor_matricula, qtd_parcelas, valor_parcela,
                                        dia_vencimento, data_contrato, status_contrato, observacao
                                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'VIGENTE', ?)
                                """, (
                                    dados["id"],
                                    proximo_periodo,
                                    f"RENOVACAO {proximo_periodo}o PERIODO",
                                    limpar_texto(ren_curso),
                                    int(ren_ch),
                                    ini_fmt,
                                    limpar_texto(ren_dia),
                                    limpar_texto(ren_horario),
                                    float(ren_total),
                                    float(ren_taxa),
                                    int(ren_qtd_p),
                                    float(ren_val_p),
                                    int(ren_dia_venc),
                                    datetime.now().strftime("%d/%m/%Y"),
                                    limpar_texto(ren_obs),
                                ))
                                novo_contrato_id = cur_r.lastrowid

                                # Atualiza dados atuais na ficha principal do aluno
                                cur_r.execute("""
                                    UPDATE alunos SET
                                        curso=?, carga_horaria=?, inicio_previsto=?, dia_semana_curso=?, horario_curso=?,
                                        valor_total_cheio=?, valor_matricula=?, qtd_parcelas=?, valor_parcela=?,
                                        dia_vencimento=?, situacao='ATIVO'
                                    WHERE id=?
                                """, (
                                    limpar_texto(ren_curso),
                                    int(ren_ch),
                                    ini_fmt,
                                    limpar_texto(ren_dia),
                                    limpar_texto(ren_horario),
                                    float(ren_total),
                                    float(ren_taxa),
                                    int(ren_qtd_p),
                                    float(ren_val_p),
                                    int(ren_dia_venc),
                                    dados["id"],
                                ))

                                # Gera parcelas do novo período
                                if gerar_parcs_auto:
                                    dt_base_p = datetime.strptime(p1_fmt, "%d/%m/%Y")
                                    for np in range(1, int(ren_qtd_p) + 1):
                                        dt_v = somar_meses(dt_base_p, np - 1).strftime("%d/%m/%Y")
                                        cur_r.execute("""
                                            INSERT INTO aluno_parcelas (aluno_id, contrato_id, numero_parcela, vencimento, valor, pago, data_pagamento)
                                            VALUES (?, ?, ?, ?, ?, 0, '')
                                        """, (dados["id"], novo_contrato_id, np, dt_v, float(ren_val_p)))

                                conn_r.commit()
                                conn_r.close()

                                registrar_log(
                                    user,
                                    "RENOVACAO",
                                    "RENOVACAO DE MATRICULA",
                                    f"RENOVOU MATRÍCULA ({proximo_periodo}º PERÍODO) DO ALUNO CÓD. {dados['id']} - {dados['nome']} | TAXA: {formatar_moeda_br(ren_taxa)} | {int(ren_qtd_p)}X DE {formatar_moeda_br(ren_val_p)}"
                                )
                                st.session_state[f"abrir_renovacao_{dados['id']}"] = False
                                st.success(f"RENOVAÇÃO DO {proximo_periodo}º PERÍODO REGISTRADA COM SUCESSO!")
                                st.rerun()

                    with rb2:
                        if st.button("❌ CANCELAR", use_container_width=True, key=f"btn_canc_ren_{dados['id']}"):
                            st.session_state[f"abrir_renovacao_{dados['id']}"] = False
                            st.rerun()

            mapa_periodos = {
                f"{c['periodo_num']}º PERÍODO — {c['tipo_contrato']} | {c['curso']} | INÍCIO: {c['inicio_previsto'] or '-'} [{c['status_contrato']}]": c
                for c in contratos_aluno
            }
            periodo_label_sel = st.selectbox(
                "📑 SELECIONE O PERÍODO / CONTRATO PARA VISUALIZAR OU IMPRIMIR:",
                list(mapa_periodos.keys()),
                key=f"sel_periodo_al_{dados['id']}"
            )
            contrato_selecionado = mapa_periodos[periodo_label_sel]
            eh_contrato_mais_recente = (contrato_selecionado["id"] == contratos_aluno[0]["id"])

            if not eh_contrato_mais_recente:
                st.warning(
                    f"📂 Você está visualizando o histórico do **{contrato_selecionado['periodo_num']}º PERÍODO** "
                    f"(Status: **{contrato_selecionado['status_contrato']}**). As parcelas e o botão **Gerar Contrato** abaixo refletem este período."
                )

        st.markdown("**📚 DADOS DO CURSO E PLANO FINANCEIRO DO PERÍODO SELECIONADO**")
        fonte_curso = contrato_selecionado if contrato_selecionado else dados

        f1, f2, f3, f4, f5 = st.columns([2.5, 1.2, 1.5, 1.8, 1.5])
        with f1:
            curso_atual = fonte_curso.get("curso", CURSOS_PADRAO[0]) or CURSOS_PADRAO[0]
            opcoes_cursos = CURSOS_PADRAO if curso_atual in CURSOS_PADRAO else [curso_atual] + CURSOS_PADRAO
            curso = st.selectbox("CURSO *", opcoes_cursos, index=opcoes_cursos.index(curso_atual))
        with f2:
            carga_horaria = st.number_input(
                "CARGA HORÁRIA (H)",
                min_value=1,
                max_value=2000,
                value=int(fonte_curso.get("carga_horaria") or 92),
            )
        with f3:
            inicio_previsto = st.text_input(
                "INÍCIO PREVISTO",
                value=fonte_curso.get("inicio_previsto", "") or "",
                max_chars=10,
                placeholder="01/01/2026",
            )
        with f4:
            dia_atual = fonte_curso.get("dia_semana_curso", DIAS_SEMANA[0]) or DIAS_SEMANA[0]
            idx_dia = DIAS_SEMANA.index(dia_atual) if dia_atual in DIAS_SEMANA else 0
            dia_semana_curso = st.selectbox("DIA PREVISTO", DIAS_SEMANA, index=idx_dia)
        with f5:
            horario_curso = st.text_input(
                "HORÁRIO PREVISTO",
                value=fonte_curso.get("horario_curso", "") or "",
                placeholder="08:00 AS 10:00",
            )

        fin1, fin2, fin3, fin4, fin5 = st.columns(5)
        with fin1:
            valor_total_cheio = st.number_input(
                "VALOR TOTAL CHEIO (R$)",
                min_value=0.0,
                step=10.0,
                value=float(fonte_curso.get("valor_total_cheio") or 0.0),
            )
        with fin2:
            label_taxa = "TAXA RENOVAÇÃO (R$)" if (contrato_selecionado and contrato_selecionado.get("periodo_num", 1) > 1) else "TAXA MATRÍCULA (R$)"
            valor_matricula = st.number_input(
                label_taxa,
                min_value=0.0,
                step=10.0,
                value=float(fonte_curso.get("valor_matricula") or 0.0),
            )
        with fin3:
            qtd_parcelas = st.number_input(
                "QTD. PARCELAS",
                min_value=1,
                max_value=48,
                value=int(fonte_curso.get("qtd_parcelas") or 13),
            )
        with fin4:
            valor_parcela = st.number_input(
                "VALOR PARCELA (R$)",
                min_value=0.0,
                step=10.0,
                value=float(fonte_curso.get("valor_parcela") or 0.0),
            )
        with fin5:
            dia_vencimento = st.number_input(
                "DIA VENCIMENTO",
                min_value=1,
                max_value=31,
                value=int(fonte_curso.get("dia_vencimento") or 10),
            )

        o1, o2, o3 = st.columns([1.8, 1.8, 3.4])
        with o1:
            orig_atual = dados.get("origem", ORIGENS_CADASTRO[0]) or ORIGENS_CADASTRO[0]
            idx_orig = ORIGENS_CADASTRO.index(orig_atual) if orig_atual in ORIGENS_CADASTRO else 0
            origem = st.selectbox("COMO CONHECEU A ESCOLA?", ORIGENS_CADASTRO, index=idx_orig)
        with o2:
            suborigem = st.text_input("DETALHE / INDICADO POR", value=dados.get("suborigem", "") or "")
        with o3:
            observacao = st.text_input("OBSERVAÇÕES GERAIS", value=dados.get("observacao", "") or "")

        # ==========================================
        # BLOCO 4: CONTROLE DE PARCELAS DO PERÍODO SELECIONADO
        # ==========================================
        if dados.get("id") and contrato_selecionado:
            st.divider()
            num_per_exib = contrato_selecionado["periodo_num"]
            qtd_parcs_contrato = int(contrato_selecionado.get("qtd_parcelas") or 13)
            st.markdown(f"**💳 CONTROLE DE PARCELAS E BAIXA DE PAGAMENTOS — {num_per_exib}º PERÍODO ({qtd_parcs_contrato} PARCELAS)**")

            conn_lp = conectar()
            cur_lp = conn_lp.cursor()
            cur_lp.execute("""
                SELECT * FROM aluno_parcelas
                WHERE aluno_id = ? AND contrato_id = ?
                ORDER BY numero_parcela
            """, (dados["id"], contrato_selecionado["id"]))
            lista_parcelas = [dict(r) for r in cur_lp.fetchall()]
            conn_lp.close()

            ja_tem_parcelas = len(lista_parcelas) > 0

            if not ja_tem_parcelas:
                gp1, gp2, gp3 = st.columns([1.8, 1.8, 3.4])
                with gp1:
                    dia_padrao = min(int(dia_vencimento), 28)
                    hoje_dt = datetime.now()
                    data_sugerida = f"{dia_padrao:02d}/{hoje_dt.month:02d}/{hoje_dt.year}"
                    primeira_data_str = st.text_input(
                        "DATA DA 1ª PARCELA *",
                        value=data_sugerida,
                        max_chars=10,
                        placeholder="DD/MM/AAAA",
                        key=f"dt_1a_parc_{dados['id']}_{contrato_selecionado['id']}",
                    )
                with gp2:
                    st.markdown("<br>", unsafe_allow_html=True)
                    if st.button("🗓️ GERAR PARCELAS", type="primary", use_container_width=True, key=f"btn_gerar_parc_{dados['id']}_{contrato_selecionado['id']}"):
                        dt_ok_flag, dt_formatada = validar_e_formatar_data(primeira_data_str)
                        if not dt_ok_flag or not dt_formatada:
                            st.error("Informe uma Data válida para a 1ª parcela (ex: 10/12/2026).")
                        elif float(valor_parcela) <= 0:
                            st.error("Informe um VALOR PARCELA maior que R$ 0,00 antes de gerar as parcelas.")
                        else:
                            qtd_gerar = int(qtd_parcelas)
                            dt_inicial = datetime.strptime(dt_formatada, "%d/%m/%Y")
                            conn_p = conectar()
                            cur_p = conn_p.cursor()
                            cur_p.execute("SELECT COUNT(*) FROM aluno_parcelas WHERE aluno_id = ? AND contrato_id = ?", (dados["id"], contrato_selecionado["id"]))
                            if cur_p.fetchone()[0] == 0:
                                for n_parc in range(1, qtd_gerar + 1):
                                    dt_venc = somar_meses(dt_inicial, n_parc - 1).strftime("%d/%m/%Y")
                                    cur_p.execute("""
                                        INSERT INTO aluno_parcelas (aluno_id, contrato_id, numero_parcela, vencimento, valor, pago, data_pagamento)
                                        VALUES (?, ?, ?, ?, ?, 0, '')
                                    """, (dados["id"], contrato_selecionado["id"], n_parc, dt_venc, float(valor_parcela)))
                                conn_p.commit()
                                registrar_log(
                                    user,
                                    "FINANCEIRO",
                                    "GERACAO DE PARCELAS",
                                    f"GEROU {qtd_gerar} PARCELAS DE {formatar_moeda_br(valor_parcela)} ({num_per_exib}º PERÍODO) PARA ALUNO CÓD. {dados['id']} - {dados['nome']}"
                                )
                            conn_p.close()
                            st.success(f"{qtd_gerar} PARCELAS GERADAS COM SUCESSO!")
                            st.rerun()

                with gp3:
                    st.markdown("<br>", unsafe_allow_html=True)
                    st.caption(f"Valor configurado por parcela: **{formatar_moeda_br(valor_parcela)}** (gera {int(qtd_parcelas)} parcelas mensais a partir da 1ª data).")
            else:
                gp1, gp2 = st.columns([3.8, 1.5])
                with gp1:
                    st.success(f"🔒 **PARCELAS JÁ GERADAS** (1ª Parcela em **{lista_parcelas[0]['vencimento']}** — Geração bloqueada para proteger pagamentos já baixados).")
                with gp2:
                    st.button("🔒 PARCELAS GERADAS", disabled=True, use_container_width=True, key=f"btn_bloq_parc_{dados['id']}_{contrato_selecionado['id']}")

                total_pagas = sum(1 for p in lista_parcelas if p["pago"] == 1)
                total_parcs_lista = len(lista_parcelas)
                valor_total_pago = sum(float(p["valor"]) for p in lista_parcelas if p["pago"] == 1)
                valor_total_aberto = sum(float(p["valor"]) for p in lista_parcelas if p["pago"] == 0)

                st.info(
                    f"Resumo ({num_per_exib}º Período): **{total_pagas}/{total_parcs_lista}** parcelas pagas | "
                    f"Total Pago: **{formatar_moeda_br(valor_total_pago)}** | "
                    f"Em Aberto: **{formatar_moeda_br(valor_total_aberto)}**"
                )

                with st.form(f"form_parcelas_aluno_{dados['id']}_{contrato_selecionado['id']}"):
                    hc1, hc2, hc3, hc4, hc5 = st.columns([0.8, 1.5, 1.5, 1.5, 2.2])
                    hc1.markdown("**PARC.**")
                    hc2.markdown("**VENCIMENTO**")
                    hc3.markdown("**VALOR**")
                    hc4.markdown("**BAIXA**")
                    hc5.markdown("**SITUAÇÃO**")

                    estados_checkbox = {}
                    for p in lista_parcelas:
                        c_num, c_venc, c_val, c_chk, c_sit = st.columns([0.8, 1.5, 1.5, 1.5, 2.2])
                        c_num.write(f"**{p['numero_parcela']:02d}/{total_parcs_lista:02d}**")
                        c_venc.write(p["vencimento"])
                        c_val.write(f"**{formatar_moeda_br(p['valor'])}**")
                        marcado = c_chk.checkbox(
                            "PAGO",
                            value=bool(p["pago"]),
                            key=f"chk_parc_{dados['id']}_{contrato_selecionado['id']}_{p['id']}",
                        )
                        estados_checkbox[p["id"]] = (marcado, p["pago"], p.get("data_pagamento", ""), p["numero_parcela"])

                        if p["pago"] == 1:
                            dt_pg = f" em {p['data_pagamento']}" if p.get("data_pagamento") else ""
                            c_sit.markdown(
                                f"<span style='color:#137333; font-weight:bold;'>✅ PAGA{dt_pg}</span>",
                                unsafe_allow_html=True,
                            )
                        else:
                            c_sit.markdown(
                                "<span style='color:#b06000; font-weight:bold;'>⏳ EM ABERTO</span>",
                                unsafe_allow_html=True,
                            )

                    if st.form_submit_button("💾 SALVAR BAIXA DE PAGAMENTOS", type="primary"):
                        conn_up = conectar()
                        cur_up = conn_up.cursor()
                        hoje_str = datetime.now().strftime("%d/%m/%Y")
                        pagas_novas = []
                        estornadas = []

                        for parc_id, (novo_status, status_antigo, dt_antiga, num_p) in estados_checkbox.items():
                            if novo_status:
                                data_pg_salvar = dt_antiga if (status_antigo == 1 and dt_antiga) else hoje_str
                                cur_up.execute("""
                                    UPDATE aluno_parcelas
                                    SET pago = 1, data_pagamento = ?
                                    WHERE id = ?
                                """, (data_pg_salvar, parc_id))
                                if status_antigo == 0:
                                    pagas_novas.append(f"{num_p:02d}/{total_parcs_lista:02d}")
                            else:
                                cur_up.execute("""
                                    UPDATE aluno_parcelas
                                    SET pago = 0, data_pagamento = ''
                                    WHERE id = ?
                                """, (parc_id,))
                                if status_antigo == 1:
                                    estornadas.append(f"{num_p:02d}/{total_parcs_lista:02d}")
                        conn_up.commit()
                        conn_up.close()

                        if pagas_novas:
                            registrar_log(
                                user,
                                "FINANCEIRO",
                                "BAIXA DE PAGAMENTO",
                                f"MARCOU COMO PAGA(S) PARCELA(S) {', '.join(pagas_novas)} ({num_per_exib}º PERÍODO) DO ALUNO CÓD. {dados['id']} - {dados['nome']}"
                            )
                        if estornadas:
                            registrar_log(
                                user,
                                "FINANCEIRO",
                                "ESTORNO DE PAGAMENTO",
                                f"DESMARCOU PARCELA(S) {', '.join(estornadas)} ({num_per_exib}º PERÍODO) DO ALUNO CÓD. {dados['id']} - {dados['nome']}"
                            )

                        st.success("PAGAMENTOS ATUALIZADOS COM SUCESSO!")
                        st.rerun()

                with st.expander("⚙️ OPÇÕES AVANÇADAS DO CARNÊ DESTE PERÍODO (EXCLUIR PARA REFAZER)"):
                    st.warning("⚠️ Atenção: Excluir as parcelas apagará apenas o carnê deste período selecionado.")
                    conf_del = st.checkbox(
                        "Confirmo que desejo excluir as parcelas deste período para gerar novamente",
                        key=f"conf_del_parc_{dados['id']}_{contrato_selecionado['id']}"
                    )
                    if st.button("🗑️ EXCLUIR PARCELAS DESTE PERÍODO", disabled=not conf_del, key=f"btn_del_parc_{dados['id']}_{contrato_selecionado['id']}"):
                        conn_dp = conectar()
                        cur_dp = conn_dp.cursor()
                        cur_dp.execute("DELETE FROM aluno_parcelas WHERE aluno_id = ? AND contrato_id = ?", (dados["id"], contrato_selecionado["id"]))
                        conn_dp.commit()
                        conn_dp.close()
                        registrar_log(
                            user,
                            "FINANCEIRO",
                            "EXCLUSAO DE PARCELAS",
                            f"EXCLUIU PARCELAS DO {num_per_exib}º PERÍODO DO ALUNO CÓD. {dados['id']} - {dados['nome']}"
                        )
                        st.success("Parcelas removidas! Agora você pode gerar um novo carnê para este período.")
                        st.rerun()
        else:
            st.info("💡 Salve o cadastro do aluno primeiro para habilitar a geração das parcelas e renovações de matrícula.")

        st.markdown("<br>", unsafe_allow_html=True)
        b1, b2, b3, b4, b5 = st.columns([1.2, 1.5, 1.4, 1.1, 1.2])

        with b1:
            if st.button("💾 GRAVAR ALUNO", type="primary", use_container_width=True):
                erros = []
                nome_ok = limpar_texto(nome)
                if not nome_ok:
                    erros.append("O campo NOME COMPLETO DO ALUNO é obrigatório.")

                cpf_v, cpf_ok = validar_e_formatar_cpf(cpf)
                if not cpf_v:
                    erros.append(f"CPF do Aluno: {cpf_ok}")

                nasc_v, nasc_ok = validar_e_formatar_data(nascimento)
                if not nasc_v:
                    erros.append(f"Nascimento do Aluno: {nasc_ok}")

                tel_v, tel_ok = validar_e_formatar_telefone(telefone, eh_celular=False)
                if not tel_v:
                    erros.append(f"Telefone do Aluno: {tel_ok}")

                cel_v, cel_ok = validar_e_formatar_telefone(celular, eh_celular=True)
                if not cel_v:
                    erros.append(f"Celular do Aluno: {cel_ok}")

                ccpf_v, ccpf_ok = validar_e_formatar_cpf(cont_cpf)
                if not ccpf_v:
                    erros.append(f"CPF do Contratante: {ccpf_ok}")

                cnasc_v, cnasc_ok = validar_e_formatar_data(cont_nascimento)
                if not cnasc_v:
                    erros.append(f"Nascimento do Contratante: {cnasc_ok}")

                ctel_v, ctel_ok = validar_e_formatar_telefone(cont_telefone, eh_celular=False)
                if not ctel_v:
                    erros.append(f"Telefone do Contratante: {ctel_ok}")

                ccel_v, ccel_ok = validar_e_formatar_telefone(cont_celular, eh_celular=True)
                if not ccel_v:
                    erros.append(f"Celular do Contratante: {ccel_ok}")

                ini_v, ini_ok = validar_e_formatar_data(inicio_previsto)
                if not ini_v:
                    erros.append(f"Início Previsto: {ini_ok}")

                if erros:
                    for e in erros:
                        st.error(e)
                else:
                    caminho_foto_salvar = dados.get("foto_path", "") or ""
                    if arquivo_foto is not None:
                        mime_f = arquivo_foto.type or "image/jpeg"
                        b64_f = base64.b64encode(arquivo_foto.getvalue()).decode("utf-8")
                        caminho_foto_salvar = f"data:{mime_f};base64,{b64_f}"

                    conn = conectar()
                    cursor = conn.cursor()
                    try:
                        if dados.get("id"):
                            cursor.execute("""
                                UPDATE alunos SET
                                    foto_path=?, nome=?, nascimento=?, endereco=?, bairro=?, cep=?, cidade=?, uf=?,
                                    cpf=?, rg=?, email=?, telefone=?, celular=?, pai=?, mae=?,
                                    mesmo_beneficiario=?, cont_nome=?, cont_nascimento=?, cont_cpf=?, cont_rg=?,
                                    cont_endereco=?, cont_bairro=?, cont_cep=?, cont_cidade=?, cont_uf=?,
                                    cont_email=?, cont_telefone=?, cont_celular=?, cont_pai=?, cont_mae=?,
                                    origem=?, suborigem=?, situacao=?, observacao=?
                                WHERE id=?
                            """, (
                                caminho_foto_salvar, nome_ok, nasc_ok, limpar_texto(endereco), limpar_texto(bairro),
                                formatar_cep(cep), limpar_texto(cidade), limpar_texto(uf),
                                cpf_ok, limpar_texto(rg), email.strip().lower(), tel_ok, cel_ok,
                                limpar_texto(pai), limpar_texto(mae),
                                int(mesmo_benef), limpar_texto(cont_nome), cnasc_ok, ccpf_ok, limpar_texto(cont_rg),
                                limpar_texto(cont_endereco), limpar_texto(cont_bairro), formatar_cep(cont_cep),
                                limpar_texto(cont_cidade), limpar_texto(cont_uf),
                                cont_email.strip().lower(), ctel_ok, ccel_ok, limpar_texto(cont_pai), limpar_texto(cont_mae),
                                limpar_texto(origem), limpar_texto(suborigem), situacao, limpar_texto(observacao),
                                dados["id"]
                            ))

                            if contrato_selecionado:
                                cursor.execute("""
                                    UPDATE aluno_contratos SET
                                        curso=?, carga_horaria=?, inicio_previsto=?, dia_semana_curso=?, horario_curso=?,
                                        valor_total_cheio=?, valor_matricula=?, qtd_parcelas=?, valor_parcela=?, dia_vencimento=?
                                    WHERE id=?
                                """, (
                                    limpar_texto(curso), int(carga_horaria), ini_ok, limpar_texto(dia_semana_curso),
                                    limpar_texto(horario_curso), float(valor_total_cheio), float(valor_matricula),
                                    int(qtd_parcelas), float(valor_parcela), int(dia_vencimento),
                                    contrato_selecionado["id"]
                                ))

                            if eh_contrato_mais_recente:
                                cursor.execute("""
                                    UPDATE alunos SET
                                        curso=?, carga_horaria=?, inicio_previsto=?, dia_semana_curso=?, horario_curso=?,
                                        valor_total_cheio=?, valor_matricula=?, qtd_parcelas=?, valor_parcela=?, dia_vencimento=?
                                    WHERE id=?
                                """, (
                                    limpar_texto(curso), int(carga_horaria), ini_ok, limpar_texto(dia_semana_curso),
                                    limpar_texto(horario_curso), float(valor_total_cheio), float(valor_matricula),
                                    int(qtd_parcelas), float(valor_parcela), int(dia_vencimento),
                                    dados["id"]
                                ))

                            registrar_log(user, "ALUNOS", "ALTERACAO", f"ATUALIZOU FICHA DO ALUNO CÓD. {dados['id']} - {nome_ok} (SITUAÇÃO: {situacao})")
                            st.success("CADASTRO DO ALUNO ATUALIZADO COM SUCESSO!")
                        else:
                            data_hoje_cad = datetime.now().strftime("%d/%m/%Y")
                            cursor.execute("""
                                INSERT INTO alunos (
                                    foto_path, nome, nascimento, endereco, bairro, cep, cidade, uf,
                                    cpf, rg, email, telefone, celular, pai, mae,
                                    mesmo_beneficiario, cont_nome, cont_nascimento, cont_cpf, cont_rg,
                                    cont_endereco, cont_bairro, cont_cep, cont_cidade, cont_uf,
                                    cont_email, cont_telefone, cont_celular, cont_pai, cont_mae,
                                    curso, carga_horaria, inicio_previsto, dia_semana_curso, horario_curso,
                                    valor_total_cheio, valor_matricula, qtd_parcelas, valor_parcela,
                                    dia_vencimento, origem, suborigem, data_cadastro, situacao, observacao
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """, (
                                caminho_foto_salvar, nome_ok, nasc_ok, limpar_texto(endereco), limpar_texto(bairro),
                                formatar_cep(cep), limpar_texto(cidade), limpar_texto(uf),
                                cpf_ok, limpar_texto(rg), email.strip().lower(), tel_ok, cel_ok,
                                limpar_texto(pai), limpar_texto(mae),
                                int(mesmo_benef), limpar_texto(cont_nome), cnasc_ok, ccpf_ok, limpar_texto(cont_rg),
                                limpar_texto(cont_endereco), limpar_texto(cont_bairro), formatar_cep(cont_cep),
                                limpar_texto(cont_cidade), limpar_texto(cont_uf),
                                cont_email.strip().lower(), ctel_ok, ccel_ok, limpar_texto(cont_pai), limpar_texto(cont_mae),
                                limpar_texto(curso), int(carga_horaria), ini_ok, limpar_texto(dia_semana_curso),
                                limpar_texto(horario_curso), float(valor_total_cheio), float(valor_matricula),
                                int(qtd_parcelas), float(valor_parcela), int(dia_vencimento),
                                limpar_texto(origem), limpar_texto(suborigem),
                                data_hoje_cad, situacao, limpar_texto(observacao)
                            ))
                            novo_aluno_id = cursor.lastrowid

                            cursor.execute("""
                                INSERT INTO aluno_contratos (
                                    aluno_id, periodo_num, tipo_contrato, curso, carga_horaria,
                                    inicio_previsto, dia_semana_curso, horario_curso,
                                    valor_total_cheio, valor_matricula, qtd_parcelas, valor_parcela,
                                    dia_vencimento, data_contrato, status_contrato, observacao
                                ) VALUES (?, 1, 'MATRICULA INICIAL', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'VIGENTE', ?)
                            """, (
                                novo_aluno_id,
                                limpar_texto(curso), int(carga_horaria), ini_ok, limpar_texto(dia_semana_curso),
                                limpar_texto(horario_curso), float(valor_total_cheio), float(valor_matricula),
                                int(qtd_parcelas), float(valor_parcela), int(dia_vencimento),
                                data_hoje_cad, limpar_texto(observacao)
                            ))

                            registrar_log(user, "ALUNOS", "CADASTRO", f"CADASTROU ALUNO CÓD. {novo_aluno_id} - {nome_ok} (CURSO: {curso})")
                            st.success("ALUNO CADASTRADO COM SUCESSO!")
                        conn.commit()
                        st.rerun()
                    except Exception as e:
                        st.error(f"ERRO AO GRAVAR ALUNO: {e}")
                    finally:
                        conn.close()

        with b2:
            if dados.get("id"):
                num_p_btn = contrato_selecionado.get("periodo_num", 1) if contrato_selecionado else 1
                if st.button(f"📄 CONTRATO ({num_p_btn}º PER.)", use_container_width=True):
                    registrar_log(user, "CONTRATOS", "VISUALIZACAO DE CONTRATO", f"ABRIU CONTRATO ({num_p_btn}º PERÍODO) DO ALUNO CÓD. {dados['id']} - {dados['nome']}")
                    st.session_state.aluno_contrato_id = dados["id"]
                    st.session_state.aluno_contrato_periodo_id = contrato_selecionado.get("id") if contrato_selecionado else None
                    st.session_state.tela_atual = "contrato"
                    st.rerun()

        with b3:
            if dados.get("id"):
                if st.button("📑 DECLARAÇÕES", use_container_width=True):
                    registrar_log(user, "DECLARACOES", "ABERTURA", f"ABRIU TELA DE DECLARAÇÕES DO ALUNO CÓD. {dados['id']} - {dados['nome']}")
                    st.session_state.aluno_declaracao_id = dados["id"]
                    st.session_state.tela_atual = "declaracoes"
                    st.rerun()

        with b4:
            if dados.get("id"):
                if st.button("🗑️ EXCLUIR", use_container_width=True):
                    conn = conectar()
                    cursor = conn.cursor()
                    cursor.execute("DELETE FROM aluno_parcelas WHERE aluno_id = ?", (dados["id"],))
                    cursor.execute("DELETE FROM aluno_contratos WHERE aluno_id = ?", (dados["id"],))
                    cursor.execute("DELETE FROM turma_alunos WHERE aluno_id = ?", (dados["id"],))
                    cursor.execute("DELETE FROM alunos WHERE id = ?", (dados["id"],))
                    conn.commit()
                    conn.close()
                    registrar_log(user, "ALUNOS", "EXCLUSAO", f"EXCLUIU ALUNO CÓD. {dados['id']} - {dados.get('nome', '')}")
                    st.success("ALUNO EXCLUÍDO!")
                    st.rerun()

        with b5:
            if st.button("❌ LIMPAR / NOVO", use_container_width=True):
                st.rerun()