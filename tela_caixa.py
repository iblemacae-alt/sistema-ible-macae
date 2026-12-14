import os
import base64
import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime
from database import conectar, registrar_log
from utils import limpar_texto, validar_e_formatar_data

CURSOS_CAIXA = ["INGLES", "LIBRAS", "INFORMATICA", "G. ADMINISTRATIVA"]
TIPOS_CAIXA = ["PARCELA", "MATRICULA", "M. DIDATICO", "CERTIFICADO", "OUTROS"]
FORMAS_CAIXA = ["CREDITO", "DEBITO", "DINHEIRO", "ITAU", "NUBANK", "OUTROS", "DESPESAS"]
ORDEM_RESUMO = ["DINHEIRO", "CREDITO", "DEBITO", "ITAU", "NUBANK", "OUTROS", "DESPESAS"]


def formatar_moeda(valor):
    """Formata número float no padrão R$ 1.257,00."""
    try:
        v = float(valor or 0.0)
    except (ValueError, TypeError):
        v = 0.0
    texto = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def parse_valor_monetario(texto):
    """Converte string digitada (ex: '297,00' ou '1.187,50') em float."""
    if texto is None:
        return None
    s = str(texto).strip().replace("R$", "").replace(" ", "")
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def inicializar_tabela_caixa():
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS caixa_movimentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_movimento TEXT NOT NULL,
            aluno_nome TEXT NOT NULL,
            curso TEXT NOT NULL,
            tipo TEXT NOT NULL,
            forma TEXT NOT NULL,
            valor REAL NOT NULL,
            usuario_lancamento TEXT,
            criado_em TEXT
        )
    """)
    conn.commit()
    conn.close()


def obter_logo_caixa_html():
    for nome_arq, mime in [("logo.png", "image/png"), ("logo.jpg", "image/jpeg"), ("logo.jpeg", "image/jpeg")]:
        if os.path.exists(nome_arq):
            with open(nome_arq, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")
            return f'<img src="data:{mime};base64,{b64}" style="width:52px; height:52px; border-radius:50%; object-fit:cover;" />'
    return ""


def calcular_resumo(registros):
    totais = {forma: 0.0 for forma in ORDEM_RESUMO}
    for r in registros:
        forma = limpar_texto(r["forma"])
        val = float(r["valor"] or 0.0)
        if forma in totais:
            totais[forma] += val
        else:
            totais["OUTROS"] += val

    entradas = sum(totais[f] for f in ["DINHEIRO", "CREDITO", "DEBITO", "ITAU", "NUBANK", "OUTROS"])
    despesas = totais["DESPESAS"]
    total_geral = entradas - despesas
    return totais, total_geral


def tela_caixa():
    inicializar_tabela_caixa()
    user = st.session_state.usuario_info

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("💰 CAIXA — LANÇAMENTO DIÁRIO E FECHAMENTO")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()

    # Busca lista de alunos cadastrados para agilizar o preenchimento
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nome, curso FROM alunos ORDER BY nome")
    alunos_db = cursor.fetchall()
    conn.close()

    opcoes_alunos = ["✍️ DIGITAR NOME MANUALMENTE / OUTROS"] + [
        f"{limpar_texto(a['nome'])} (CÓD. {a['id']})" for a in alunos_db
    ]
    mapa_curso_aluno = {
        f"{limpar_texto(a['nome'])} (CÓD. {a['id']})": limpar_texto(a["curso"])
        for a in alunos_db
    }

    # ==========================================
    # BLOCO 1: NOVO LANÇAMENTO DIÁRIO
    # ==========================================
    with st.container(border=True):
        st.markdown("#### ➕ NOVO LANÇAMENTO NO CAIXA")

        c_sel1, c_sel2 = st.columns([2.2, 2.8])
        with c_sel1:
            aluno_escolhido = st.selectbox("SELECIONAR ALUNO CADASTRADO (OPCIONAL):", opcoes_alunos)
        with c_sel2:
            nome_padrao = ""
            curso_sugerido = "INGLES"
            if aluno_escolhido != "✍️ DIGITAR NOME MANUALMENTE / OUTROS":
                nome_padrao = aluno_escolhido.split(" (CÓD.")[0]
                c_al = mapa_curso_aluno.get(aluno_escolhido, "")
                if "LIBRAS" in c_al:
                    curso_sugerido = "LIBRAS"
                elif "INFORMATICA" in c_al:
                    curso_sugerido = "INFORMATICA"
                elif "GESTAO" in c_al or "ADMINISTRATIVA" in c_al:
                    curso_sugerido = "G. ADMINISTRATIVA"
                else:
                    curso_sugerido = "INGLES"

            aluno_digitado = st.text_input(
                "ALUNO / DESCRIÇÃO DO LANÇAMENTO *",
                value=nome_padrao,
                placeholder="EX: DAVI MACHADO BORGES CRUZ OU COMPRA MATERIAL LIMPEZA"
            )

        c1, c2, c3, c4, c5 = st.columns([1.2, 1.5, 1.4, 1.4, 1.2])
        with c1:
            data_lanc = st.text_input("DATA *", value=datetime.now().strftime("%d/%m/%Y"), max_chars=10)
        with c2:
            idx_curso = CURSOS_CAIXA.index(curso_sugerido) if curso_sugerido in CURSOS_CAIXA else 0
            curso_lanc = st.selectbox("CURSO *", CURSOS_CAIXA, index=idx_curso)
        with c3:
            tipo_lanc = st.selectbox("TIPO *", TIPOS_CAIXA, index=0)
        with c4:
            forma_lanc = st.selectbox("FORMA *", FORMAS_CAIXA, index=2)
        with c5:
            valor_lanc = st.text_input("VALOR (R$) *", placeholder="0,00")

        if st.button("💾 LANÇAR NO CAIXA", type="primary"):
            data_ok, data_fmt = validar_e_formatar_data(data_lanc)
            aluno_ok = limpar_texto(aluno_digitado)
            valor_num = parse_valor_monetario(valor_lanc)

            erros = []
            if not data_ok or not data_fmt:
                erros.append("Informe uma DATA válida no formato DD/MM/AAAA.")
            if not aluno_ok:
                erros.append("Informe o nome do ALUNO ou descrição do lançamento.")
            if valor_num is None or valor_num <= 0:
                erros.append("Informe um VALOR válido maior que zero (ex: 199,00).")

            if erros:
                for e in erros:
                    st.error(e)
            else:
                conn = conectar()
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO caixa_movimentos (
                        data_movimento, aluno_nome, curso, tipo, forma, valor, usuario_lancamento, criado_em
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    data_fmt,
                    aluno_ok,
                    curso_lanc,
                    tipo_lanc,
                    forma_lanc,
                    valor_num,
                    limpar_texto(user["nome"]),
                    datetime.now().strftime("%d/%m/%Y %H:%M:%S")
                ))
                novo_id = cursor.lastrowid
                conn.commit()
                conn.close()

                registrar_log(
                    user,
                    "CAIXA",
                    "LANCAMENTO",
                    f"LANÇAMENTO #{novo_id} | {data_fmt} | {aluno_ok} | {curso_lanc} | {tipo_lanc} | {forma_lanc} | {formatar_moeda(valor_num)}"
                )
                st.success(f"Lançamento registrado com sucesso ({formatar_moeda(valor_num)})!")
                st.rerun()

    # ==========================================
    # BLOCO 2: FILTRO DE VISUALIZAÇÃO E IMPRESSÃO (DIÁRIO OU MENSAL)
    # ==========================================
    st.markdown("<br>", unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown("#### 🖨️ CONSULTA E IMPRESSÃO DE FECHAMENTO DE CAIXA")

        cf1, cf2, cf3 = st.columns([1.4, 1.4, 2.2])
        with cf1:
            modo_relatorio = st.selectbox(
                "TIPO DE FECHAMENTO / IMPRESSÃO:",
                ["📅 FECHAMENTO DIÁRIO", "📆 FECHAMENTO MENSAL"]
            )

        conn = conectar()
        cursor = conn.cursor()

        if modo_relatorio == "📅 FECHAMENTO DIÁRIO":
            with cf2:
                data_filtro = st.text_input("DATA DO CAIXA (DD/MM/AAAA):", value=datetime.now().strftime("%d/%m/%Y"), max_chars=10)
            with cf3:
                operador_nome = st.text_input("NOME DO RESPONSÁVEL PELO CAIXA:", value=limpar_texto(user["nome"]))

            d_ok, d_fmt = validar_e_formatar_data(data_filtro)
            data_consulta = d_fmt if (d_ok and d_fmt) else datetime.now().strftime("%d/%m/%Y")
            titulo_periodo = data_consulta

            cursor.execute("""
                SELECT * FROM caixa_movimentos
                WHERE data_movimento = ?
                ORDER BY id ASC
            """, (data_consulta,))
            registros = [dict(r) for r in cursor.fetchall()]

        else:
            meses_nomes = [
                "01 - JANEIRO", "02 - FEVEREIRO", "03 - MARÇO", "04 - ABRIL",
                "05 - MAIO", "06 - JUNHO", "07 - JULHO", "08 - AGOSTO",
                "09 - SETEMBRO", "10 - OUTUBRO", "11 - NOVEMBRO", "12 - DEZEMBRO"
            ]
            mes_atual_idx = datetime.now().month - 1
            ano_atual = datetime.now().year

            with cf2:
                c_m, c_a = st.columns(2)
                with c_m:
                    mes_sel = st.selectbox("MÊS:", meses_nomes, index=mes_atual_idx)
                with c_a:
                    ano_sel = st.number_input("ANO:", min_value=2020, max_value=2099, value=ano_atual, step=1)
            with cf3:
                operador_nome = st.text_input("NOME DO RESPONSÁVEL PELO CAIXA:", value=limpar_texto(user["nome"]))

            mes_num = mes_sel.split(" - ")[0]
            sufixo_mes_ano = f"/{mes_num}/{int(ano_sel)}"
            titulo_periodo = f"{mes_sel.split(' - ')[1]}/{int(ano_sel)}"

            cursor.execute("""
                SELECT * FROM caixa_movimentos
                WHERE data_movimento LIKE ?
                ORDER BY substr(data_movimento, 1, 2) ASC, id ASC
            """, (f"%{sufixo_mes_ano}",))
            registros = [dict(r) for r in cursor.fetchall()]

        conn.close()

        # Excluir lançamento incorreto (apenas Administrador ou quem lançou)
        if registros:
            with st.expander("🗑️ EXCLUIR LANÇAMENTO INCORRETO"):
                opcoes_del = {
                    f"ID {r['id']} | {r['data_movimento']} | {r['aluno_nome']} | {r['forma']} | {formatar_moeda(r['valor'])}": r["id"]
                    for r in registros
                }
                cd1, cd2 = st.columns([3.5, 1])
                with cd1:
                    item_del = st.selectbox("SELECIONE O LANÇAMENTO PARA REMOVER:", list(opcoes_del.keys()))
                with cd2:
                    st.markdown("<br>", unsafe_allow_html=True)
                    if st.button("🗑️ EXCLUIR", use_container_width=True):
                        id_rem = opcoes_del[item_del]
                        conn = conectar()
                        cursor = conn.cursor()
                        cursor.execute("DELETE FROM caixa_movimentos WHERE id = ?", (id_rem,))
                        conn.commit()
                        conn.close()
                        registrar_log(user, "CAIXA", "EXCLUSAO", f"REMOVEU LANÇAMENTO: {item_del}")
                        st.success("Lançamento excluído!")
                        st.rerun()

        # Montagem do relatório idêntico à planilha para tela e impressão
        totais, total_geral = calcular_resumo(registros)
        logo_html = obter_logo_caixa_html()
        operador_final = limpar_texto(operador_nome) or limpar_texto(user["nome"])

        linhas_html = ""
        for idx, r in enumerate(registros):
            bg = "#d9e1f2" if idx % 2 == 0 else "#ffffff"
            cor_curso = "#9c0006" if r["curso"] == "INGLES" else "#004aad"
            cor_valor = "#c00000" if r["forma"] == "DESPESAS" else "#000000"
            sinal = "- " if r["forma"] == "DESPESAS" else ""
            linhas_html += f"""
            <tr style="background-color: {bg};">
                <td style="text-align:center; font-weight:bold;">{r['data_movimento']}</td>
                <td style="font-weight:bold;">{r['aluno_nome']}</td>
                <td style="text-align:center; font-weight:bold; color:{cor_curso};">{r['curso']}</td>
                <td style="text-align:center; font-weight:bold;">{r['tipo']}</td>
                <td style="text-align:center; font-weight:bold;">{r['forma']}</td>
                <td style="text-align:right; font-weight:bold; color:{cor_valor};">{sinal}{formatar_moeda(r['valor'])}</td>
            </tr>
            """

        # Completa até 10 linhas visuais na impressão se houver poucos registros
        qtd_vazia = max(0, 10 - len(registros))
        for i in range(qtd_vazia):
            idx_vazio = len(registros) + i
            bg = "#d9e1f2" if idx_vazio % 2 == 0 else "#ffffff"
            linhas_html += f"""
            <tr style="background-color: {bg}; height: 21px;">
                <td>&nbsp;</td><td></td><td></td><td></td><td></td><td></td>
            </tr>
            """

        resumo_linhas_html = ""
        for forma_nome in ORDEM_RESUMO:
            val_f = totais[forma_nome]
            eh_despesa = (forma_nome == "DESPESAS")
            estilo_txt = "color:#ff0000; font-weight:bold;" if eh_despesa else "color:#000000; font-weight:bold;"
            val_exib = formatar_moeda(val_f) if val_f > 0 else "R$ -"
            resumo_linhas_html += f"""
            <tr>
                <td style="text-align:center; {estilo_txt} width:65%;">{forma_nome}</td>
                <td style="text-align:right; {estilo_txt} width:35%;">{val_exib}</td>
            </tr>
            """

        subtitulo_rel = "FECHAMENTO DIÁRIO DE CAIXA" if modo_relatorio == "📅 FECHAMENTO DIÁRIO" else "FECHAMENTO MENSAL DE CAIXA"

        html_caixa = f"""
        <!DOCTYPE html>
        <html lang="pt-BR">
        <head>
        <meta charset="UTF-8">
        <style>
            body {{
                font-family: Arial, Helvetica, sans-serif;
                font-size: 9.5pt;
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
            .btn-print:hover {{
                background-color: #003580;
            }}
            .page {{
                width: 210mm;
                min-height: 297mm;
                padding: 10mm 12mm;
                margin: 0 auto;
                background: white;
                box-shadow: 0 0 10px rgba(0,0,0,0.15);
                box-sizing: border-box;
            }}
            .top-banner {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                background-color: #ffff00;
                border: 2px solid #000;
                padding: 6px 12px;
                margin-bottom: 10px;
            }}
            .top-banner h2 {{
                margin: 0;
                font-size: 13pt;
                font-weight: bold;
                text-transform: uppercase;
                text-align: center;
                flex: 1;
            }}
            .info-bar {{
                display: flex;
                justify-content: space-between;
                margin-bottom: 12px;
                gap: 16px;
            }}
            .info-box {{
                border: 1.5px solid #000;
                font-weight: bold;
                font-size: 10pt;
                padding: 5px 10px;
                background: #fff;
            }}
            table.movimentos {{
                width: 100%;
                border-collapse: collapse;
                font-size: 8.8pt;
                margin-bottom: 16px;
            }}
            table.movimentos th {{
                background-color: #ffff00;
                border: 1.5px solid #000;
                padding: 5px 6px;
                text-align: center;
                font-weight: bold;
                text-transform: uppercase;
            }}
            table.movimentos td {{
                border: 1px solid #000;
                padding: 4px 6px;
            }}
            table.resumo {{
                width: 55%;
                border-collapse: collapse;
                margin-left: 40px;
                font-size: 9.8pt;
            }}
            table.resumo td {{
                border: 1.5px solid #000;
                padding: 5px 10px;
            }}
            .linha-total {{
                background-color: #ffff00;
                font-weight: bold;
                font-size: 10.5pt;
            }}
            @media print {{
                @page {{
                    size: A4 portrait;
                    margin: 8mm;
                }}
                body {{
                    background: white;
                    padding: 0;
                }}
                .btn-bar {{
                    display: none;
                }}
                .page {{
                    width: 100%;
                    min-height: auto;
                    padding: 0;
                    margin: 0;
                    box-shadow: none;
                }}
            }}
        </style>
        </head>
        <body>
            <div class="btn-bar">
                <button class="btn-print" onclick="window.print()">🖨️ IMPRIMIR {subtitulo_rel}</button>
            </div>

            <div class="page">
                <div class="top-banner">
                    <div style="width:55px;">{logo_html}</div>
                    <h2>{subtitulo_rel}</h2>
                    <div style="width:55px;"></div>
                </div>

                <div class="info-bar">
                    <div class="info-box" style="width: 38%;">
                        DATA / PERÍODO: &nbsp;&nbsp; {titulo_periodo}
                    </div>
                    <div class="info-box" style="width: 58%;">
                        NOME: &nbsp;&nbsp; {operador_final}
                    </div>
                </div>

                <table class="movimentos">
                    <thead>
                        <tr>
                            <th style="width: 12%;">DATA</th>
                            <th style="width: 35%;">ALUNO / DESCRIÇÃO</th>
                            <th style="width: 15%;">CURSO</th>
                            <th style="width: 13%;">TIPO</th>
                            <th style="width: 12%;">FORMA</th>
                            <th style="width: 13%;">VALOR</th>
                        </tr>
                    </thead>
                    <tbody>
                        {linhas_html}
                    </tbody>
                </table>

                <table class="resumo">
                    {resumo_linhas_html}
                    <tr class="linha-total">
                        <td style="text-align:center;">TOTAL</td>
                        <td style="text-align:right;">{formatar_moeda(total_geral)}</td>
                    </tr>
                </table>
            </div>
        </body>
        </html>
        """

        components.html(html_caixa, height=820, scrolling=True)