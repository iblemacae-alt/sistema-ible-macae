import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime
from database import conectar, registrar_log
from utils import limpar_texto

OPCOES_IR_PROFESSOR = [
    "01. FALTOU A 1ª AULA",
    "03. DUAS FALTAS OU MAIS (AULAS DIAS)",
    "04. FALTAS INTERCALADAS",
    "06. EXERCÍCIOS EM ATRASO",
    "07. EM DÉBITO COM PROVAS",
    "08. BAIXA PARTICIPAÇÃO",
    "09. DESNIVELADO",
    "10. NÃO POSSUI LIVRO DIDÁTICO",
    "11. INDISCIPLINA",
]


def tela_rpi_professor():
    user = st.session_state.usuario_info
    cargo = user["cargo"]

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("🚨 IRREGULARIDADES - IR (PROFESSOR)")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()

    conn = conectar()
    cursor = conn.cursor()

    # Busca apenas as turmas ativas do próprio professor (ou todas se for Administrador)
    if cargo == "Professor":
        cursor.execute("""
            SELECT t.id, t.descricao, t.curso, t.dia_semana, t.horario, f.nome AS nome_professor
            FROM turmas t
            LEFT JOIN funcionarios f ON t.instrutor_id = f.id
            WHERE t.instrutor_id = ? AND t.status = 'ATIVA'
            ORDER BY t.descricao
        """, (user["id"],))
    else:
        cursor.execute("""
            SELECT t.id, t.descricao, t.curso, t.dia_semana, t.horario, f.nome AS nome_professor
            FROM turmas t
            LEFT JOIN funcionarios f ON t.instrutor_id = f.id
            WHERE t.status = 'ATIVA'
            ORDER BY t.descricao
        """)
    turmas_prof = [dict(r) for r in cursor.fetchall()]

    if not turmas_prof:
        conn.close()
        st.warning("Você ainda não possui turmas ativas vinculadas ao seu cadastro.")
        return

    # Busca todos os alunos ativos das turmas desse professor
    ids_turmas = [t["id"] for t in turmas_prof]
    placeholders = ",".join("?" for _ in ids_turmas)
    cursor.execute(f"""
        SELECT ta.turma_id, t.descricao AS turma_desc, t.curso, t.dia_semana, t.horario,
               a.id AS aluno_id, a.nome AS aluno_nome
        FROM turma_alunos ta
        JOIN turmas t ON ta.turma_id = t.id
        JOIN alunos a ON ta.aluno_id = a.id
        WHERE ta.turma_id IN ({placeholders}) AND a.situacao = 'ATIVO'
        ORDER BY t.descricao, a.nome
    """, ids_turmas)
    vinculos_alunos = [dict(r) for r in cursor.fetchall()]
    conn.close()

    if not vinculos_alunos:
        st.info("Não há alunos ativos enturmados nas suas turmas no momento.")
        return

    # ==========================================
    # BLOCO 1: PESQUISAR ALUNO E LANÇAR IRREGULARIDADES
    # ==========================================
    with st.container(border=True):
        st.markdown("#### ➕ REGISTRAR IRREGULARIDADE DO ALUNO")

        f1, f2 = st.columns([1.8, 2.8])
        with f1:
            opcoes_filtro_t = ["TODAS AS MINHAS TURMAS"] + [
                f"CÓD. {t['id']} - {t['descricao']} ({t['curso']})"
                for t in turmas_prof
            ]
            turma_filtro_sel = st.selectbox("🏫 FILTRAR POR TURMA:", opcoes_filtro_t)

        alunos_filtrados = vinculos_alunos
        if turma_filtro_sel != "TODAS AS MINHAS TURMAS":
            id_t_sel = int(turma_filtro_sel.split(" - ")[0].replace("CÓD. ", ""))
            alunos_filtrados = [v for v in vinculos_alunos if v["turma_id"] == id_t_sel]

        with f2:
            if not alunos_filtrados:
                st.warning("Nenhum aluno nesta turma.")
                return
            mapa_alunos = {
                f"{v['aluno_nome']} (Cód. {v['aluno_id']}) — Turma: {v['turma_desc']} ({v['curso']})": v
                for v in alunos_filtrados
            }
            aluno_sel_label = st.selectbox("🎓 PESQUISAR / SELECIONAR ALUNO:", list(mapa_alunos.keys()))
            vinculo_sel = mapa_alunos[aluno_sel_label]

        st.markdown("**SELECIONE UMA OU MAIS IRREGULARIDADES OBSERVADAS:**")

        with st.form(f"form_ir_prof_{vinculo_sel['turma_id']}_{vinculo_sel['aluno_id']}"):
            c_col1, c_col2, c_col3 = st.columns(3)
            marcadas = []
            for idx_op, texto_op in enumerate(OPCOES_IR_PROFESSOR):
                col_destino = [c_col1, c_col2, c_col3][idx_op % 3]
                if col_destino.checkbox(texto_op, key=f"chk_ir_{vinculo_sel['turma_id']}_{vinculo_sel['aluno_id']}_{idx_op}"):
                    marcadas.append(texto_op)

            obs_ir = st.text_input(
                "OBSERVAÇÃO COMPLEMENTAR (OPCIONAL):",
                placeholder="Ex: Aluno sem apostila desde a aula passada ou aguardando prova substitutiva..."
            )

            if st.form_submit_button("💾 SALVAR IRREGULARIDADE NO RPI", type="primary"):
                if not marcadas:
                    st.error("Selecione pelo menos uma opção de irregularidade antes de salvar.")
                else:
                    texto_ir = " | ".join(marcadas)
                    obs_ok = limpar_texto(obs_ir)
                    dt_hoje = datetime.now().strftime("%d/%m/%Y")

                    conn_ins = conectar()
                    cur_ins = conn_ins.cursor()
                    cur_ins.execute("""
                        INSERT INTO rpi_professor (data_registro, professor_id, turma_id, aluno_id, irregularidades, observacao)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        dt_hoje,
                        user["id"],
                        vinculo_sel["turma_id"],
                        vinculo_sel["aluno_id"],
                        texto_ir,
                        obs_ok
                    ))
                    conn_ins.commit()
                    conn_ins.close()

                    registrar_log(
                        user,
                        "RPI PROFESSOR",
                        "REGISTRO DE IRREGULARIDADE",
                        f"LANÇOU IR PARA ALUNO {vinculo_sel['aluno_nome']} (TURMA {vinculo_sel['turma_desc']}): {texto_ir}"
                    )
                    st.success(f"IRREGULARIDADE REGISTRADA PARA **{vinculo_sel['aluno_nome']}** E ENVIADA PARA O RPI DA SECRETARIA!")
                    st.rerun()

    # ==========================================
    # BLOCO 2: HISTÓRICO DE IRREGULARIDADES LANÇADAS PELO PROFESSOR
    # ==========================================
    st.divider()
    st.markdown("#### 📋 IRREGULARIDADES REGISTRADAS NAS SUAS TURMAS")

    conn_h = conectar()
    cur_h = conn_h.cursor()
    cur_h.execute(f"""
        SELECT r.id, r.data_registro, r.irregularidades, r.observacao,
               a.id AS aluno_id, a.nome AS aluno_nome,
               t.descricao AS turma_desc, t.curso,
               f.nome AS professor_nome
        FROM rpi_professor r
        JOIN alunos a ON r.aluno_id = a.id
        JOIN turmas t ON r.turma_id = t.id
        LEFT JOIN funcionarios f ON r.professor_id = f.id
        WHERE r.turma_id IN ({placeholders})
        ORDER BY r.id DESC
    """, ids_turmas)
    historico_ir = [dict(r) for r in cur_h.fetchall()]
    conn_h.close()

    if not historico_ir:
        st.info("Nenhuma irregularidade pedagógica lançada até o momento.")
        return

    for item in historico_ir:
        with st.container(border=True):
            ic1, ic2, ic3 = st.columns([1.8, 4.2, 0.8])
            with ic1:
                st.write(f"**📆 {item['data_registro']}**")
                st.caption(f"Turma: {item['turma_desc']} ({item['curso']})")
            with ic2:
                st.write(f"**🎓 {item['aluno_nome']}** (Cód. {item['aluno_id']})")
                st.markdown(f"<span style='color:#c5221f; font-weight:bold;'>{item['irregularidades']}</span>", unsafe_allow_html=True)
                if item.get("observacao"):
                    st.caption(f"Obs.: {item['observacao']}")
            with ic3:
                if st.button("🗑️", key=f"del_ir_{item['id']}", help="Excluir registro"):
                    conn_del = conectar()
                    cur_del = conn_del.cursor()
                    cur_del.execute("DELETE FROM rpi_professor WHERE id = ?", (item["id"],))
                    conn_del.commit()
                    conn_del.close()
                    registrar_log(
                        user,
                        "RPI PROFESSOR",
                        "EXCLUSAO DE IRREGULARIDADE",
                        f"REMOVEU IR DE {item['aluno_nome']} (TURMA {item['turma_desc']}): {item['irregularidades']}"
                    )
                    st.rerun()