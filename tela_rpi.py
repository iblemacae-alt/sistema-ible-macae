import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime
from database import conectar, registrar_log
from utils import limpar_texto


def analisar_irregularidades_frequencia(registros_freq, min_atrasos=2):
    """
    Recebe lista ordenada de dicts {'aula_num': int, 'data_aula': str, 'status': str}
    e retorna lista de motivos encontrados (02+ faltas consecutivas e/ou atrasos frequentes).
    """
    motivos = []

    # 1. Verifica faltas consecutivas (status == 'F')
    sequencia_faltas = []
    maior_sequencia = []

    for r in registros_freq:
        if r["status"] == "F":
            sequencia_faltas.append(f"Aula {r['aula_num']:02d} ({r['data_aula'] or '-'})")
            if len(sequencia_faltas) > len(maior_sequencia):
                maior_sequencia = list(sequencia_faltas)
        else:
            sequencia_faltas = []

    if len(maior_sequencia) >= 2:
        motivos.append(
            f"🔴 {len(maior_sequencia)} FALTAS CONSECUTIVAS: {', '.join(maior_sequencia)}"
        )

    # 2. Verifica atrasos frequentes (status == 'A')
    lista_atrasos = [
        f"Aula {r['aula_num']:02d} ({r['data_aula'] or '-'})"
        for r in registros_freq
        if r["status"] == "A"
    ]
    if len(lista_atrasos) >= min_atrasos:
        motivos.append(
            f"🟡 ATRASOS FREQUENTES ({len(lista_atrasos)}x): {', '.join(lista_atrasos)}"
        )

    return motivos


def tela_rpi():
    user = st.session_state.usuario_info

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("🚨 RELATÓRIO PERIÓDICO DE IRREGULARIDADES (RPI)")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()
    st.caption("Consolida automaticamente **02 ou mais faltas consecutivas**, **atrasos frequentes** e as **irregularidades pedagógicas (IR)** lançadas pelos professores.")

    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT t.id, t.descricao, t.curso, t.dia_semana, t.horario, f.nome AS nome_professor
        FROM turmas t
        LEFT JOIN funcionarios f ON t.instrutor_id = f.id
        WHERE t.status = 'ATIVA'
        ORDER BY t.descricao
    """)
    turmas_ativas = [dict(r) for r in cursor.fetchall()]

    f1, f2, f3, f4 = st.columns([1.8, 2.0, 1.3, 1.4])
    with f1:
        opcoes_turma = ["TODAS AS TURMAS ATIVAS"] + [
            f"CÓD. {t['id']} - {t['descricao']} ({t['curso']})"
            for t in turmas_ativas
        ]
        filtro_turma = st.selectbox("🏫 FILTRAR POR TURMA:", opcoes_turma)

    with f2:
        filtro_tipo = st.selectbox(
            "📋 TIPO DE IRREGULARIDADE:",
            [
                "TODAS (FREQUÊNCIA + IR PROFESSOR)",
                "SOMENTE 02+ FALTAS CONSECUTIVAS",
                "SOMENTE ATRASOS FREQUENTES",
                "SOMENTE IR LANÇADAS PELO PROFESSOR",
            ]
        )

    with f3:
        min_atrasos = st.number_input(
            "⏱️ MÍN. ATRASOS:",
            min_value=2,
            max_value=15,
            value=2,
            step=1,
        )

    with f4:
        st.markdown("<br>", unsafe_allow_html=True)
        btn_pesquisar = st.button("🔍 PESQUISAR AGORA", type="primary", use_container_width=True)

    if btn_pesquisar:
        registrar_log(
            user,
            "RELATORIO RPI",
            "CONSULTA RPI",
            f"EXECUTOU VARREDURA RPI (TURMA: {filtro_turma} | FILTRO: {filtro_tipo})"
        )

    resultados_rpi = []

    for turma in turmas_ativas:
        if filtro_turma != "TODAS AS TURMAS ATIVAS":
            id_t_filtro = int(filtro_turma.split(" - ")[0].replace("CÓD. ", ""))
            if turma["id"] != id_t_filtro:
                continue

        cursor.execute("""
            SELECT a.id, a.nome, a.celular, a.telefone, a.cont_nome, a.cont_celular, a.cont_telefone, a.mesmo_beneficiario
            FROM turma_alunos ta
            JOIN alunos a ON ta.aluno_id = a.id
            WHERE ta.turma_id = ? AND a.situacao = 'ATIVO'
            ORDER BY a.nome
        """, (turma["id"],))
        alunos_turma = [dict(r) for r in cursor.fetchall()]

        for al in alunos_turma:
            motivos = []

            # 1. Irregularidades automáticas da chamada (Faltas consecutivas e Atrasos)
            cursor.execute("""
                SELECT aula_num, data_aula, status
                FROM diario_frequencia
                WHERE turma_id = ? AND aluno_id = ?
                ORDER BY aula_num ASC
            """, (turma["id"], al["id"]))
            freqs = [dict(r) for r in cursor.fetchall()]

            if freqs:
                motivos_freq = analisar_irregularidades_frequencia(freqs, min_atrasos=int(min_atrasos))
                if filtro_tipo == "TODAS (FREQUÊNCIA + IR PROFESSOR)":
                    motivos.extend(motivos_freq)
                elif filtro_tipo == "SOMENTE 02+ FALTAS CONSECUTIVAS":
                    motivos.extend([m for m in motivos_freq if "FALTAS CONSECUTIVAS" in m])
                elif filtro_tipo == "SOMENTE ATRASOS FREQUENTES":
                    motivos.extend([m for m in motivos_freq if "ATRASOS FREQUENTES" in m])

            # 2. Irregularidades lançadas pelo Professor (IR)
            if filtro_tipo in ["TODAS (FREQUÊNCIA + IR PROFESSOR)", "SOMENTE IR LANÇADAS PELO PROFESSOR"]:
                cursor.execute("""
                    SELECT data_registro, irregularidades, observacao
                    FROM rpi_professor
                    WHERE turma_id = ? AND aluno_id = ?
                    ORDER BY id DESC
                """, (turma["id"], al["id"]))
                irs_prof = cursor.fetchall()
                for ir in irs_prof:
                    obs_txt = f" (Obs: {ir['observacao']})" if ir["observacao"] else ""
                    motivos.append(f"📘 IR PROF. [{ir['data_registro']}]: {ir['irregularidades']}{obs_txt}")

            if motivos:
                tel_aluno = al["celular"] or al["telefone"] or "-"
                if al["mesmo_beneficiario"] == 1:
                    tel_resp = f"{tel_aluno} (PRÓPRIO ALUNO)"
                else:
                    tel_r_raw = al["cont_celular"] or al["cont_telefone"] or "-"
                    nome_r_raw = limpar_texto(al["cont_nome"] or "")
                    tel_resp = f"{tel_r_raw} ({nome_r_raw})" if nome_r_raw and tel_r_raw != "-" else tel_r_raw

                resultados_rpi.append({
                    "aluno_id": al["id"],
                    "aluno_nome": limpar_texto(al["nome"]),
                    "tel_aluno": tel_aluno,
                    "tel_resp": tel_resp,
                    "curso": limpar_texto(turma["curso"]),
                    "turma": f"{limpar_texto(turma['descricao'])} ({turma['dia_semana']} {turma['horario']})",
                    "professor": limpar_texto(turma["nome_professor"] or "NÃO DEFINIDO"),
                    "motivos": " | ".join(motivos),
                })

    conn.close()

    st.divider()
    st.markdown(f"### 📊 RESULTADO DA VARREDURA: `{len(resultados_rpi)}` ALUNO(S) COM IRREGULARIDADE")

    if not resultados_rpi:
        st.success("✅ Nenhuma irregularidade encontrada para os filtros selecionados!")
        return

    linhas_csv = ["COD_ALUNO;NOME_ALUNO;TELEFONE_ALUNO;TELEFONE_RESPONSAVEL;CURSO;TURMA;PROFESSOR;IRREGULARIDADE"]
    for item in resultados_rpi:
        motivo_limpo = (
            item["motivos"]
            .replace("🔴 ", "")
            .replace("🟡 ", "")
            .replace("📘 ", "")
            .replace(";", ",")
        )
        linhas_csv.append(
            f"{item['aluno_id']};{item['aluno_nome']};{item['tel_aluno']};{item['tel_resp']};{item['curso']};{item['turma']};{item['professor']};{motivo_limpo}"
        )
    csv_bytes = "\n".join(linhas_csv).encode("utf-8-sig")

    st.download_button(
        label="📥 EXPORTAR RPI PARA EXCEL (.CSV)",
        data=csv_bytes,
        file_name=f"relatorio_rpi_{datetime.now().strftime('%Y%m%d')}.csv",
        mime="text/csv",
    )

    linhas_html = ""
    for idx, item in enumerate(resultados_rpi, start=1):
        linhas_html += f"""
        <tr>
            <td style="text-align:center; font-weight:bold;">{idx:02d}</td>
            <td style="font-weight:bold;">{item['aluno_nome']} <span style="color:#555; font-weight:normal;">(Cód. {item['aluno_id']})</span></td>
            <td style="text-align:center; white-space:nowrap;">{item['tel_aluno']}</td>
            <td style="text-align:center;">{item['tel_resp']}</td>
            <td style="text-align:center;">{item['curso']}</td>
            <td style="text-align:center; font-weight:bold;">{item['turma']}</td>
            <td>{item['professor']}</td>
            <td style="font-weight:bold; font-size:10px;">{item['motivos']}</td>
        </tr>
        """

    data_emissao = datetime.now().strftime("%d/%m/%Y às %H:%M")

    html_rpi = f"""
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
            background-color: #c5221f; color: white; border: none;
            padding: 9px 22px; font-size: 13px; font-weight: bold;
            border-radius: 5px; cursor: pointer;
        }}
        .sheet {{
            background: #fff; padding: 14px; margin: 0 auto;
            box-shadow: 0 0 8px rgba(0,0,0,0.15);
        }}
        .header {{
            text-align: center; border-bottom: 2px solid #000;
            padding-bottom: 6px; margin-bottom: 10px;
        }}
        .header h3 {{ margin: 0 0 4px 0; font-size: 15px; }}
        .header p {{ margin: 0; font-size: 11px; color: #333; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ border: 1px solid #000; padding: 5px 6px; text-align: left; }}
        th {{ background-color: #e9ecef; text-align: center; font-weight: bold; }}
        @media print {{
            @page {{ size: landscape; margin: 7mm; }}
            body {{ background: #fff; padding: 0; }}
            .btn-bar {{ display: none; }}
            .sheet {{ box-shadow: none; padding: 0; }}
        }}
    </style>
    </head>
    <body>
        <div class="btn-bar">
            <button class="btn-print" onclick="window.print()">🖨️ IMPRIMIR RELATÓRIO RPI / SALVAR PDF</button>
        </div>
        <div class="sheet">
            <div class="header">
                <h3>IBLE UNIDADE MACAÉ — RELATÓRIO PERIÓDICO DE IRREGULARIDADES (RPI)</h3>
                <p>Emitido em: {data_emissao} | Filtro: {filtro_turma} | Total de Alunos Listados: {len(resultados_rpi)}</p>
            </div>
            <table>
                <thead>
                    <tr>
                        <th style="width:28px;">Nº</th>
                        <th>NOME DO ALUNO</th>
                        <th style="width:110px;">TEL. ALUNO</th>
                        <th style="width:145px;">TEL. RESPONSÁVEL</th>
                        <th style="width:110px;">CURSO</th>
                        <th style="width:130px;">TURMA</th>
                        <th style="width:130px;">PROFESSOR</th>
                        <th>IRREGULARIDADE DETECTADA</th>
                    </tr>
                </thead>
                <tbody>
                    {linhas_html}
                </tbody>
            </table>
        </div>
    </body>
    </html>
    """

    components.html(html_rpi, height=680, scrolling=True)