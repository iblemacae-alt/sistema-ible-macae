import os
import base64
import calendar
from datetime import datetime
import streamlit as st
import streamlit.components.v1 as components
from database import conectar, registrar_log
from utils import data_por_extenso, limpar_texto

MESES_PT = {
    1: "janeiro",
    2: "fevereiro",
    3: "março",
    4: "abril",
    5: "maio",
    6: "junho",
    7: "julho",
    8: "agosto",
    9: "setembro",
    10: "outubro",
    11: "novembro",
    12: "dezembro",
}


def formatar_moeda(valor):
    try:
        v = float(valor or 0.0)
    except (ValueError, TypeError):
        v = 0.0
    texto = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def valor_por_extenso_brl(valor):
    """Converte um valor numérico (ex: 2450.50) para extenso em reais e centavos."""
    try:
        v = round(float(valor or 0.0), 2)
    except (ValueError, TypeError):
        v = 0.0

    inteiro = int(v)
    centavos = int(round((v - inteiro) * 100))

    unidades = ["", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove"]
    especiais = [
        "dez", "onze", "doze", "treze", "quatorze", "quinze",
        "dezesseis", "dezessete", "dezoito", "dezenove"
    ]
    dezenas = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
    centenas = [
        "", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos",
        "seiscentos", "setecentos", "oitocentos", "novecentos"
    ]

    def grupo_ate_999(n):
        if n == 0:
            return ""
        if n == 100:
            return "cem"
        partes = []
        c = n // 100
        resto = n % 100
        d = resto // 10
        u = resto % 10

        if c > 0:
            partes.append(centenas[c])
        if 10 <= resto <= 19:
            partes.append(especiais[resto - 10])
        else:
            if d > 0:
                partes.append(dezenas[d])
            if u > 0:
                partes.append(unidades[u])
        return " e ".join(partes)

    def numero_inteiro_extenso(n):
        if n == 0:
            return "zero"
        milhares = n // 1000
        resto = n % 1000
        partes = []
        if milhares > 0:
            if milhares == 1:
                partes.append("mil")
            else:
                partes.append(f"{grupo_ate_999(milhares)} mil")
        if resto > 0:
            if milhares > 0 and (resto < 100 or resto % 100 == 0):
                partes.append(f"e {grupo_ate_999(resto)}")
            else:
                partes.append(grupo_ate_999(resto))
        return " ".join(partes)

    resultado = []
    if inteiro > 0:
        moeda_txt = "real" if inteiro == 1 else "reais"
        resultado.append(f"{numero_inteiro_extenso(inteiro)} {moeda_txt}")
    if centavos > 0:
        cent_txt = "centavo" if centavos == 1 else "centavos"
        resultado.append(f"{numero_inteiro_extenso(centavos)} {cent_txt}")

    if not resultado:
        return "zero reais"
    return " e ".join(resultado)


def data_nasc_extenso(data_str):
    """Converte DD/MM/AAAA para 'DIA de MÊS de ANO'."""
    try:
        dt = datetime.strptime((data_str or "").strip(), "%d/%m/%Y")
        return f"{dt.day:02d} de {MESES_PT[dt.month]} de {dt.year}"
    except Exception:
        return "___ de ____________ de ____"


def mes_ano_extenso(data_str):
    """Converte DD/MM/AAAA para 'MÊS de ANO'."""
    try:
        dt = datetime.strptime((data_str or "").strip(), "%d/%m/%Y")
        return f"{MESES_PT[dt.month]} de {dt.year}"
    except Exception:
        return ""


def somar_meses(data_base, meses):
    mes_total = data_base.month - 1 + meses
    ano = data_base.year + mes_total // 12
    mes = mes_total % 12 + 1
    ultimo_dia = calendar.monthrange(ano, mes)[1]
    dia = min(data_base.day, ultimo_dia)
    return datetime(ano, mes, dia)


def formatar_horario_declaracao(horario_str):
    """Converte '08:00 AS 10:00' para '08:00 às 10:00'."""
    h = (horario_str or "").strip()
    if not h:
        return "____ às ____"
    return h.lower().replace(" as ", " às ")


def obter_logo_html():
    for nome_arq, mime in [("logo.png", "image/png"), ("logo.jpg", "image/jpeg"), ("logo.jpeg", "image/jpeg")]:
        if os.path.exists(nome_arq):
            with open(nome_arq, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")
            return f'<img src="data:{mime};base64,{b64}" style="width:82px; height:82px; border-radius:50%; object-fit:cover;" />'
    return ""


def tela_declaracoes():
    user = st.session_state.usuario_info

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("📑 EMISSÃO DE DECLARAÇÕES DO ALUNO")
    with col_t2:
        if st.button("⬅️ VOLTAR PARA ALUNOS", use_container_width=True):
            st.session_state.tela_atual = "alunos"
            st.rerun()

    st.divider()

    aluno_id = (
        st.session_state.get("aluno_declaracao_id")
        or st.session_state.get("aluno_contrato_id")
        or st.session_state.get("aluno_id")
    )

    conn = conectar()
    cursor = conn.cursor()

    if not aluno_id:
        cursor.execute("SELECT id, nome, curso FROM alunos ORDER BY nome")
        lista_todos = cursor.fetchall()
        if not lista_todos:
            conn.close()
            st.warning("Nenhum aluno cadastrado no sistema.")
            return
        mapa_al = {
            f"CÓD. {a['id']} - {limpar_texto(a['nome'])} ({limpar_texto(a['curso']) or 'SEM CURSO'})": a["id"]
            for a in lista_todos
        }
        escolha_al = st.selectbox("🔍 SELECIONE O ALUNO:", list(mapa_al.keys()))
        aluno_id = mapa_al[escolha_al]

    cursor.execute("SELECT * FROM alunos WHERE id = ?", (aluno_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        st.error("Aluno não encontrado no banco de dados.")
        return
    al = dict(row)

    # Busca turma vinculada (prioriza ATIVA, senão a mais recente)
    cursor.execute("""
        SELECT t.id, t.descricao, t.curso, t.dia_semana, t.horario, t.data_inicio, t.data_termino, t.status
        FROM turma_alunos ta
        JOIN turmas t ON ta.turma_id = t.id
        WHERE ta.aluno_id = ?
        ORDER BY CASE WHEN t.status = 'ATIVA' THEN 0 ELSE 1 END, t.id DESC
        LIMIT 1
    """, (aluno_id,))
    turma_row = cursor.fetchone()
    turma_vinc = dict(turma_row) if turma_row else {}

    # Busca contratos / períodos do aluno (se existir)
    contratos_al = []
    try:
        cursor.execute("""
            SELECT * FROM aluno_contratos
            WHERE aluno_id = ?
            ORDER BY periodo_num DESC
        """, (aluno_id,))
        contratos_al = [dict(r) for r in cursor.fetchall()]
    except Exception:
        contratos_al = []

    # Busca todas as parcelas do aluno para apuração da Declaração de Imposto
    cursor.execute("""
        SELECT * FROM aluno_parcelas
        WHERE aluno_id = ?
        ORDER BY numero_parcela
    """, (aluno_id,))
    todas_parcelas = [dict(r) for r in cursor.fetchall()]
    conn.close()

    contrato_atual = contratos_al[0] if contratos_al else al

    # Dados básicos padronizados
    al_nome = limpar_texto(al.get("nome"))
    al_nasc_ext = data_nasc_extenso(al.get("nascimento"))

    if al.get("mesmo_beneficiario") == 1:
        resp_nome = al_nome
        resp_cpf = al.get("cpf") or "___.___.___-__"
    else:
        resp_nome = limpar_texto(al.get("cont_nome")) or al_nome
        resp_cpf = al.get("cont_cpf") or al.get("cpf") or "___.___.___-__"

    curso_atual = limpar_texto(
        (turma_vinc.get("curso") if turma_vinc else "")
        or contrato_atual.get("curso")
        or al.get("curso")
    ) or "____________"

    dia_semana_atual = limpar_texto(
        (turma_vinc.get("dia_semana") if turma_vinc else "")
        or contrato_atual.get("dia_semana_curso")
        or al.get("dia_semana_curso")
    ) or "____________"

    horario_atual = formatar_horario_declaracao(
        (turma_vinc.get("horario") if turma_vinc else "")
        or contrato_atual.get("horario_curso")
        or al.get("horario_curso")
    )

    turma_nome_atual = limpar_texto(turma_vinc.get("descricao")) if turma_vinc else "SEM TURMA"

    # Previsão de término (tenta data_termino da turma; senão calcula pelo início + qtd_parcelas/meses)
    termino_ext = ""
    if turma_vinc and turma_vinc.get("data_termino"):
        termino_ext = mes_ano_extenso(turma_vinc["data_termino"])
    if not termino_ext:
        ini_ref = contrato_atual.get("inicio_previsto") or al.get("inicio_previsto") or ""
        qtd_meses_ref = int(contrato_atual.get("qtd_parcelas") or al.get("qtd_parcelas") or 12)
        try:
            dt_ini_ref = datetime.strptime(ini_ref, "%d/%m/%Y")
            dt_fim_calc = somar_meses(dt_ini_ref, max(qtd_meses_ref - 1, 0))
            termino_ext = f"{MESES_PT[dt_fim_calc.month]} de {dt_fim_calc.year}"
        except Exception:
            termino_ext = "____________ de ____"

    # Seletor do modelo de declaração
    st.markdown(f"**ALUNO SELECIONADO:** `CÓD. {al['id']} - {al_nome}`")

    tipo_decl = st.radio(
        "📋 ESCOLHA O MODELO DE DECLARAÇÃO:",
        [
            "1️⃣ DECLARAÇÃO DE ESTUDANTE",
            "2️⃣ DECLARAÇÃO DE IMPOSTO (IR / PAGAMENTOS)",
            "3️⃣ DECLARAÇÃO DE TRANSFERÊNCIA DE TURMA",
        ],
        horizontal=True,
    )

    titulo_documento = ""
    corpo_html = ""
    assinatura_nome = "IBLE Macaé"
    tipo_log = ""

    # ==========================================================
    # MODELO 1: DECLARAÇÃO DE ESTUDANTE
    # ==========================================================
    if tipo_decl.startswith("1️⃣"):
        tipo_log = "DECLARACAO DE ESTUDANTE"
        with st.expander("✏️ Conferir / Ajustar dados antes de imprimir (opcional)", expanded=False):
            e1, e2, e3, e4 = st.columns(4)
            with e1:
                curso_est = st.text_input("Curso", value=curso_atual)
            with e2:
                dia_est = st.text_input("Dia da semana", value=dia_semana_atual)
            with e3:
                hor_est = st.text_input("Horário (ex: 08:00 às 10:00)", value=horario_atual)
            with e4:
                term_est = st.text_input("Previsão de término (MÊS de ANO)", value=termino_ext)

        titulo_documento = "DECLARAÇÃO DE ESTUDANTE"
        corpo_html = f"""
            <p class="paragrafo">
                Declaramos, para os devidos fins, que <strong>{al_nome}</strong>, nascido(a) em <strong>{al_nasc_ext}</strong>,
                encontra-se devidamente matriculado(a) nesta instituição no curso de <strong>{limpar_texto(curso_est)}</strong>,
                no dia de <strong>{limpar_texto(dia_est)}</strong>, no horário das <strong>{hor_est}</strong>,
                com previsão de término para <strong>{term_est}</strong>.
            </p>
            <p class="paragrafo">
                Declaramos ainda que o(a) referido(a) aluno(a) frequenta regularmente as aulas até a presente data.
                Firmamos a presente declaração.
            </p>
        """
        assinatura_nome = "IBLE Macaé"

    # ==========================================================
    # MODELO 2: DECLARAÇÃO DE IMPOSTO
    # ==========================================================
    elif tipo_decl.startswith("2️⃣"):
        tipo_log = "DECLARACAO DE IMPOSTO"
        ano_atual = datetime.now().year
        anos_disponiveis = sorted({ano_atual, ano_atual - 1, ano_atual - 2}, reverse=True)

        with st.container(border=True):
            st.markdown("**💰 APURAÇÃO AUTOMÁTICA DE PAGAMENTOS PARA DECLARAÇÃO DE IMPOSTO**")
            ic1, ic2, ic3 = st.columns([1.2, 2.2, 2.6])
            with ic1:
                ano_ref = st.selectbox("ANO-CALENDÁRIO:", anos_disponiveis, index=0)
            with ic2:
                incluir_taxa = st.checkbox(
                    "Incluir Taxa de Matrícula / Renovação paga neste ano",
                    value=True,
                )

            # Filtra parcelas pagas no ano escolhido (pela data_pagamento ou vencimento)
            parcelas_ano = []
            for p in todas_parcelas:
                if p.get("pago") == 1:
                    dt_ref_p = (p.get("data_pagamento") or p.get("vencimento") or "").strip()
                    if dt_ref_p.endswith(f"/{ano_ref}"):
                        parcelas_ano.append((dt_ref_p, float(p.get("valor") or 0.0)))

            soma_parcelas_ano = sum(v for _, v in parcelas_ano)

            # Soma taxas de matrícula/renovação dos contratos do ano escolhido
            soma_taxas_ano = 0.0
            datas_taxas = []
            if incluir_taxa:
                lista_c_ref = contratos_al if contratos_al else [al]
                for c_item in lista_c_ref:
                    dt_c = (c_item.get("data_contrato") or c_item.get("data_cadastro") or c_item.get("inicio_previsto") or "").strip()
                    v_m = float(c_item.get("valor_matricula") or 0.0)
                    if v_m > 0 and dt_c.endswith(f"/{ano_ref}"):
                        soma_taxas_ano += v_m
                        datas_taxas.append(dt_c)

            valor_calculado = round(soma_parcelas_ano + soma_taxas_ano, 2)

            # Calcula período inicial e final (MÊS de ANO a MÊS de ANO)
            datas_validas_ano = []
            for dt_s, _ in parcelas_ano:
                try:
                    datas_validas_ano.append(datetime.strptime(dt_s, "%d/%m/%Y"))
                except Exception:
                    pass
            for dt_s in datas_taxas:
                try:
                    datas_validas_ano.append(datetime.strptime(dt_s, "%d/%m/%Y"))
                except Exception:
                    pass

            if datas_validas_ano:
                datas_validas_ano.sort()
                dt_min = datas_validas_ano[0]
                dt_max = datas_validas_ano[-1]
                periodo_ini_sug = f"{MESES_PT[dt_min.month]} de {dt_min.year}"
                periodo_fim_sug = f"{MESES_PT[dt_max.month]} de {dt_max.year}"
            else:
                periodo_ini_sug = f"janeiro de {ano_ref}"
                periodo_fim_sug = f"dezembro de {ano_ref}"

            with ic3:
                st.info(
                    f"Parcelas pagas em {ano_ref}: **{len(parcelas_ano)}** ({formatar_moeda(soma_parcelas_ano)}) | "
                    f"Taxas: **{formatar_moeda(soma_taxas_ano)}**"
                )

            ia1, ia2, ia3, ia4 = st.columns([2.2, 1.3, 1.3, 1.3])
            with ia1:
                resp_imp = st.text_input("Nome Responsável ou Aluno(a) Maior", value=resp_nome)
            with ia2:
                valor_final_imp = st.number_input(
                    "Valor Total (R$)",
                    min_value=0.0,
                    step=10.0,
                    value=float(valor_calculado),
                )
            with ia3:
                per_ini_imp = st.text_input("Período Inicial (MÊS de ANO)", value=periodo_ini_sug)
            with ia4:
                per_fim_imp = st.text_input("Período Final (MÊS de ANO)", value=periodo_fim_sug)

        valor_fmt_imp = formatar_moeda(valor_final_imp)
        valor_ext_imp = valor_por_extenso_brl(valor_final_imp)

        titulo_documento = "DECLARAÇÃO"
        corpo_html = f"""
            <p class="paragrafo">
                Declaro para os devidos fins que <strong>JSM VIANNA ENSINO DE IDIOMAS (IBLE-MACAÉ)</strong>,
                inscrito no <strong>CNPJ – 23.825.224/0001-38</strong> recebeu do(a) Sr(a). <strong>{limpar_texto(resp_imp)}</strong>,
                o valor de <strong>{valor_fmt_imp} ({valor_ext_imp})</strong>, por serviços prestados referente ao curso de
                <strong>{curso_atual}</strong> do(a) aluno(a) <strong>{al_nome}</strong> no período de
                <strong>{per_ini_imp}</strong> a <strong>{per_fim_imp}</strong>.
            </p>
            <p class="paragrafo">
                Sem mais, colocamo-nos a disposição para maiores esclarecimentos.
            </p>
        """
        assinatura_nome = "IBLE Macaé"

    # ==========================================================
    # MODELO 3: DECLARAÇÃO DE TRANSFERÊNCIA
    # ==========================================================
    else:
        tipo_log = "DECLARACAO DE TRANSFERENCIA"
        with st.expander("✏️ Conferir dados da turma atual antes de imprimir (campos de destino ficam em branco para preencher à mão)", expanded=False):
            t1, t2, t3, t4 = st.columns(4)
            with t1:
                resp_tr = st.text_input("Responsável / Aluno Maior", value=resp_nome)
            with t2:
                cpf_tr = st.text_input("CPF", value=resp_cpf)
            with t3:
                turma_orig_tr = st.text_input("Turma Atual", value=turma_nome_atual)
            with t4:
                hor_orig_tr = st.text_input("Horário Atual", value=horario_atual)

        titulo_documento = "DECLARAÇÃO DE TRANSFERÊNCIA"
        corpo_html = f"""
            <p class="paragrafo">
                Eu, <strong>{limpar_texto(resp_tr)}</strong>, portador do CPF <strong>{cpf_tr}</strong>,
                declaro ter solicitado a transferência de turma do curso de <strong>{curso_atual}</strong>
                do(a) aluno(a) <strong>{al_nome}</strong>, da (<strong>{limpar_texto(turma_orig_tr)}</strong>),
                no dia de <strong>{dia_semana_atual}</strong>, no horário das <strong>{hor_orig_tr}</strong>,
                para a turma __________________________, no dia de __________________________,
                no horário das ______ às ______, de acordo com a disponibilidade do(a) aluno(a).
            </p>
            <p class="paragrafo">
                Estou ciente de que poderão ocorrer alterações na previsão de conclusão do curso, bem como os pagamentos
                deverão ser realizados conforme as datas estabelecidas nos boletos.
            </p>
            <p class="paragrafo">
                Declaro, ainda, estar ciente de que a presente transferência está sendo realizada em caráter excepcional,
                com isenção de taxa nesta solicitação, não se aplicando a futuras alterações, que poderão estar sujeitas
                à cobrança de taxa administrativa vigente.
            </p>
        """
        assinatura_nome = limpar_texto(resp_tr)

    if st.button("📝 REGISTRAR EMISSÃO NO LOG", key="btn_log_decl"):
        registrar_log(user, "DECLARACOES", tipo_log, f"EMITIU {tipo_log} PARA ALUNO CÓD. {al['id']} - {al_nome}")
        st.success("Emissão registrada no histórico de auditoria!")

    data_extenso = data_por_extenso()
    logo_html = obter_logo_html()

    html_declaracao = f"""
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
    <meta charset="UTF-8">
    <style>
        body {{
            font-family: Arial, Helvetica, sans-serif;
            font-size: 12pt;
            line-height: 1.75;
            color: #000;
            background: #f0f2f6;
            margin: 0;
            padding: 14px;
        }}
        .btn-bar {{
            text-align: center;
            margin-bottom: 14px;
        }}
        .btn-print {{
            background-color: #004aad;
            color: white;
            border: none;
            padding: 10px 26px;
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
            padding: 22mm 20mm;
            margin: 0 auto;
            background: white;
            box-shadow: 0 0 10px rgba(0,0,0,0.15);
            box-sizing: border-box;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }}
        .cabecalho-escola {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            border-bottom: 1.5px solid #000;
            padding-bottom: 12px;
            margin-bottom: 28px;
        }}
        .escola-dados {{
            font-size: 9.5pt;
            line-height: 1.4;
        }}
        .data-local {{
            text-align: right;
            font-size: 11.5pt;
            margin-bottom: 34px;
        }}
        .titulo-decl {{
            text-align: center;
            font-size: 14pt;
            font-weight: bold;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 34px;
            text-decoration: underline;
        }}
        p.paragrafo {{
            text-align: justify;
            text-indent: 38px;
            margin: 0 0 20px 0;
            font-size: 12pt;
            line-height: 1.85;
        }}
        .bloco-assinatura {{
            margin-top: 70px;
            margin-bottom: 40px;
            text-align: center;
        }}
        .linha-ass {{
            width: 340px;
            border-top: 1px solid #000;
            margin: 0 auto 6px auto;
            padding-top: 6px;
            font-weight: bold;
            font-size: 11.5pt;
        }}
        @media print {{
            @page {{
                size: A4 portrait;
                margin: 12mm;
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
                min-height: 270mm;
                padding: 10mm 12mm;
                margin: 0;
                box-shadow: none;
            }}
        }}
    </style>
    </head>
    <body>
        <div class="btn-bar">
            <button class="btn-print" onclick="window.print()">🖨️ IMPRIMIR DECLARAÇÃO / SALVAR PDF</button>
        </div>

        <div class="page">
            <div>
                <div class="cabecalho-escola">
                    <div class="escola-dados">
                        <strong style="font-size:11pt;">IBLE Macaé — JSM VIANNA ENSINO DE IDIOMAS</strong><br>
                        CNPJ: 23.825.224/0001-38<br>
                        Rua Doutor Bueno, nº 45 — Centro — CEP 27913-190 — Macaé / RJ
                    </div>
                    <div>{logo_html}</div>
                </div>

                <div class="data-local">
                    Macaé, {data_extenso}.
                </div>

                <div class="titulo-decl">
                    {titulo_documento}
                </div>

                {corpo_html}
            </div>

            <div class="bloco-assinatura">
                <div class="linha-ass">
                    {assinatura_nome}
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    components.html(html_declaracao, height=1120, scrolling=True)