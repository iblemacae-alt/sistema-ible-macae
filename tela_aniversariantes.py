import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime
from database import conectar
from utils import MESES_PT, limpar_texto


def extrair_dia_mes_ano(data_str):
    """Recebe DD/MM/AAAA e retorna (dia, mes, ano) como inteiros ou None."""
    if not data_str or len(str(data_str).strip()) != 10:
        return None
    try:
        dt = datetime.strptime(str(data_str).strip(), "%d/%m/%Y")
        return dt.day, dt.month, dt.year
    except ValueError:
        return None


def tela_aniversariantes():
    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("🎂 ANIVERSARIANTES DO DIA E DO MÊS")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()

    hoje = datetime.now()

    # Filtros superiores
    c1, c2, c3 = st.columns([1.8, 1.8, 2.0])
    with c1:
        tipo_periodo = st.radio(
            "📅 PERÍODO:",
            ["ANIVERSARIANTES DO DIA (HOJE)", "ANIVERSARIANTES DO MÊS"],
            horizontal=False
        )
    with c2:
        nomes_meses = [f"{m:02d} - {MESES_PT[m].upper()}" for m in range(1, 13)]
        mes_selecionado_str = st.selectbox(
            "🗓️ SELECIONE O MÊS:",
            nomes_meses,
            index=hoje.month - 1,
            disabled=(tipo_periodo == "ANIVERSARIANTES DO DIA (HOJE)")
        )
        mes_alvo = hoje.month if tipo_periodo == "ANIVERSARIANTES DO DIA (HOJE)" else int(mes_selecionado_str.split(" - ")[0])
    with c3:
        filtro_grupo = st.selectbox(
            "👥 GRUPO:",
            ["TODOS (ALUNOS E FUNCIONÁRIOS)", "SOMENTE ALUNOS ATIVOS", "SOMENTE FUNCIONÁRIOS ATIVOS"]
        )

    # Busca dados no banco
    conn = conectar()
    cursor = conn.cursor()

    aniversariantes = []

    if filtro_grupo in ["TODOS (ALUNOS E FUNCIONÁRIOS)", "SOMENTE ALUNOS ATIVOS"]:
        cursor.execute("""
            SELECT id, nome, nascimento, celular, telefone, email, curso
            FROM alunos
            WHERE situacao = 'ATIVO' AND nascimento IS NOT NULL AND nascimento != ''
        """)
        for a in cursor.fetchall():
            dma = extrair_dia_mes_ano(a["nascimento"])
            if dma:
                dia, mes, ano = dma
                if mes == mes_alvo:
                    if tipo_periodo == "ANIVERSARIANTES DO MÊS" or dia == hoje.day:
                        aniversariantes.append({
                            "dia": dia,
                            "mes": mes,
                            "data_nasc": a["nascimento"],
                            "idade": hoje.year - ano,
                            "nome": limpar_texto(a["nome"]),
                            "tipo": f"ALUNO ({a['curso'] or 'GERAL'})",
                            "contato": a["celular"] or a["telefone"] or "-",
                            "email": a["email"] or "-"
                        })

    if filtro_grupo in ["TODOS (ALUNOS E FUNCIONÁRIOS)", "SOMENTE FUNCIONÁRIOS ATIVOS"]:
        cursor.execute("""
            SELECT id, nome, data_nascimento, celular, telefone, cargo
            FROM funcionarios
            WHERE inativo = 0 AND data_nascimento IS NOT NULL AND data_nascimento != ''
        """)
        for f in cursor.fetchall():
            dma = extrair_dia_mes_ano(f["data_nascimento"])
            if dma:
                dia, mes, ano = dma
                if mes == mes_alvo:
                    if tipo_periodo == "ANIVERSARIANTES DO MÊS" or dia == hoje.day:
                        aniversariantes.append({
                            "dia": dia,
                            "mes": mes,
                            "data_nasc": f["data_nascimento"],
                            "idade": hoje.year - ano,
                            "nome": limpar_texto(f["nome"]),
                            "tipo": f"EQUIPE ({limpar_texto(f['cargo'])})",
                            "contato": f["celular"] or f["telefone"] or "-",
                            "email": "-"
                        })

    conn.close()

    # Ordena por dia do mês e depois por nome
    aniversariantes.sort(key=lambda x: (x["dia"], x["nome"]))

    titulo_relatorio = (
        f"ANIVERSARIANTES DE HOJE — {hoje.day:02d}/{hoje.month:02d}/{hoje.year}"
        if tipo_periodo == "ANIVERSARIANTES DO DIA (HOJE)"
        else f"ANIVERSARIANTES DE {MESES_PT[mes_alvo].upper()} / {hoje.year}"
    )

    st.markdown(f"### 📋 {titulo_relatorio} ({len(aniversariantes)} encontrado(s))")

    if not aniversariantes:
        st.info("Nenhum aniversariante encontrado para o filtro selecionado.")
        return

    # Monta tabela HTML pronta para visualização e impressão
    linhas_html = ""
    for idx, item in enumerate(aniversariantes, start=1):
        destaque_hoje = "background-color: #fff8dc;" if (item["dia"] == hoje.day and item["mes"] == hoje.month) else ""
        linhas_html += f"""
        <tr style="{destaque_hoje}">
            <td style="text-align:center; font-weight:bold;">{idx:02d}</td>
            <td style="text-align:center; font-weight:bold;">{item['dia']:02d}/{item['mes']:02d}</td>
            <td style="font-weight:bold;">{item['nome']}</td>
            <td>{item['tipo']}</td>
            <td style="text-align:center;">{item['idade']} anos</td>
            <td style="text-align:center;">{item['contato']}</td>
            <td>{item['email']}</td>
        </tr>
        """

    html_impressao = f"""
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
    <meta charset="UTF-8">
    <style>
        body {{
            font-family: Arial, Helvetica, sans-serif;
            font-size: 12px;
            color: #000;
            background: #f0f2f6;
            margin: 0;
            padding: 12px;
        }}
        .btn-bar {{
            text-align: center;
            margin-bottom: 12px;
        }}
        .btn-print {{
            background-color: #004aad;
            color: white;
            border: none;
            padding: 10px 24px;
            font-size: 14px;
            font-weight: bold;
            border-radius: 6px;
            cursor: pointer;
        }}
        .sheet {{
            background: #fff;
            padding: 18px 22px;
            max-width: 900px;
            margin: 0 auto;
            box-shadow: 0 0 8px rgba(0,0,0,0.15);
        }}
        .header {{
            text-align: center;
            border-bottom: 2px solid #000;
            padding-bottom: 8px;
            margin-bottom: 14px;
        }}
        .header h2 {{
            margin: 0 0 4px 0;
            font-size: 16px;
        }}
        .header p {{
            margin: 0;
            font-size: 12px;
            font-weight: bold;
            color: #333;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
        }}
        th, td {{
            border: 1px solid #000;
            padding: 6px 8px;
            text-align: left;
        }}
        th {{
            background-color: #e9ecef;
            font-weight: bold;
            text-align: center;
        }}
        @media print {{
            body {{
                background: #fff;
                padding: 0;
            }}
            .btn-bar {{
                display: none;
            }}
            .sheet {{
                box-shadow: none;
                max-width: 100%;
                padding: 5mm;
            }}
        }}
    </style>
    </head>
    <body>
        <div class="btn-bar">
            <button class="btn-print" onclick="window.print()">🖨️ IMPRIMIR LISTA / SALVAR PDF</button>
        </div>

        <div class="sheet">
            <div class="header">
                <h2>IBLE UNIDADE MACAÉ — RELAÇÃO DE ANIVERSARIANTES</h2>
                <p>{titulo_relatorio} | GRUPO: {filtro_grupo}</p>
            </div>

            <table>
                <thead>
                    <tr>
                        <th style="width: 35px;">Nº</th>
                        <th style="width: 65px;">DIA/MÊS</th>
                        <th>NOME COMPLETO</th>
                        <th>VÍNCULO / CURSO</th>
                        <th style="width: 75px;">IDADE</th>
                        <th style="width: 125px;">CELULAR / TEL.</th>
                        <th>E-MAIL</th>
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

    components.html(html_impressao, height=650, scrolling=True)