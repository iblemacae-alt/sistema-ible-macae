import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime
from database import conectar, registrar_log
from utils import limpar_texto, validar_e_formatar_data
from tela_turmas import gerar_cronograma_aulas


def parse_nota(valor_str):
    """Converte string de nota (ex: '8,5' ou '8.5') em float ou None se vazio/inválido."""
    if valor_str is None:
        return None
    s = str(valor_str).strip().replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fmt_nota(valor_float):
    """Formata float de média no padrão brasileiro com 1 casa decimal (ex: 8,5)."""
    if valor_float is None:
        return ""
    return f"{valor_float:.1f}".replace(".", ",")


def calcular_fechamento_idiomas(notas_map, aluno_id):
    """
    Calcula M.O, M.E e M.F pegando a maior nota entre (Prova, Rec, 2ª Ch)
    em cada etapa da Parte A e Parte B do livro.
    """
    def maior_do_bloco(chave_mod):
        reg = notas_map.get((aluno_id, chave_mod), {})
        vals = [
            parse_nota(reg.get("prova")),
            parse_nota(reg.get("recuperacao")),
            parse_nota(reg.get("segunda_chamada")),
        ]
        validos = [v for v in vals if v is not None]
        return max(validos) if validos else None

    orais = [
        maior_do_bloco("A_MID_ORAL"),
        maior_do_bloco("A_FINAL_ORAL"),
        maior_do_bloco("B_MID_ORAL"),
        maior_do_bloco("B_FINAL_ORAL"),
    ]
    escritas = [
        maior_do_bloco("A_MID_ESCR"),
        maior_do_bloco("A_FINAL_ESCR"),
        maior_do_bloco("B_MID_ESCR"),
        maior_do_bloco("B_FINAL_ESCR"),
    ]

    orais_validas = [v for v in orais if v is not None]
    escritas_validas = [v for v in escritas if v is not None]

    mo = (sum(orais_validas) / len(orais_validas)) if orais_validas else None
    me = (sum(escritas_validas) / len(escritas_validas)) if escritas_validas else None

    if mo is not None and me is not None:
        mf = (mo + me) / 2.0
    elif mo is not None:
        mf = mo
    elif me is not None:
        mf = me
    else:
        mf = None

    return fmt_nota(mo), fmt_nota(me), fmt_nota(mf)


def tela_diario():
    user = st.session_state.usuario_info
    cargo = user["cargo"]

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("📖 DIÁRIO DE CLASSE DIGITAL")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()

    conn = conectar()
    cursor = conn.cursor()

    # Filtra turmas conforme o perfil (Professor vê apenas as suas turmas; Adm vê todas)
    if cargo == "Professor":
        cursor.execute("""
            SELECT t.*, f.nome AS nome_instrutor
            FROM turmas t
            LEFT JOIN funcionarios f ON t.instrutor_id = f.id
            WHERE t.instrutor_id = ?
            ORDER BY t.descricao
        """, (user["id"],))
    else:
        cursor.execute("""
            SELECT t.*, f.nome AS nome_instrutor
            FROM turmas t
            LEFT JOIN funcionarios f ON t.instrutor_id = f.id
            ORDER BY t.descricao
        """)
    turmas = cursor.fetchall()

    if not turmas:
        conn.close()
        st.warning("Nenhuma turma disponível para o seu perfil.")
        return

    mapa_turmas = {
        f"CÓD. {t['id']} - {t['descricao']} ({t['curso']} | {t['dia_semana']} {t['horario']})": dict(t)
        for t in turmas
    }
    escolha_turma = st.selectbox("🏫 SELECIONE A TURMA:", list(mapa_turmas.keys()))
    turma = mapa_turmas[escolha_turma]

    # Busca alunos matriculados na turma
    cursor.execute("""
        SELECT a.id, a.nome, a.celular, a.situacao
        FROM turma_alunos ta
        JOIN alunos a ON ta.aluno_id = a.id
        WHERE ta.turma_id = ?
        ORDER BY a.nome
    """, (turma["id"],))
    alunos = [dict(r) for r in cursor.fetchall()]

    # Busca módulos da turma
    cursor.execute("""
        SELECT * FROM turma_modulos
        WHERE turma_id = ?
        ORDER BY ordem
    """, (turma["id"],))
    modulos = [dict(r) for r in cursor.fetchall()]

    # Gera datas das aulas
    datas_aulas, _ = gerar_cronograma_aulas(
        turma["data_inicio"], turma["dia_semana"], int(turma["qtd_aulas"])
    )

    # Carrega frequências já salvas (converte eventual 'J' antigo para '⊗')
    cursor.execute("SELECT * FROM diario_frequencia WHERE turma_id = ?", (turma["id"],))
    freq_map = {}
    for r in cursor.fetchall():
        st_lido = "⊗" if r["status"] == "J" else r["status"]
        freq_map[(r["aluno_id"], r["aula_num"])] = st_lido

    # Carrega notas já salvas
    cursor.execute("SELECT * FROM diario_notas WHERE turma_id = ?", (turma["id"],))
    notas_map = {}
    for r in cursor.fetchall():
        notas_map[(r["aluno_id"], r["modulo_nome"])] = dict(r)

    # Carrega observações da coordenação
    cursor.execute("SELECT * FROM diario_observacoes WHERE turma_id = ? ORDER BY id DESC", (turma["id"],))
    observacoes = [dict(r) for r in cursor.fetchall()]
    conn.close()

    # Cabeçalho informativo da turma
    with st.container(border=True):
        i1, i2, i3, i4 = st.columns([2, 2, 1.5, 1.5])
        i1.write(f"**TURMA:** {turma['descricao']} ({turma['curso']})")
        i2.write(f"**INSTRUTOR:** {turma.get('nome_instrutor') or 'NÃO DEFINIDO'}")
        i3.write(f"**DIA / HORÁRIO:** {turma['dia_semana']} {turma['horario']}")
        i4.write(f"**PERÍODO:** {turma['data_inicio']} a {turma.get('data_termino') or '-'}")

    if not alunos:
        st.info("Nenhum aluno enturmado nesta turma ainda. Inclua alunos na tela **Turmas** primeiro.")
        return

    aba_chamada, aba_notas, aba_obs, aba_imprimir = st.tabs([
        "✅ CHAMADA / FREQUÊNCIA",
        "📝 NOTAS E AVALIAÇÕES",
        "📋 OBSERVAÇÕES DA COORDENAÇÃO",
        "🖨️ IMPRIMIR DIÁRIO COMPLETO"
    ])

    # ==========================================
    # ABA 1: CHAMADA / FREQUÊNCIA
    # ==========================================
    with aba_chamada:
        opcoes_aulas = [
            f"AULA {idx + 1:02d} — {dt_str}"
            for idx, dt_str in enumerate(datas_aulas)
        ]
        c_aula1, c_aula2 = st.columns([2.5, 1.5])
        with c_aula1:
            aula_sel_str = st.selectbox("📅 SELECIONE A AULA PARA LANÇAR CHAMADA:", opcoes_aulas)
        aula_num_sel = int(aula_sel_str.split(" — ")[0].replace("AULA ", ""))
        data_aula_sel = aula_sel_str.split(" — ")[1]

        with c_aula2:
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("✅ MARCAR TODOS 'P' (PRESENTE)", use_container_width=True):
                conn_c = conectar()
                cur_c = conn_c.cursor()
                for al in alunos:
                    cur_c.execute("""
                        INSERT INTO diario_frequencia (turma_id, aluno_id, aula_num, data_aula, status)
                        VALUES (?, ?, ?, ?, 'P')
                        ON CONFLICT(turma_id, aluno_id, aula_num)
                        DO UPDATE SET status = 'P', data_aula = excluded.data_aula
                    """, (turma["id"], al["id"], aula_num_sel, data_aula_sel))
                conn_c.commit()
                conn_c.close()
                registrar_log(
                    user,
                    "DIARIO DE CLASSE",
                    "CHAMADA COLETIVA",
                    f"MARCOU TODOS PRESENTES (P) NA AULA {aula_num_sel:02d} ({data_aula_sel}) DA TURMA {turma['descricao']}"
                )
                st.success(f"Todos marcados como PRESENTES na Aula {aula_num_sel:02d}!")
                st.rerun()

        st.markdown(
            """
            <table style="width:100%; max-width:650px; border-collapse:collapse; text-align:center; font-size:12px; margin-bottom:10px;">
                <tr style="background:#f1f3f4; font-weight:bold;">
                    <td style="border:1px solid #999; padding:4px;">FALTOU</td>
                    <td style="border:1px solid #999; padding:4px;">CANCELAMENTO</td>
                    <td style="border:1px solid #999; padding:4px;">ATRASADO</td>
                    <td style="border:1px solid #999; padding:4px;">JUSTIFICADO</td>
                    <td style="border:1px solid #999; padding:4px;">PRESENTE</td>
                </tr>
                <tr style="font-weight:bold; font-size:14px;">
                    <td style="border:1px solid #999; padding:4px; color:#e53935;">F</td>
                    <td style="border:1px solid #999; padding:4px; color:#1e88e5;">C</td>
                    <td style="border:1px solid #999; padding:4px; color:#1e88e5;">A</td>
                    <td style="border:1px solid #999; padding:4px; color:#000;">⊗</td>
                    <td style="border:1px solid #999; padding:4px; color:#1e88e5;">P</td>
                </tr>
            </table>
            """,
            unsafe_allow_html=True,
        )

        with st.form(f"form_chamada_{turma['id']}_{aula_num_sel}"):
            h1, h2, h3, h4 = st.columns([0.5, 3.0, 2.7, 0.8])
            h1.markdown("**Nº**")
            h2.markdown("**ALUNO**")
            h3.markdown("**FREQUÊNCIA (F | C | A | ⊗ | P)**")
            h4.markdown("**TF**")

            opcoes_status = ["", "P", "F", "C", "A", "⊗"]
            respostas_chamada = {}

            for idx_a, al in enumerate(alunos, start=1):
                total_faltas_al = sum(
                    1 for num_a in range(1, len(datas_aulas) + 1)
                    if freq_map.get((al["id"], num_a)) == "F"
                )
                ca1, ca2, ca3, ca4 = st.columns([0.5, 3.0, 2.7, 0.8])
                ca1.write(f"**{idx_a:02d}**")
                ca2.write(f"{al['nome']} (Cód. {al['id']})")
                st_atual = freq_map.get((al["id"], aula_num_sel), "")
                idx_st = opcoes_status.index(st_atual) if st_atual in opcoes_status else 0
                escolha_st = ca3.radio(
                    f"Status_{al['id']}",
                    opcoes_status,
                    index=idx_st,
                    horizontal=True,
                    label_visibility="collapsed",
                    key=f"rad_freq_{turma['id']}_{aula_num_sel}_{al['id']}"
                )
                ca4.write(f"**{total_faltas_al}**")
                respostas_chamada[al["id"]] = (al["nome"], escolha_st)

            if st.form_submit_button("💾 SALVAR CHAMADA DESTA AULA", type="primary"):
                conn_sc = conectar()
                cur_sc = conn_sc.cursor()
                resumo_lancados = []

                for al_id, (al_nome, st_val) in respostas_chamada.items():
                    if st_val in ["P", "F", "C", "A", "⊗"]:
                        cur_sc.execute("""
                            INSERT INTO diario_frequencia (turma_id, aluno_id, aula_num, data_aula, status)
                            VALUES (?, ?, ?, ?, ?)
                            ON CONFLICT(turma_id, aluno_id, aula_num)
                            DO UPDATE SET status = excluded.status, data_aula = excluded.data_aula
                        """, (turma["id"], al_id, aula_num_sel, data_aula_sel, st_val))
                        resumo_lancados.append(f"{al_nome}:{st_val}")
                    else:
                        cur_sc.execute("""
                            DELETE FROM diario_frequencia
                            WHERE turma_id = ? AND aluno_id = ? AND aula_num = ?
                        """, (turma["id"], al_id, aula_num_sel))

                conn_sc.commit()
                conn_sc.close()

                registrar_log(
                    user,
                    "DIARIO DE CLASSE",
                    "LANCAMENTO DE CHAMADA",
                    f"SALVOU CHAMADA DA AULA {aula_num_sel:02d} ({data_aula_sel}) DA TURMA {turma['descricao']} ({len(resumo_lancados)} ALUNOS LANÇADOS)"
                )
                st.success(f"CHAMADA DA AULA {aula_num_sel:02d} ({data_aula_sel}) SALVA COM SUCESSO!")
                st.rerun()

    # ==========================================
    # ABA 2: NOTAS E AVALIAÇÕES
    # ==========================================
    with aba_notas:
        curso_upper = limpar_texto(turma["curso"])
        modo_idiomas = ("INGLES" in curso_upper or "LIBRAS" in curso_upper)

        if modo_idiomas:
            st.info(
                "📘 **Modo Inglês / Libras (Livro Parte A e Parte B):** "
                "Em cada prova, o fechamento considera a **maior nota** entre a prova regular, REC e 2ª CH para calcular **M.O** (Média Oral), **M.E** (Média Escrita) e **M.F** (Média Final)."
            )

            etapas_idiomas_map = {
                "LIVRO PARTE A — MID (UNIDADES 01 A 03)": ("A_MID_ORAL", "A_MID_ESCR"),
                "LIVRO PARTE A — FINAL (UNIDADES 04 A 06)": ("A_FINAL_ORAL", "A_FINAL_ESCR"),
                "LIVRO PARTE B — MID (UNIDADES 07 A 09)": ("B_MID_ORAL", "B_MID_ESCR"),
                "LIVRO PARTE B — FINAL (UNIDADES 10 A 12)": ("B_FINAL_ORAL", "B_FINAL_ESCR"),
            }
            etapa_label = st.selectbox("📚 SELECIONE A PARTE / PROVA PARA LANÇAR:", list(etapas_idiomas_map.keys()))
            chave_oral, chave_escr = etapas_idiomas_map[etapa_label]

            with st.form(f"form_notas_idiomas_ab_{turma['id']}_{chave_oral}"):
                hn = st.columns([0.4, 2.3, 0.85, 0.85, 0.85, 0.85, 0.85, 0.85, 0.55, 0.55, 0.55])
                hn[0].markdown("**Nº**")
                hn[1].markdown("**ALUNO**")
                hn[2].markdown("**ORAL**")
                hn[3].markdown("**REC**")
                hn[4].markdown("**2ª CH**")
                hn[5].markdown("**ESCR.**")
                hn[6].markdown("**REC**")
                hn[7].markdown("**2ª CH**")
                hn[8].markdown("**M.O**")
                hn[9].markdown("**M.E**")
                hn[10].markdown("**M.F**")

                entradas_idiomas = {}
                for idx_a, al in enumerate(alunos, start=1):
                    reg_o = notas_map.get((al["id"], chave_oral), {})
                    reg_e = notas_map.get((al["id"], chave_escr), {})
                    mo_str, me_str, mf_str = calcular_fechamento_idiomas(notas_map, al["id"])

                    cn = st.columns([0.4, 2.3, 0.85, 0.85, 0.85, 0.85, 0.85, 0.85, 0.55, 0.55, 0.55])
                    cn[0].write(f"**{idx_a:02d}**")
                    cn[1].write(al["nome"])

                    vo_p = cn[2].text_input("OP", value=reg_o.get("prova", ""), label_visibility="collapsed", key=f"op_{turma['id']}_{chave_oral}_{al['id']}")
                    vo_r = cn[3].text_input("OR", value=reg_o.get("recuperacao", ""), label_visibility="collapsed", key=f"or_{turma['id']}_{chave_oral}_{al['id']}")
                    vo_2 = cn[4].text_input("O2", value=reg_o.get("segunda_chamada", ""), label_visibility="collapsed", key=f"o2_{turma['id']}_{chave_oral}_{al['id']}")

                    ve_p = cn[5].text_input("EP", value=reg_e.get("prova", ""), label_visibility="collapsed", key=f"ep_{turma['id']}_{chave_escr}_{al['id']}")
                    ve_r = cn[6].text_input("ER", value=reg_e.get("recuperacao", ""), label_visibility="collapsed", key=f"er_{turma['id']}_{chave_escr}_{al['id']}")
                    ve_2 = cn[7].text_input("E2", value=reg_e.get("segunda_chamada", ""), label_visibility="collapsed", key=f"e2_{turma['id']}_{chave_escr}_{al['id']}")

                    cn[8].write(f"**{mo_str or '-'}**")
                    cn[9].write(f"**{me_str or '-'}**")
                    cn[10].write(f"**{mf_str or '-'}**")

                    entradas_idiomas[al["id"]] = ((vo_p, vo_r, vo_2), (ve_p, ve_r, ve_2))

                if st.form_submit_button("💾 SALVAR NOTAS E RECALCULAR MÉDIAS", type="primary"):
                    conn_n = conectar()
                    cur_n = conn_n.cursor()
                    for al_id, ((vop, vor, vo2), (vep, ver, ve2)) in entradas_idiomas.items():
                        cur_n.execute("""
                            INSERT INTO diario_notas (turma_id, aluno_id, modulo_nome, prova, recuperacao, segunda_chamada)
                            VALUES (?, ?, ?, ?, ?, ?)
                            ON CONFLICT(turma_id, aluno_id, modulo_nome)
                            DO UPDATE SET prova = excluded.prova, recuperacao = excluded.recuperacao, segunda_chamada = excluded.segunda_chamada
                        """, (turma["id"], al_id, chave_oral, limpar_texto(vop), limpar_texto(vor), limpar_texto(vo2)))

                        cur_n.execute("""
                            INSERT INTO diario_notas (turma_id, aluno_id, modulo_nome, prova, recuperacao, segunda_chamada)
                            VALUES (?, ?, ?, ?, ?, ?)
                            ON CONFLICT(turma_id, aluno_id, modulo_nome)
                            DO UPDATE SET prova = excluded.prova, recuperacao = excluded.recuperacao, segunda_chamada = excluded.segunda_chamada
                        """, (turma["id"], al_id, chave_escr, limpar_texto(vep), limpar_texto(ver), limpar_texto(ve2)))

                    conn_n.commit()
                    conn_n.close()

                    registrar_log(
                        user,
                        "DIARIO DE CLASSE",
                        "LANCAMENTO DE NOTAS",
                        f"SALVOU NOTAS ({etapa_label}) NA TURMA {turma['descricao']}"
                    )
                    st.success(f"NOTAS DE {etapa_label} SALVAS E MÉDIAS RECALCULADAS!")
                    st.rerun()
        else:
            if not modulos:
                st.warning("Esta turma ainda não possui módulos cadastrados. Cadastre os módulos na aba **Módulos do Curso** dentro da tela **Turmas**.")
            else:
                lista_nomes_mod = [m["nome_modulo"] for m in modulos]
                mod_escolhido = st.selectbox("📚 SELECIONE O MÓDULO PARA LANÇAR NOTAS:", lista_nomes_mod)

                with st.form(f"form_notas_mod_{turma['id']}_{mod_escolhido}"):
                    hn1, hn2, hn3, hn4, hn5 = st.columns([0.5, 3.0, 1.2, 1.2, 1.2])
                    hn1.markdown("**Nº**")
                    hn2.markdown("**ALUNO**")
                    hn3.markdown("**PROVA**")
                    hn4.markdown("**RECUPERAÇÃO**")
                    hn5.markdown("**2ª CHAMADA**")

                    entradas_notas = {}
                    for idx_a, al in enumerate(alunos, start=1):
                        reg_n = notas_map.get((al["id"], mod_escolhido), {})
                        cn1, cn2, cn3, cn4, cn5 = st.columns([0.5, 3.0, 1.2, 1.2, 1.2])
                        cn1.write(f"**{idx_a:02d}**")
                        cn2.write(al["nome"])
                        v_prova = cn3.text_input("P", value=reg_n.get("prova", ""), label_visibility="collapsed", key=f"mp_{turma['id']}_{mod_escolhido}_{al['id']}")
                        v_rec = cn4.text_input("R", value=reg_n.get("recuperacao", ""), label_visibility="collapsed", key=f"mr_{turma['id']}_{mod_escolhido}_{al['id']}")
                        v_2ch = cn5.text_input("2C", value=reg_n.get("segunda_chamada", ""), label_visibility="collapsed", key=f"m2_{turma['id']}_{mod_escolhido}_{al['id']}")
                        entradas_notas[al["id"]] = (v_prova, v_rec, v_2ch)

                    if st.form_submit_button("💾 SALVAR NOTAS DO MÓDULO", type="primary"):
                        conn_n = conectar()
                        cur_n = conn_n.cursor()
                        for al_id, (vp, vr, v2) in entradas_notas.items():
                            cur_n.execute("""
                                INSERT INTO diario_notas (turma_id, aluno_id, modulo_nome, prova, recuperacao, segunda_chamada)
                                VALUES (?, ?, ?, ?, ?, ?)
                                ON CONFLICT(turma_id, aluno_id, modulo_nome)
                                DO UPDATE SET prova = excluded.prova, recuperacao = excluded.recuperacao, segunda_chamada = excluded.segunda_chamada
                            """, (turma["id"], al_id, mod_escolhido, limpar_texto(vp), limpar_texto(vr), limpar_texto(v2)))
                        conn_n.commit()
                        conn_n.close()

                        registrar_log(
                            user,
                            "DIARIO DE CLASSE",
                            "LANCAMENTO DE NOTAS",
                            f"SALVOU NOTAS DO MÓDULO {mod_escolhido} NA TURMA {turma['descricao']}"
                        )
                        st.success(f"NOTAS DO MÓDULO {mod_escolhido} SALVAS COM SUCESSO!")
                        st.rerun()

    # ==========================================
    # ABA 3: OBSERVAÇÕES DA COORDENAÇÃO
    # ==========================================
    with aba_obs:
        st.markdown("#### ➕ REGISTRAR NOVA OBSERVAÇÃO NO DIÁRIO")
        co1, co2, co3 = st.columns([1.3, 1.5, 4.2])
        with co1:
            data_obs = st.text_input("DATA", value=datetime.now().strftime("%d/%m/%Y"), max_chars=10)
        with co2:
            visto_obs = st.text_input("VISTO / RESPONSÁVEL", value=limpar_texto(user["nome"]))
        with co3:
            texto_obs = st.text_input("OBSERVAÇÃO / OCORRÊNCIA DA TURMA *")

        if st.button("💾 ADICIONAR OBSERVAÇÃO", type="primary"):
            v_dt, dt_obs_ok = validar_e_formatar_data(data_obs)
            obs_ok = limpar_texto(texto_obs)
            visto_ok = limpar_texto(visto_obs)

            if not v_dt or not dt_obs_ok:
                st.error("Informe uma data válida (01/01/2000).")
            elif not obs_ok:
                st.error("Digite o texto da observação.")
            else:
                conn_o = conectar()
                cur_o = conn_o.cursor()
                cur_o.execute("""
                    INSERT INTO diario_observacoes (turma_id, data_obs, visto, observacao)
                    VALUES (?, ?, ?, ?)
                """, (turma["id"], dt_obs_ok, visto_ok, obs_ok))
                conn_o.commit()
                conn_o.close()

                registrar_log(
                    user,
                    "DIARIO DE CLASSE",
                    "OBSERVACAO COORDENACAO",
                    f"REGISTROU OBSERVAÇÃO NA TURMA {turma['descricao']}: {obs_ok}"
                )
                st.success("OBSERVAÇÃO REGISTRADA NO DIÁRIO!")
                st.rerun()

        st.divider()
        if not observacoes:
            st.info("Nenhuma observação registrada para esta turma.")
        else:
            for obs in observacoes:
                with st.container(border=True):
                    oc1, oc2, oc3 = st.columns([1.3, 4.7, 1.0])
                    oc1.write(f"**📆 {obs['data_obs']}**\n\nVisto: {obs['visto'] or '-'}")
                    oc2.write(obs["observacao"])
                    with oc3:
                        if cargo == "Administrador" and st.button("🗑️", key=f"del_obs_{obs['id']}"):
                            conn_do = conectar()
                            cur_do = conn_do.cursor()
                            cur_do.execute("DELETE FROM diario_observacoes WHERE id = ?", (obs["id"],))
                            conn_do.commit()
                            conn_do.close()

                            registrar_log(
                                user,
                                "DIARIO DE CLASSE",
                                "EXCLUSAO OBSERVACAO",
                                f"EXCLUIU OBSERVAÇÃO ({obs['data_obs']}) DA TURMA {turma['descricao']}: {obs['observacao']}"
                            )
                            st.rerun()

    # ==========================================
    # ABA 4: IMPRIMIR DIÁRIO COMPLETO
    # ==========================================
    with aba_imprimir:
        st.caption("Visualização formatada em A4 Paisagem pronta para impressão física ou salvamento em PDF.")

        qtd_total_aulas = len(datas_aulas)

        th_datas = ""
        for idx_d, d_str in enumerate(datas_aulas, start=1):
            dia_mes = d_str[:5]
            th_datas += f"<th style='font-size:8px; padding:2px; writing-mode:vertical-rl; transform:rotate(180deg); height:48px;'>{idx_d:02d} ({dia_mes})</th>"

        tr_alunos_freq = ""
        for idx_a, al in enumerate(alunos, start=1):
            tds_freq = ""
            total_f = 0
            for num_a in range(1, qtd_total_aulas + 1):
                st_cell = freq_map.get((al["id"], num_a), "")
                if st_cell == "F":
                    total_f += 1
                    cor_cell = "#e53935"
                elif st_cell in ["P", "C", "A"]:
                    cor_cell = "#1e88e5"
                else:
                    cor_cell = "#000000"
                tds_freq += f"<td style='text-align:center; font-size:9px; font-weight:bold; color:{cor_cell}; padding:2px;'>{st_cell}</td>"

            tr_alunos_freq += f"""
            <tr>
                <td style="text-align:center; font-weight:bold;">{idx_a:02d}</td>
                <td style="white-space:nowrap; font-size:10px; font-weight:bold;">{al['nome']}</td>
                {tds_freq}
                <td style="text-align:center; font-weight:bold; background:#f8f9fa; color:#1e88e5;">{total_f}</td>
            </tr>
            """

        curso_upper = limpar_texto(turma["curso"])
        modo_idiomas = ("INGLES" in curso_upper or "LIBRAS" in curso_upper)

        if modo_idiomas:
            chaves_ordem_ab = [
                "A_MID_ORAL", "A_MID_ESCR",
                "A_FINAL_ORAL", "A_FINAL_ESCR",
                "B_MID_ORAL", "B_MID_ESCR",
                "B_FINAL_ORAL", "B_FINAL_ESCR",
            ]
            tr_alunos_notas_ab = ""
            for idx_a, al in enumerate(alunos, start=1):
                tds_ab = ""
                for ch_mod in chaves_ordem_ab:
                    rn = notas_map.get((al["id"], ch_mod), {})
                    tds_ab += f"<td style='text-align:center; font-size:7.5px; padding:2px;'>{rn.get('prova', '')}</td>"
                    tds_ab += f"<td style='text-align:center; font-size:7.5px; padding:2px;'>{rn.get('recuperacao', '')}</td>"
                    tds_ab += f"<td style='text-align:center; font-size:7.5px; padding:2px;'>{rn.get('segunda_chamada', '')}</td>"

                mo_s, me_s, mf_s = calcular_fechamento_idiomas(notas_map, al["id"])
                tds_ab += f"<td style='text-align:center; font-size:8px; font-weight:bold; background:#fce4d6; padding:2px;'>{mo_s}</td>"
                tds_ab += f"<td style='text-align:center; font-size:8px; font-weight:bold; background:#d9e1f2; padding:2px;'>{me_s}</td>"
                tds_ab += f"<td style='text-align:center; font-size:8px; font-weight:bold; background:#f2f2f2; padding:2px;'>{mf_s}</td>"

                tr_alunos_notas_ab += f"""
                <tr>
                    <td style="text-align:center; font-weight:bold; font-size:8.5px;">{idx_a:02d}</td>
                    <td style="white-space:nowrap; font-size:8.5px; font-weight:bold;">{al['nome']}</td>
                    {tds_ab}
                </tr>
                """

            tabela_notas_html = f"""
            <table>
                <thead>
                    <tr>
                        <th colspan="2" rowspan="3" style="font-size:11px;">QUADRO DE NOTAS</th>
                        <th colspan="12" style="font-size:9.5px;">LIVRO PARTE A</th>
                        <th colspan="12" style="font-size:9.5px;">LIVRO PARTE B</th>
                        <th colspan="3" rowspan="3" style="font-size:9.5px;">FECHAMENTO</th>
                    </tr>
                    <tr>
                        <th colspan="6" style="font-size:8.5px;">UNIDADES 01 À 03</th>
                        <th colspan="6" style="font-size:8.5px;">UNIDADES 04 À 06</th>
                        <th colspan="6" style="font-size:8.5px;">UNIDADES 07 À 09</th>
                        <th colspan="6" style="font-size:8.5px;">UNIDADES 10 À 12</th>
                    </tr>
                    <tr>
                        <th colspan="6" style="background:#ffff00; font-size:8.5px;">MID</th>
                        <th colspan="6" style="background:#ff0000; color:#fff; font-size:8.5px;">FINAL</th>
                        <th colspan="6" style="background:#ffff00; font-size:8.5px;">MID</th>
                        <th colspan="6" style="background:#ff0000; color:#fff; font-size:8.5px;">FINAL</th>
                    </tr>
                    <tr>
                        <th style="width:20px; font-size:7.5px;">Nº</th>
                        <th style="font-size:8px;">NOME DO ALUNO</th>
                        <th style="font-size:6.5px; padding:1px;">ORAL</th><th style="font-size:6.5px; padding:1px;">REC</th><th style="font-size:6.5px; padding:1px;">2ªCH</th>
                        <th style="font-size:6.5px; padding:1px;">ESCR.</th><th style="font-size:6.5px; padding:1px;">REC</th><th style="font-size:6.5px; padding:1px;">2ªCH</th>
                        <th style="font-size:6.5px; padding:1px;">ORAL</th><th style="font-size:6.5px; padding:1px;">REC</th><th style="font-size:6.5px; padding:1px;">2ªCH</th>
                        <th style="font-size:6.5px; padding:1px;">ESCR.</th><th style="font-size:6.5px; padding:1px;">REC</th><th style="font-size:6.5px; padding:1px;">2ªCH</th>
                        <th style="font-size:6.5px; padding:1px;">ORAL</th><th style="font-size:6.5px; padding:1px;">REC</th><th style="font-size:6.5px; padding:1px;">2ªCH</th>
                        <th style="font-size:6.5px; padding:1px;">ESCR.</th><th style="font-size:6.5px; padding:1px;">REC</th><th style="font-size:6.5px; padding:1px;">2ªCH</th>
                        <th style="font-size:6.5px; padding:1px;">ORAL</th><th style="font-size:6.5px; padding:1px;">REC</th><th style="font-size:6.5px; padding:1px;">2ªCH</th>
                        <th style="font-size:6.5px; padding:1px;">ESCR.</th><th style="font-size:6.5px; padding:1px;">REC</th><th style="font-size:6.5px; padding:1px;">2ªCH</th>
                        <th style="font-size:7px; background:#fce4d6; padding:1px;">M.O</th>
                        <th style="font-size:7px; background:#d9e1f2; padding:1px;">M.E</th>
                        <th style="font-size:7px; background:#f2f2f2; padding:1px;">M.F</th>
                    </tr>
                </thead>
                <tbody>
                    {tr_alunos_notas_ab}
                </tbody>
            </table>
            """
        else:
            colunas_avaliacao = [m["nome_modulo"] for m in modulos]
            th_notas = ""
            for col_av in colunas_avaliacao:
                th_notas += f"<th colspan='3' style='font-size:10px;'>{col_av}</th>"

            sub_th_notas = ""
            for _ in colunas_avaliacao:
                sub_th_notas += "<th style='font-size:8px;'>PRV</th><th style='font-size:8px;'>REC</th><th style='font-size:8px;'>2ªCH</th>"

            tr_alunos_notas = ""
            for idx_a, al in enumerate(alunos, start=1):
                tds_n = ""
                for col_av in colunas_avaliacao:
                    rn = notas_map.get((al["id"], col_av), {})
                    tds_n += f"<td style='text-align:center; font-size:9px;'>{rn.get('prova', '')}</td>"
                    tds_n += f"<td style='text-align:center; font-size:9px;'>{rn.get('recuperacao', '')}</td>"
                    tds_n += f"<td style='text-align:center; font-size:9px;'>{rn.get('segunda_chamada', '')}</td>"
                tr_alunos_notas += f"""
                <tr>
                    <td style="text-align:center; font-weight:bold;">{idx_a:02d}</td>
                    <td style="white-space:nowrap; font-size:10px; font-weight:bold;">{al['nome']}</td>
                    {tds_n}
                </tr>
                """

            tabela_notas_html = f"""
            <table>
                <thead>
                    <tr>
                        <th rowspan="2" style="width:24px;">Nº</th>
                        <th rowspan="2">NOME DO ALUNO</th>
                        {th_notas}
                    </tr>
                    <tr>
                        {sub_th_notas}
                    </tr>
                </thead>
                <tbody>
                    {tr_alunos_notas}
                </tbody>
            </table>
            """

        tr_obs = ""
        for ob in reversed(observacoes):
            tr_obs += f"""
            <tr>
                <td style="text-align:center; width:90px;">{ob['data_obs']}</td>
                <td style="width:150px;">{ob['visto'] or '-'}</td>
                <td>{ob['observacao']}</td>
            </tr>
            """
        if not tr_obs:
            tr_obs = "<tr><td colspan='3' style='text-align:center; color:#666;'>Sem observações registradas.</td></tr>"

        html_diario = f"""
        <!DOCTYPE html>
        <html lang="pt-BR">
        <head>
        <meta charset="UTF-8">
        <style>
            body {{
                font-family: Arial, Helvetica, sans-serif;
                font-size: 11px;
                color: #000;
                background: #f0f2f6;
                margin: 0;
                padding: 10px;
            }}
            .btn-bar {{ text-align: center; margin-bottom: 10px; }}
            .btn-print {{
                background-color: #004aad; color: white; border: none;
                padding: 9px 22px; font-size: 13px; font-weight: bold;
                border-radius: 5px; cursor: pointer;
            }}
            .sheet {{
                background: #fff; padding: 14px; margin: 0 auto;
                box-shadow: 0 0 8px rgba(0,0,0,0.15);
            }}
            .header {{
                text-align: center; border-bottom: 2px solid #000;
                padding-bottom: 6px; margin-bottom: 8px;
            }}
            .header h3 {{ margin: 0 0 4px 0; font-size: 14px; }}
            .info-bar {{
                display: flex; justify-content: space-between;
                font-size: 10px; font-weight: bold; margin-bottom: 8px;
                background: #f1f3f4; padding: 5px 8px; border: 1px solid #000;
            }}
            table {{ width: 100%; border-collapse: collapse; margin-bottom: 10px; }}
            th, td {{ border: 1px solid #000; padding: 3px 4px; }}
            th {{ background-color: #e9ecef; text-align: center; }}
            h4 {{ margin: 8px 0 4px 0; font-size: 12px; text-transform: uppercase; }}
            .legenda-box {{
                width: 460px;
                margin-left: auto;
                margin-bottom: 10px;
                border-collapse: collapse;
                text-align: center;
            }}
            .legenda-box th {{
                font-size: 8px;
                padding: 3px 4px;
                background: #fff;
            }}
            .legenda-box td {{
                font-size: 13px;
                font-weight: bold;
                padding: 4px;
            }}
            @media print {{
                @page {{ size: landscape; margin: 6mm; }}
                body {{ background: #fff; padding: 0; }}
                .btn-bar {{ display: none; }}
                .sheet {{ box-shadow: none; padding: 0; }}
            }}
        </style>
        </head>
        <body>
            <div class="btn-bar">
                <button class="btn-print" onclick="window.print()">🖨️ IMPRIMIR DIÁRIO DE CLASSE / SALVAR PDF</button>
            </div>
            <div class="sheet">
                <div class="header">
                    <h3>IBLE UNIDADE MACAÉ — DIÁRIO DE CLASSE</h3>
                </div>
                <div class="info-bar">
                    <span>TURMA: {turma['descricao']} ({turma['curso']})</span>
                    <span>INSTRUTOR: {turma.get('nome_instrutor') or 'NÃO DEFINIDO'}</span>
                    <span>HORÁRIO: {turma['dia_semana']} — {turma['horario']}</span>
                    <span>PERÍODO: {turma['data_inicio']} A {turma.get('data_termino') or '-'}</span>
                </div>

                <h4>1. CONTROLE DE FREQUÊNCIA</h4>
                <table>
                    <thead>
                        <tr>
                            <th style="width:24px;">Nº</th>
                            <th>NOME DO ALUNO</th>
                            {th_datas}
                            <th style="width:30px; color:#1e88e5;">TF</th>
                        </tr>
                    </thead>
                    <tbody>
                        {tr_alunos_freq}
                    </tbody>
                </table>

                <table class="legenda-box">
                    <thead>
                        <tr>
                            <th>FALTOU</th>
                            <th>CANCELAMENTO</th>
                            <th>ATRASADO</th>
                            <th>JUSTIFICADO</th>
                            <th>PRESENTE</th>
                            <th>TOTAL DE FALTAS</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td style="color:#e53935;">F</td>
                            <td style="color:#1e88e5;">C</td>
                            <td style="color:#1e88e5;">A</td>
                            <td style="color:#000000;">⊗</td>
                            <td style="color:#1e88e5;">P</td>
                            <td style="color:#1e88e5;">TF</td>
                        </tr>
                    </tbody>
                </table>

                <h4>2. AVALIAÇÕES E NOTAS</h4>
                {tabela_notas_html}

                <h4>3. OBSERVAÇÕES DA COORDENAÇÃO</h4>
                <table>
                    <thead>
                        <tr>
                            <th>DATA</th>
                            <th>VISTO</th>
                            <th>OBSERVAÇÃO</th>
                        </tr>
                    </thead>
                    <tbody>
                        {tr_obs}
                    </tbody>
                </table>
            </div>
        </body>
        </html>
        """

        components.html(html_diario, height=740, scrolling=True)