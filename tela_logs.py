import streamlit as st
import streamlit.components.v1 as components
from database import conectar
from utils import limpar_texto


def tela_logs():
    user = st.session_state.usuario_info
    if not user or user.get("cargo") != "Administrador":
        st.error("⛔ ACESSO NEGADO. ESTE RELATÓRIO É EXCLUSIVO PARA ADMINISTRADORES.")
        if st.button("⬅️ VOLTAR AO PAINEL"):
            st.session_state.tela_atual = "painel"
            st.rerun()
        return

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("🕵️ RELATÓRIO DE AUDITORIA E LOGS DO SISTEMA")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()

    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("SELECT DISTINCT usuario_nome FROM logs_sistema ORDER BY usuario_nome")
    usuarios_distintos = ["TODOS"] + [r["usuario_nome"] for r in cursor.fetchall()]

    cursor.execute("SELECT DISTINCT modulo FROM logs_sistema ORDER BY modulo")
    modulos_distintos = ["TODOS"] + [r["modulo"] for r in cursor.fetchall()]

    # Filtros de consulta
    f1, f2, f3, f4 = st.columns([1.8, 1.6, 2.2, 1.2])
    with f1:
        filtro_usuario = st.selectbox("👤 USUÁRIO:", usuarios_distintos)
    with f2:
        filtro_modulo = st.selectbox("📂 MÓDULO:", modulos_distintos)
    with f3:
        filtro_texto = st.text_input("🔍 BUSCAR POR DATA, AÇÃO OU DETALHE:", placeholder="Ex: 07/12/2026 ou NOME DO ALUNO")
    with f4:
        limite_reg = st.selectbox("📄 LIMITE:", [100, 300, 500, 1000], index=1)

    query = "SELECT * FROM logs_sistema WHERE 1=1"
    params = []

    if filtro_usuario != "TODOS":
        query += " AND usuario_nome = ?"
        params.append(filtro_usuario)

    if filtro_modulo != "TODOS":
        query += " AND modulo = ?"
        params.append(filtro_modulo)

    if filtro_texto.strip():
        termo = f"%{limpar_texto(filtro_texto)}%"
        query += " AND (UPPER(data_hora) LIKE ? OR UPPER(acao) LIKE ? OR UPPER(detalhes) LIKE ?)"
        params.extend([termo, termo, termo])

    query += f" ORDER BY id DESC LIMIT {int(limite_reg)}"

    cursor.execute(query, params)
    registros = [dict(r) for r in cursor.fetchall()]
    conn.close()

    st.markdown(f"**Total de registros exibidos:** `{len(registros)}`")

    if not registros:
        st.info("Nenhum registro de atividade encontrado para os filtros selecionados.")
        return

    # Botão para download em CSV (abre direto no Excel)
    linhas_csv = ["ID;DATA_HORA;USUARIO;CARGO;MODULO;ACAO;DETALHES"]
    for r in registros:
        det_limpo = str(r.get("detalhes") or "").replace(";", ",").replace("\n", " ")
        linhas_csv.append(
            f"{r['id']};{r['data_hora']};{r['usuario_nome']};{r['usuario_cargo']};{r['modulo']};{r['acao']};{det_limpo}"
        )
    csv_bytes = "\n".join(linhas_csv).encode("utf-8-sig")

    st.download_button(
        label="📥 EXPORTAR RELATÓRIO PARA EXCEL (.CSV)",
        data=csv_bytes,
        file_name="relatorio_auditoria_sistema.csv",
        mime="text/csv",
    )

    # Tabela HTML formatada para consulta e impressão
    linhas_html = ""
    for r in registros:
        cor_acao = "#137333" if any(k in r["acao"] for k in ["CADASTRO", "INCLUSAO", "PAGAMENTO", "LOGIN"]) else (
            "#c5221f" if "EXCLUSAO" in r["acao"] or "NEGADO" in r["acao"] else "#1a73e8"
        )
        linhas_html += f"""
        <tr>
            <td style="text-align:center; white-space:nowrap;">{r['data_hora']}</td>
            <td style="font-weight:bold;">{r['usuario_nome']}</td>
            <td style="text-align:center;">{r['usuario_cargo']}</td>
            <td style="text-align:center; font-weight:bold;">{r['modulo']}</td>
            <td style="font-weight:bold; color:{cor_acao};">{r['acao']}</td>
            <td>{r.get('detalhes') or '-'}</td>
        </tr>
        """

    html_logs = f"""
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
            padding-bottom: 6px; margin-bottom: 10px;
        }}
        .header h3 {{ margin: 0; font-size: 15px; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ border: 1px solid #ccc; padding: 5px 6px; text-align: left; }}
        th {{ background-color: #e9ecef; border-color: #000; text-align: center; font-weight: bold; }}
        @media print {{
            @page {{ size: landscape; margin: 8mm; }}
            body {{ background: #fff; padding: 0; }}
            .btn-bar {{ display: none; }}
            .sheet {{ box-shadow: none; padding: 0; }}
        }}
    </style>
    </head>
    <body>
        <div class="btn-bar">
            <button class="btn-print" onclick="window.print()">🖨️ IMPRIMIR RELATÓRIO DE LOGS / SALVAR PDF</button>
        </div>
        <div class="sheet">
            <div class="header">
                <h3>IBLE UNIDADE MACAÉ — RELATÓRIO DE AUDITORIA DO SISTEMA</h3>
            </div>
            <table>
                <thead>
                    <tr>
                        <th style="width:125px;">DATA / HORA</th>
                        <th style="width:160px;">USUÁRIO</th>
                        <th style="width:105px;">PERFIL</th>
                        <th style="width:110px;">MÓDULO</th>
                        <th style="width:160px;">AÇÃO</th>
                        <th>DETALHES DO REGISTRO</th>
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

    components.html(html_logs, height=680, scrolling=True)