import streamlit as st
from datetime import datetime, timedelta
from database import conectar, registrar_log
from utils import limpar_texto, validar_e_formatar_data
from tela_feriados import obter_conjunto_datas_feriados

DIAS_SEMANA_MAP = {
    "SEGUNDA-FEIRA": 0,
    "TERCA-FEIRA": 1,
    "QUARTA-FEIRA": 2,
    "QUINTA-FEIRA": 3,
    "SEXTA-FEIRA": 4,
    "SABADO": 5,
}
LISTA_DIAS = list(DIAS_SEMANA_MAP.keys())

CURSOS_PADRAO = [
    "INFORMATICA",
    "INGLES",
    "LIBRAS",
    "GESTAO",
    "GESTAO ADMINISTRATIVA",
    "MONTAGEM E MANUTENCAO DE COMPUTADORES",
    "EXCEL AVANCADO",
    "OUTRO"
]

MODULOS_SUGERIDOS = {
    "INFORMATICA": [
        ("WINDOWS", 7),
        ("DIGITACAO", 5),
        ("WORD", 12),
        ("POWERPOINT", 6),
        ("EXCEL", 11),
    ],
    "GESTAO": [
        ("ASSISTENTE ADMINISTRATIVO", 7),
        ("ATENDIMENTO", 5),
        ("MARKETING E TELEMARKETING", 12),
        ("RECURSOS HUMANOS", 6),
        ("DEPARTAMENTO PESSOAL", 11),
    ],
    "GESTAO ADMINISTRATIVA": [
        ("ASSISTENTE ADMINISTRATIVO", 7),
        ("ATENDIMENTO", 5),
        ("MARKETING E TELEMARKETING", 12),
        ("RECURSOS HUMANOS", 6),
        ("DEPARTAMENTO PESSOAL", 11),
    ]
}


def garantir_colunas_historico_turmas():
    """Garante colunas extras de histórico de encerramento na tabela turmas sem afetar dados existentes."""
    if st.session_state.get("_colunas_turmas_ok"):
        return

    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(turmas)")
    colunas = [c[1] for c in cursor.fetchall()]
    if "data_conclusao" not in colunas:
        cursor.execute("ALTER TABLE turmas ADD COLUMN data_conclusao TEXT DEFAULT ''")
    if "observacao_encerramento" not in colunas:
        cursor.execute("ALTER TABLE turmas ADD COLUMN observacao_encerramento TEXT DEFAULT ''")
    # Padroniza eventuais turmas antigas marcadas como ENCERRADA para CONCLUIDA
    cursor.execute("UPDATE turmas SET status = 'CONCLUIDA' WHERE status = 'ENCERRADA'")
    conn.commit()
    st.session_state["_colunas_turmas_ok"] = True
    conn.close()


def gerar_cronograma_aulas(data_inicio_str, dia_semana_str, qtd_aulas=41):
    dt_atual = datetime.strptime(data_inicio_str, "%d/%m/%Y").date()
    alvo_weekday = DIAS_SEMANA_MAP.get(dia_semana_str, dt_atual.weekday())

    while dt_atual.weekday() != alvo_weekday:
        dt_atual += timedelta(days=1)

    feriados = obter_conjunto_datas_feriados()
    datas_validas = []

    while len(datas_validas) < qtd_aulas:
        if dt_atual not in feriados:
            datas_validas.append(dt_atual.strftime("%d/%m/%Y"))
        dt_atual += timedelta(days=7)

    data_termino = datas_validas[-1] if datas_validas else data_inicio_str
    return datas_validas, data_termino


def tela_turmas():
    garantir_colunas_historico_turmas()
    user = st.session_state.usuario_info

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("🏫 TELA 6 — CADASTRO DE TURMAS, ENTURMAÇÃO E HISTÓRICO")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.aluno_turma_id = None
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()

    aluno_vindo_id = st.session_state.get("aluno_turma_id")
    if aluno_vindo_id:
        conn = conectar()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nome, curso FROM alunos WHERE id = ?", (aluno_vindo_id,))
        al_vindo = cursor.fetchone()
        conn.close()
        if al_vindo:
            st.info(f"🎓 Aluno selecionado para enturmação: **CÓD. {al_vindo['id']} - {al_vindo['nome']}** (Curso: {al_vindo['curso'] or 'N/I'}). Selecione a turma abaixo e clique na aba **👥 ALUNOS DA TURMA**.")

    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT t.*, f.nome AS nome_instrutor
        FROM turmas t
        LEFT JOIN funcionarios f ON t.instrutor_id = f.id
        ORDER BY t.descricao
    """)
    lista_turmas = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT id, nome FROM funcionarios WHERE cargo = 'Professor' AND inativo = 0 ORDER BY nome")
    lista_professores = cursor.fetchall()

    f_col1, f_col2 = st.columns([2.2, 3.8])
    with f_col1:
        filtro_vis = st.radio(
            "📂 EXIBIR TURMAS:",
            ["ATIVAS / ADIADAS", "CONCLUÍDAS (HISTÓRICO)", "TODAS"],
            horizontal=True,
        )

    if filtro_vis == "ATIVAS / ADIADAS":
        turmas_filtradas = [t for t in lista_turmas if (t.get("status") or "ATIVA") != "CONCLUIDA"]
    elif filtro_vis == "CONCLUÍDAS (HISTÓRICO)":
        turmas_filtradas = [t for t in lista_turmas if (t.get("status") or "") == "CONCLUIDA"]
    else:
        turmas_filtradas = lista_turmas

    opcoes_turmas = ["➕ NOVA TURMA"] + [
        f"CÓD. {t['id']} - {t['descricao']} ({t['curso']} | {t['dia_semana']} {t['horario']}) [{t.get('status') or 'ATIVA'}]"
        for t in turmas_filtradas
    ]

    with f_col2:
        escolha = st.selectbox("🔍 LOCALIZAR TURMA (OU SELECIONE NOVA TURMA):", opcoes_turmas)

    dados = {}
    if escolha != "➕ NOVA TURMA":
        id_turma = int(escolha.split(" - ")[0].replace("CÓD. ", ""))
        cursor.execute("SELECT * FROM turmas WHERE id = ?", (id_turma,))
        row = cursor.fetchone()
        if row:
            dados = dict(row)
    conn.close()

    turma_concluida = (dados.get("status") == "CONCLUIDA")

    if turma_concluida:
        dt_conc_msg = dados.get("data_conclusao") or dados.get("data_termino") or "-"
        obs_conc_msg = f" | Obs.: {dados['observacao_encerramento']}" if dados.get("observacao_encerramento") else ""
        st.success(
            f"🏁 **TURMA CONCLUÍDA (HISTÓRICO PRESERVADO)** — Encerrada em **{dt_conc_msg}**{obs_conc_msg}. "
            "Todos os alunos, módulos, chamadas e notas permanecem salvos para consulta."
        )

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([1, 2.5, 2.2, 1.5])
        with c1:
            st.text_input("CÓDIGO", value=str(dados.get("id", "NOVO")), disabled=True)
        with c2:
            descricao = st.text_input("DESCRIÇÃO DA TURMA * (EX: OM 708)", value=dados.get("descricao", "") or "")
        with c3:
            curso_atual = dados.get("curso", "INFORMATICA")
            idx_curso = CURSOS_PADRAO.index(curso_atual) if curso_atual in CURSOS_PADRAO else 0
            curso = st.selectbox("CURSO *", CURSOS_PADRAO, index=idx_curso)
        with c4:
            status_op = ["ATIVA", "CONCLUIDA", "ADIADA"]
            st_atual = "CONCLUIDA" if dados.get("status") == "ENCERRADA" else (dados.get("status") or "ATIVA")
            idx_st = status_op.index(st_atual) if st_atual in status_op else 0
            status = st.selectbox("STATUS", status_op, index=idx_st)

        c5, c6, c7, c8 = st.columns([2.8, 1.5, 1.5, 1.5])
        with c5:
            mapa_prof = {"": None}
            for p in lista_professores:
                mapa_prof[f"CÓD. {p['id']} - {p['nome']}"] = p["id"]
            opcoes_prof = list(mapa_prof.keys())
            idx_prof = 0
            if dados.get("instrutor_id"):
                for i, k in enumerate(opcoes_prof):
                    if mapa_prof[k] == dados["instrutor_id"]:
                        idx_prof = i
                        break
            prof_escolhido = st.selectbox("INSTRUTOR (PROFESSOR)", opcoes_prof, index=idx_prof)
            instrutor_id = mapa_prof[prof_escolhido]
        with c6:
            sala = st.text_input("SALA / LAB", value=dados.get("sala", "") or "")
        with c7:
            vagas = st.number_input("VAGAS", min_value=1, max_value=100, value=int(dados.get("vagas") or 15), step=1)
        with c8:
            min_alunos = st.number_input("QTDE MÍN. ALUNOS", min_value=1, max_value=50, value=int(dados.get("min_alunos") or 8), step=1)

        c9, c10, c11, c12, c13, c14 = st.columns([1.8, 1.8, 1.3, 1.4, 1.1, 1.4])
        with c9:
            dia_atual = dados.get("dia_semana", "SABADO")
            idx_dia = LISTA_DIAS.index(dia_atual) if dia_atual in LISTA_DIAS else 0
            dia_semana = st.selectbox("DIA DA SEMANA *", LISTA_DIAS, index=idx_dia)
        with c10:
            horario = st.text_input("HORÁRIO * (EX: 08:00 AS 10:00)", value=dados.get("horario", "") or "")
        with c11:
            abertura_padrao = dados.get("data_abertura") or datetime.now().strftime("%d/%m/%Y")
            data_abertura = st.text_input("DATA ABERTURA", value=abertura_padrao, max_chars=10, placeholder="01/01/2000")
        with c12:
            data_inicio = st.text_input("DATA INÍCIO *", value=dados.get("data_inicio", "") or "", max_chars=10, placeholder="01/01/2000")
        with c13:
            qtd_aulas = st.number_input("Nº AULAS", min_value=1, max_value=120, value=int(dados.get("qtd_aulas") or 41), step=1)
        with c14:
            st.text_input("TÉRMINO PREVISTO", value=dados.get("data_termino", "AUTOMÁTICO") or "AUTOMÁTICO", disabled=True)

        b1, b2, b3, b4, _ = st.columns([1.3, 1.5, 1.3, 1.2, 1.7])
        with b1:
            if st.button("💾 GRAVAR TURMA", type="primary", use_container_width=True):
                erros = []
                desc_ok = limpar_texto(descricao)
                sala_ok = limpar_texto(sala)
                hor_ok = limpar_texto(horario)

                if not desc_ok or not hor_ok or not data_inicio.strip():
                    erros.append("Preencha os campos obrigatórios: DESCRIÇÃO, HORÁRIO e DATA INÍCIO.")

                va, ab_ok = validar_e_formatar_data(data_abertura)
                if not va:
                    erros.append(f"Data Abertura: {ab_ok}")

                vi, ini_ok = validar_e_formatar_data(data_inicio)
                if not vi or not ini_ok:
                    erros.append(f"Data Início: {ini_ok or 'Obrigatória'}")

                if erros:
                    for e in erros:
                        st.error(e)
                else:
                    datas_aula, term_ok = gerar_cronograma_aulas(ini_ok, dia_semana, int(qtd_aulas))
                    conn = conectar()
                    cursor = conn.cursor()
                    if dados.get("id"):
                        dt_conc_gravar = dados.get("data_conclusao") or ""
                        if status == "CONCLUIDA" and not dt_conc_gravar:
                            dt_conc_gravar = datetime.now().strftime("%d/%m/%Y")
                        elif status != "CONCLUIDA":
                            dt_conc_gravar = ""

                        cursor.execute("""
                            UPDATE turmas SET
                                descricao=?, curso=?, instrutor_id=?, sala=?, dia_semana=?, horario=?,
                                data_abertura=?, data_inicio=?, data_termino=?, qtd_aulas=?,
                                vagas=?, min_alunos=?, status=?, data_conclusao=?
                            WHERE id=?
                        """, (
                            desc_ok, curso, instrutor_id, sala_ok, dia_semana, hor_ok,
                            ab_ok, ini_ok, term_ok, int(qtd_aulas),
                            int(vagas), int(min_alunos), status, dt_conc_gravar, dados["id"]
                        ))
                        registrar_log(user, "TURMAS", "ALTERACAO", f"ATUALIZOU TURMA CÓD. {dados['id']} - {desc_ok} ({curso} | STATUS: {status})")
                        st.success(f"TURMA ATUALIZADA! TÉRMINO PREVISTO: {term_ok} ({len(datas_aula)} AULAS).")
                    else:
                        dt_conc_gravar = datetime.now().strftime("%d/%m/%Y") if status == "CONCLUIDA" else ""
                        cursor.execute("""
                            INSERT INTO turmas (
                                descricao, curso, instrutor_id, sala, dia_semana, horario,
                                data_abertura, data_inicio, data_termino, qtd_aulas,
                                vagas, min_alunos, status, data_conclusao
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (
                            desc_ok, curso, instrutor_id, sala_ok, dia_semana, hor_ok,
                            ab_ok, ini_ok, term_ok, int(qtd_aulas),
                            int(vagas), int(min_alunos), status, dt_conc_gravar
                        ))
                        nova_turma_id = cursor.lastrowid
                        if curso in MODULOS_SUGERIDOS:
                            for idx_m, (nome_m, q_m) in enumerate(MODULOS_SUGERIDOS[curso], start=1):
                                cursor.execute("""
                                    INSERT INTO turma_modulos (turma_id, ordem, nome_modulo, qtd_aulas)
                                    VALUES (?, ?, ?, ?)
                                """, (nova_turma_id, idx_m, nome_m, q_m))
                        registrar_log(user, "TURMAS", "CADASTRO", f"CRIOU TURMA CÓD. {nova_turma_id} - {desc_ok} ({curso} | INÍCIO: {ini_ok})")
                        st.success(f"TURMA CRIADA COM SUCESSO! TÉRMINO PREVISTO: {term_ok}.")
                    conn.commit()
                    conn.close()
                    st.rerun()

        with b2:
            if dados.get("id"):
                if not turma_concluida:
                    chave_fin_panel = f"abrir_fin_turma_{dados['id']}"
                    if chave_fin_panel not in st.session_state:
                        st.session_state[chave_fin_panel] = False
                    if st.button("🏁 FINALIZAR TURMA", use_container_width=True, key=f"btn_top_fin_{dados['id']}"):
                        st.session_state[chave_fin_panel] = not st.session_state[chave_fin_panel]
                else:
                    if st.button("🔓 REABRIR TURMA", use_container_width=True, key=f"btn_top_reabrir_{dados['id']}"):
                        conn = conectar()
                        cursor = conn.cursor()
                        cursor.execute("""
                            UPDATE turmas SET status = 'ATIVA', data_conclusao = ''
                            WHERE id = ?
                        """, (dados["id"],))
                        conn.commit()
                        conn.close()
                        registrar_log(user, "TURMAS", "REABERTURA DE TURMA", f"REABRIU TURMA CÓD. {dados['id']} - {dados.get('descricao', '')}")
                        st.success("TURMA REABERTA COMO ATIVA!")
                        st.rerun()

        with b3:
            if dados.get("id") and st.button("🗑️ EXCLUIR TURMA", use_container_width=True):
                conn = conectar()
                cursor = conn.cursor()
                cursor.execute("DELETE FROM turma_alunos WHERE turma_id = ?", (dados["id"],))
                cursor.execute("DELETE FROM turma_modulos WHERE turma_id = ?", (dados["id"],))
                cursor.execute("DELETE FROM turmas WHERE id = ?", (dados["id"],))
                conn.commit()
                conn.close()
                registrar_log(user, "TURMAS", "EXCLUSAO", f"EXCLUIU TURMA CÓD. {dados['id']} - {dados.get('descricao', '')}")
                st.success("TURMA EXCLUÍDA!")
                st.rerun()

        with b4:
            if st.button("❌ CANCELAR", use_container_width=True):
                st.rerun()

        # Painel rápido de Finalização de Turma (quando acionado pelo botão Finalizar Turma)
        if dados.get("id") and not turma_concluida and st.session_state.get(f"abrir_fin_turma_{dados['id']}", False):
            st.divider()
            with st.container(border=True):
                st.markdown(f"#### 🏁 FINALIZAR TURMA **{dados['descricao']}** (MANTER HISTÓRICO)")
                st.caption("Ao finalizar, a turma passa para o histórico de turmas concluídas sem apagar alunos, chamadas ou notas.")

                fc1, fc2, fc3 = st.columns([1.4, 2.6, 2.5])
                with fc1:
                    dt_fim_sug = datetime.now().strftime("%d/%m/%Y")
                    dt_conclusao_input = st.text_input(
                        "DATA DE CONCLUSÃO *",
                        value=dt_fim_sug,
                        max_chars=10,
                        key=f"dt_conc_{dados['id']}"
                    )
                with fc2:
                    acao_alunos_fim = st.selectbox(
                        "SITUAÇÃO DOS ALUNOS DA TURMA APÓS FINALIZAR:",
                        [
                            "MANTER ALUNOS COMO 'ATIVO' (EX: INGLÊS / LIBRAS PARA RENOVAÇÃO)",
                            "MARCAR ALUNOS COMO 'CONCLUÍDO' (FIM DE CURSO COMPLETO)"
                        ],
                        key=f"acao_al_fim_{dados['id']}"
                    )
                with fc3:
                    obs_encerramento_input = st.text_input(
                        "OBSERVAÇÃO DO ENCERRAMENTO (OPCIONAL)",
                        placeholder="EX: MODULO ENCERRADO COM SUCESSO",
                        key=f"obs_conc_{dados['id']}"
                    )

                fb1, fb2, _ = st.columns([1.6, 1.2, 3.2])
                with fb1:
                    if st.button("✅ CONFIRMAR FINALIZAÇÃO", type="primary", use_container_width=True, key=f"conf_fin_{dados['id']}"):
                        v_dc, dc_ok = validar_e_formatar_data(dt_conclusao_input)
                        if not v_dc or not dc_ok:
                            st.error("Informe uma Data de Conclusão válida (DD/MM/AAAA).")
                        else:
                            obs_ok = limpar_texto(obs_encerramento_input)
                            conn_f = conectar()
                            cur_f = conn_f.cursor()

                            cur_f.execute("""
                                UPDATE turmas
                                SET status = 'CONCLUIDA', data_conclusao = ?, observacao_encerramento = ?
                                WHERE id = ?
                            """, (dc_ok, obs_ok, dados["id"]))

                            alterou_alunos_txt = "ALUNOS MANTIDOS COMO ATIVOS"
                            if acao_alunos_fim.startswith("MARCAR ALUNOS COMO 'CONCLUÍDO'"):
                                cur_f.execute("""
                                    UPDATE alunos
                                    SET situacao = 'CONCLUÍDO'
                                    WHERE id IN (SELECT aluno_id FROM turma_alunos WHERE turma_id = ?)
                                """, (dados["id"],))
                                alterou_alunos_txt = "ALUNOS MARCADOS COMO CONCLUÍDO"

                            conn_f.commit()
                            conn_f.close()

                            registrar_log(
                                user,
                                "TURMAS",
                                "FINALIZACAO DE TURMA",
                                f"FINALIZOU TURMA CÓD. {dados['id']} - {dados['descricao']} EM {dc_ok} ({alterou_alunos_txt})"
                            )
                            st.session_state[f"abrir_fin_turma_{dados['id']}"] = False
                            st.success(f"TURMA {dados['descricao']} FINALIZADA COM SUCESSO! HISTÓRICO PRESERVADO.")
                            st.rerun()
                with fb2:
                    if st.button("FECHAR", use_container_width=True, key=f"fechar_fin_{dados['id']}"):
                        st.session_state[f"abrir_fin_turma_{dados['id']}"] = False
                        st.rerun()

    if dados.get("id"):
        aba_alunos, aba_transferir, aba_cronograma, aba_modulos, aba_adiar = st.tabs([
            "👥 ALUNOS DA TURMA (HISTÓRICO / INCLUIR)",
            "🔄 TRANSFERIR ALUNO DE TURMA",
            "📅 CRONOGRAMA DAS AULAS",
            "📚 MÓDULOS DO CURSO",
            "⏩ ADIAR TURMA"
        ])

        conn = conectar()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nome, cpf, celular FROM alunos WHERE situacao = 'ATIVO' ORDER BY nome")
        todos_ativos = cursor.fetchall()

        cursor.execute("""
            SELECT ta.id AS vinculo_id, a.id AS aluno_id, a.nome, a.celular, a.situacao AS situacao_aluno, ta.data_inclusao
            FROM turma_alunos ta
            JOIN alunos a ON ta.aluno_id = a.id
            WHERE ta.turma_id = ?
            ORDER BY a.nome
        """, (dados["id"],))
        matriculados = [dict(r) for r in cursor.fetchall()]
        conn.close()

        # ==========================================
        # ABA 1: ALUNOS DA TURMA
        # ==========================================
        with aba_alunos:
            ids_ja_na_turma = {m["aluno_id"] for m in matriculados}
            disponiveis = [a for a in todos_ativos if a["id"] not in ids_ja_na_turma]

            st.markdown(f"**VAGAS OCUPADAS:** `{len(matriculados)} / {dados['vagas']}`")

            if turma_concluida:
                st.info("🔒 Esta turma está **CONCLUÍDA**. Abaixo está o histórico dos alunos que cursaram esta turma (para alterar alunos, clique em **🔓 REABRIR TURMA**).")
            elif disponiveis:
                opcoes_al = [f"CÓD. {a['id']} - {a['nome']} ({a['celular'] or 'SEM CEL.'})" for a in disponiveis]
                idx_al_pre = 0
                if aluno_vindo_id:
                    for i, op in enumerate(opcoes_al):
                        if op.startswith(f"CÓD. {aluno_vindo_id} - "):
                            idx_al_pre = i
                            break

                ca1, ca2 = st.columns([4, 1.5])
                with ca1:
                    al_sel = st.selectbox("SELECIONE O ALUNO PARA INCLUIR NESTA TURMA:", opcoes_al, index=idx_al_pre)
                with ca2:
                    st.markdown("<br>", unsafe_allow_html=True)
                    if st.button("➕ INCLUIR NA TURMA", type="primary", use_container_width=True):
                        id_al_add = int(al_sel.split(" - ")[0].replace("CÓD. ", ""))
                        nome_al_add = al_sel.split(" - ")[1].split(" (")[0]
                        conn = conectar()
                        cursor = conn.cursor()
                        cursor.execute("""
                            INSERT INTO turma_alunos (turma_id, aluno_id, data_inclusao)
                            VALUES (?, ?, ?)
                        """, (dados["id"], id_al_add, datetime.now().strftime("%d/%m/%Y")))
                        conn.commit()
                        conn.close()
                        registrar_log(user, "TURMAS", "ENTURMACAO", f"INCLUIU ALUNO CÓD. {id_al_add} ({nome_al_add}) NA TURMA {dados['descricao']}")
                        st.session_state.aluno_turma_id = None
                        st.success("ALUNO INCLUÍDO NA TURMA!")
                        st.rerun()
            else:
                st.info("Todos os alunos ativos já estão nesta turma ou não há alunos ativos cadastrados.")

            st.divider()
            if not matriculados:
                st.warning("Nenhum aluno incluído nesta turma ainda.")
            else:
                for idx_n, m in enumerate(matriculados, start=1):
                    cm1, cm2, cm3, cm4 = st.columns([0.6, 3.5, 1.8, 1.1])
                    with cm1:
                        st.write(f"**{idx_n:02d}**")
                    with cm2:
                        st.write(f"{m['nome']} (Cód. {m['aluno_id']}) — *[{m.get('situacao_aluno') or 'ATIVO'}]*")
                    with cm3:
                        st.write(f"📱 {m['celular'] or '-'}")
                    with cm4:
                        if not turma_concluida:
                            if st.button("REMOVER", key=f"rem_al_{m['vinculo_id']}", use_container_width=True):
                                conn = conectar()
                                cursor = conn.cursor()
                                cursor.execute("DELETE FROM turma_alunos WHERE id = ?", (m["vinculo_id"],))
                                conn.commit()
                                conn.close()
                                registrar_log(user, "TURMAS", "REMOCAO DE ALUNO", f"REMOVEU ALUNO CÓD. {m['aluno_id']} ({m['nome']}) DA TURMA {dados['descricao']}")
                                st.rerun()
                        else:
                            st.caption("HISTÓRICO")

        # ==========================================
        # ABA 2: TRANSFERIR ALUNO DE TURMA (COM HISTÓRICO COMPLETO)
        # ==========================================
        with aba_transferir:
            st.markdown(f"#### 🔄 TRANSFERÊNCIA DE ALUNO DA TURMA **{dados['descricao']}** (INÍCIO: **{dados['data_inicio']}**)")
            st.caption("Transfere o aluno para outra turma levando automaticamente todas as presenças, faltas, justificativas e notas já lançadas no Diário de Classe.")

            outras_turmas = [t for t in lista_turmas if t["id"] != dados["id"] and t["status"] == "ATIVA"]

            if turma_concluida:
                st.info("🔒 Esta turma já foi **CONCLUÍDA**. Para matricular um aluno desta turma em um novo período/turma sem apagar o histórico dela, inclua o aluno diretamente na nova turma pela aba **👥 ALUNOS DA TURMA**.")
            elif not matriculados:
                st.info("Não há alunos matriculados nesta turma para transferir.")
            elif not outras_turmas:
                st.warning("Não há outras turmas ativas cadastradas para receber a transferência.")
            else:
                ct1, ct2 = st.columns(2)
                with ct1:
                    mapa_al_transf = {
                        f"CÓD. {m['aluno_id']} - {m['nome']}": m
                        for m in matriculados
                    }
                    al_transf_label = st.selectbox(
                        "1️⃣ SELECIONE O ALUNO A SER TRANSFERIDO:",
                        list(mapa_al_transf.keys()),
                        key=f"sel_al_transf_{dados['id']}"
                    )
                    al_transf = mapa_al_transf[al_transf_label]

                with ct2:
                    mapa_turma_dest = {
                        f"CÓD. {t['id']} - {t['descricao']} ({t['curso']} | {t['dia_semana']} {t['horario']} | Início: {t['data_inicio']})": t
                        for t in outras_turmas
                    }
                    turma_dest_label = st.selectbox(
                        "2️⃣ SELECIONE A TURMA DE DESTINO:",
                        list(mapa_turma_dest.keys()),
                        key=f"sel_dest_transf_{dados['id']}"
                    )
                    turma_dest = mapa_turma_dest[turma_dest_label]

                dt_orig = datetime.strptime(dados["data_inicio"], "%d/%m/%Y").date()
                dt_dest = datetime.strptime(turma_dest["data_inicio"], "%d/%m/%Y").date()
                diff_dias = abs((dt_dest - dt_orig).days)

                conn_chk = conectar()
                cur_chk = conn_chk.cursor()
                cur_chk.execute("SELECT COUNT(*) FROM turma_alunos WHERE turma_id = ?", (turma_dest["id"],))
                ocupadas_dest = cur_chk.fetchone()[0]

                cur_chk.execute("SELECT COUNT(*) FROM turma_alunos WHERE turma_id = ? AND aluno_id = ?", (turma_dest["id"], al_transf["aluno_id"]))
                ja_esta_no_destino = cur_chk.fetchone()[0] > 0

                cur_chk.execute("SELECT COUNT(*) FROM diario_frequencia WHERE turma_id = ? AND aluno_id = ?", (dados["id"], al_transf["aluno_id"]))
                qtd_freq_aluno = cur_chk.fetchone()[0]

                cur_chk.execute("SELECT COUNT(*) FROM diario_notas WHERE turma_id = ? AND aluno_id = ?", (dados["id"], al_transf["aluno_id"]))
                qtd_notas_aluno = cur_chk.fetchone()[0]
                conn_chk.close()

                datas_dest, _ = gerar_cronograma_aulas(turma_dest["data_inicio"], turma_dest["dia_semana"], int(turma_dest["qtd_aulas"]))
                hoje_date = datetime.now().date()
                aulas_passadas_dest = sum(
                    1 for d in datas_dest
                    if datetime.strptime(d, "%d/%m/%Y").date() < hoje_date
                )

                with st.container(border=True):
                    comp1, comp2 = st.columns(2)
                    with comp1:
                        st.markdown(f"**📤 ORIGEM:** `{dados['descricao']}` ({dados['curso']})")
                        st.write(f"• Dia/Horário: **{dados['dia_semana']} — {dados['horario']}**")
                        st.write(f"• Início: **{dados['data_inicio']}** | Término: **{dados.get('data_termino') or '-'}**")
                        st.write(f"• Histórico do aluno: **{qtd_freq_aluno}** lançamento(s) de frequência e **{qtd_notas_aluno}** registro(s) de nota.")
                    with comp2:
                        st.markdown(f"**📥 DESTINO:** `{turma_dest['descricao']}` ({turma_dest['curso']})")
                        st.write(f"• Dia/Horário: **{turma_dest['dia_semana']} — {turma_dest['horario']}**")
                        st.write(f"• Início: **{turma_dest['data_inicio']}** | Término: **{turma_dest.get('data_termino') or '-'}**")
                        st.write(f"• Vagas: **{ocupadas_dest} / {turma_dest['vagas']}** | Aulas já ocorridas até hoje: **{aulas_passadas_dest}**")

                precisa_confirmar_alerta = False
                mensagens_alerta = []

                if diff_dias > 14:
                    precisa_confirmar_alerta = True
                    mensagens_alerta.append(
                        f"**DIFERENÇA GRANDE DE INÍCIO ({diff_dias} dias):** A turma **{dados['descricao']}** iniciou em **{dados['data_inicio']}**, enquanto a turma **{turma_dest['descricao']}** iniciou em **{turma_dest['data_inicio']}** (já ocorreram **{aulas_passadas_dest}** aula(s) na turma de destino)."
                    )

                if limpar_texto(dados["curso"]) != limpar_texto(turma_dest["curso"]):
                    precisa_confirmar_alerta = True
                    mensagens_alerta.append(
                        f"**CURSOS DIFERENTES:** Origem é **{dados['curso']}** e Destino é **{turma_dest['curso']}**."
                    )

                if ocupadas_dest >= int(turma_dest["vagas"]):
                    precisa_confirmar_alerta = True
                    mensagens_alerta.append(
                        f"**TURMA DE DESTINO LOTADA:** Já possui **{ocupadas_dest}/{turma_dest['vagas']}** vagas ocupadas."
                    )

                if ja_esta_no_destino:
                    st.error(f"⛔ O aluno **{al_transf['nome']}** já está matriculado na turma de destino **{turma_dest['descricao']}**!")
                else:
                    confirmado_transferir = True
                    if precisa_confirmar_alerta:
                        for msg_al in mensagens_alerta:
                            st.warning(f"⚠️ {msg_al}")
                        confirmado_transferir = st.checkbox(
                            "Estou ciente da diferença de cronograma/turma e desejo transferir o aluno mesmo assim.",
                            key=f"chk_conf_transf_{dados['id']}_{turma_dest['id']}"
                        )

                    if st.button(
                        f"🔄 CONFIRMAR TRANSFERÊNCIA PARA {turma_dest['descricao']}",
                        type="primary",
                        disabled=not confirmado_transferir,
                        key=f"btn_exec_transf_{dados['id']}"
                    ):
                        conn_tr = conectar()
                        cur_tr = conn_tr.cursor()
                        try:
                            cur_tr.execute(
                                "DELETE FROM turma_alunos WHERE turma_id = ? AND aluno_id = ?",
                                (dados["id"], al_transf["aluno_id"])
                            )
                            cur_tr.execute("""
                                INSERT INTO turma_alunos (turma_id, aluno_id, data_inclusao)
                                VALUES (?, ?, ?)
                            """, (turma_dest["id"], al_transf["aluno_id"], datetime.now().strftime("%d/%m/%Y")))

                            cur_tr.execute("""
                                SELECT aula_num, data_aula, status
                                FROM diario_frequencia
                                WHERE turma_id = ? AND aluno_id = ?
                                ORDER BY aula_num
                            """, (dados["id"], al_transf["aluno_id"]))
                            freqs_antigas = cur_tr.fetchall()

                            cur_tr.execute(
                                "DELETE FROM diario_frequencia WHERE turma_id = ? AND aluno_id = ?",
                                (turma_dest["id"], al_transf["aluno_id"])
                            )
                            for fr in freqs_antigas:
                                num_aula = fr["aula_num"]
                                nova_data_aula = datas_dest[num_aula - 1] if 1 <= num_aula <= len(datas_dest) else fr["data_aula"]
                                cur_tr.execute("""
                                    INSERT INTO diario_frequencia (turma_id, aluno_id, aula_num, data_aula, status)
                                    VALUES (?, ?, ?, ?, ?)
                                """, (turma_dest["id"], al_transf["aluno_id"], num_aula, nova_data_aula, fr["status"]))

                            cur_tr.execute(
                                "DELETE FROM diario_frequencia WHERE turma_id = ? AND aluno_id = ?",
                                (dados["id"], al_transf["aluno_id"])
                            )

                            cur_tr.execute("""
                                SELECT modulo_nome, prova, recuperacao, segunda_chamada
                                FROM diario_notas
                                WHERE turma_id = ? AND aluno_id = ?
                            """, (dados["id"], al_transf["aluno_id"]))
                            notas_antigas = cur_tr.fetchall()

                            cur_tr.execute(
                                "DELETE FROM diario_notas WHERE turma_id = ? AND aluno_id = ?",
                                (turma_dest["id"], al_transf["aluno_id"])
                            )
                            for nt in notas_antigas:
                                cur_tr.execute("""
                                    INSERT INTO diario_notas (turma_id, aluno_id, modulo_nome, prova, recuperacao, segunda_chamada)
                                    VALUES (?, ?, ?, ?, ?, ?)
                                """, (
                                    turma_dest["id"],
                                    al_transf["aluno_id"],
                                    nt["modulo_nome"],
                                    nt["prova"],
                                    nt["recuperacao"],
                                    nt["segunda_chamada"]
                                ))

                            cur_tr.execute(
                                "DELETE FROM diario_notas WHERE turma_id = ? AND aluno_id = ?",
                                (dados["id"], al_transf["aluno_id"])
                            )

                            conn_tr.commit()

                            registrar_log(
                                user,
                                "TURMAS",
                                "TRANSFERENCIA DE ALUNO",
                                f"TRANSFERIU ALUNO CÓD. {al_transf['aluno_id']} ({al_transf['nome']}) DA TURMA {dados['descricao']} PARA {turma_dest['descricao']} "
                                f"(DIFERENÇA DE INÍCIO: {diff_dias} DIAS | FREQUÊNCIAS MIGRADAS: {len(freqs_antigas)} | NOTAS MIGRADAS: {len(notas_antigas)})"
                            )
                            st.success(
                                f"✅ ALUNO **{al_transf['nome']}** TRANSFERIDO PARA **{turma_dest['descricao']}** COM TODO O HISTÓRICO DE PRESENÇA E NOTAS!"
                            )
                            st.rerun()
                        except Exception as e:
                            conn_tr.rollback()
                            st.error(f"ERRO AO TRANSFERIR ALUNO: {e}")
                        finally:
                            conn_tr.close()

        # ==========================================
        # ABA 3: CRONOGRAMA DAS AULAS
        # ==========================================
        with aba_cronograma:
            datas_calc, term_calc = gerar_cronograma_aulas(dados["data_inicio"], dados["dia_semana"], int(dados["qtd_aulas"]))
            st.success(f"📅 Total de **{len(datas_calc)} aulas** calculadas (já descontando feriados e recessos) — Término em **{term_calc}**.")
            cols_grade = st.columns(5)
            for i, dt_str in enumerate(datas_calc):
                with cols_grade[i % 5]:
                    st.write(f"**Aula {i+1:02d}:** {dt_str}")

        # ==========================================
        # ABA 4: MÓDULOS DO CURSO
        # ==========================================
        with aba_modulos:
            st.caption("Defina os módulos e a quantidade de aulas de cada um para organizar o cabeçalho do Diário de Classe.")
            conn = conectar()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM turma_modulos WHERE turma_id = ? ORDER BY ordem", (dados["id"],))
            mods = cursor.fetchall()
            conn.close()

            if not turma_concluida:
                cm_1, cm_2, cm_3, cm_4 = st.columns([1, 3, 1.3, 1.2])
                with cm_1:
                    nova_ordem = st.number_input("ORDEM", min_value=1, max_value=30, value=len(mods) + 1)
                with cm_2:
                    novo_mod = st.text_input("NOME DO MÓDULO (EX: EXCEL)")
                with cm_3:
                    qtd_mod = st.number_input("QTD. AULAS", min_value=1, max_value=60, value=6)
                with cm_4:
                    st.markdown("<br>", unsafe_allow_html=True)
                    if st.button("➕ ADD MÓDULO", use_container_width=True):
                        if novo_mod.strip():
                            mod_ok = limpar_texto(novo_mod)
                            conn = conectar()
                            cursor = conn.cursor()
                            cursor.execute("""
                                INSERT INTO turma_modulos (turma_id, ordem, nome_modulo, qtd_aulas)
                                VALUES (?, ?, ?, ?)
                            """, (dados["id"], int(nova_ordem), mod_ok, int(qtd_mod)))
                            conn.commit()
                            conn.close()
                            registrar_log(user, "TURMAS", "MODULO ADICIONADO", f"ADICIONOU MÓDULO {mod_ok} ({qtd_mod} AULAS) NA TURMA {dados['descricao']}")
                            st.rerun()

            if mods:
                soma_aulas_mod = sum(m["qtd_aulas"] for m in mods)
                st.write(f"**Soma de aulas nos módulos:** `{soma_aulas_mod}` / `{dados['qtd_aulas']}` aulas da turma.")
                for m in mods:
                    row_m1, row_m2, row_m3, row_m4 = st.columns([1, 3, 1.5, 1])
                    with row_m1:
                        st.write(f"#{m['ordem']}")
                    with row_m2:
                        st.write(f"**{m['nome_modulo']}**")
                    with row_m3:
                        st.write(f"{m['qtd_aulas']} aulas")
                    with row_m4:
                        if not turma_concluida and st.button("🗑️", key=f"del_mod_{m['id']}"):
                            conn = conectar()
                            cursor = conn.cursor()
                            cursor.execute("DELETE FROM turma_modulos WHERE id = ?", (m["id"],))
                            conn.commit()
                            conn.close()
                            registrar_log(user, "TURMAS", "MODULO REMOVIDO", f"REMOVEU MÓDULO {m['nome_modulo']} DA TURMA {dados['descricao']}")
                            st.rerun()

        # ==========================================
        # ABA 5: ADIAR TURMA
        # ==========================================
        with aba_adiar:
            st.markdown("#### ⏩ ADIAR INÍCIO DA TURMA")
            st.write(f"Data de início atual: **{dados['data_inicio']}** | Término atual: **{dados['data_termino']}**")
            if turma_concluida:
                st.info("🔒 Esta turma está **CONCLUÍDA** e não pode ser adiada.")
            else:
                ca_1, ca_2 = st.columns([2, 1.5])
                with ca_1:
                    nova_data_ini = st.text_input("NOVA DATA DE INÍCIO", placeholder="01/01/2000", max_chars=10)
                with ca_2:
                    st.markdown("<br>", unsafe_allow_html=True)
                    if st.button("📅 CONFIRMAR ADIAMENTO", type="primary", use_container_width=True):
                        v_adiar, nova_ini_ok = validar_e_formatar_data(nova_data_ini)
                        if not v_adiar or not nova_ini_ok:
                            st.error("Informe uma data válida no padrão 01/01/2000.")
                        else:
                            _, novo_term = gerar_cronograma_aulas(nova_ini_ok, dados["dia_semana"], int(dados["qtd_aulas"]))
                            conn = conectar()
                            cursor = conn.cursor()
                            cursor.execute("""
                                UPDATE turmas SET data_inicio = ?, data_termino = ?, status = 'ATIVA'
                                WHERE id = ?
                            """, (nova_ini_ok, novo_term, dados["id"]))
                            conn.commit()
                            conn.close()
                            registrar_log(user, "TURMAS", "ADIAMENTO DE TURMA", f"ADIOU TURMA {dados['descricao']} PARA {nova_ini_ok} (NOVO TÉRMINO: {novo_term})")
                            st.success(f"TURMA ADIADA PARA {nova_ini_ok}! NOVO TÉRMINO: {novo_term}.")
                            st.rerun()