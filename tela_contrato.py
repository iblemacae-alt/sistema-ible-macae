import os
import base64
import streamlit as st
import streamlit.components.v1 as components
from database import conectar
from utils import data_por_extenso, limpar_texto


def formatar_moeda(valor):
    """Formata número float no padrão R$ 2.667,00."""
    try:
        v = float(valor or 0.0)
    except (ValueError, TypeError):
        v = 0.0
    texto = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def obter_logo_contrato_html():
    """Retorna tag <img> em Base64 com borda circular se logo.png ou logo.jpg existir."""
    for nome_arq, mime in [("logo.png", "image/png"), ("logo.jpg", "image/jpeg"), ("logo.jpeg", "image/jpeg")]:
        if os.path.exists(nome_arq):
            with open(nome_arq, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")
            return f'<img src="data:{mime};base64,{b64}" style="width:74px; height:74px; border-radius:50%; object-fit:cover;" />'
    return ""


def tela_contrato():
    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("📄 TELA 4 — CONTRATO DE PRESTAÇÃO DE SERVIÇOS EDUCACIONAIS")
    with col_t2:
        if st.button("⬅️ VOLTAR PARA ALUNOS", use_container_width=True):
            st.session_state.tela_atual = "alunos"
            st.rerun()

    st.divider()

    aluno_id = (
        st.session_state.get("contrato_aluno_id")
        or st.session_state.get("aluno_contrato_id")
        or st.session_state.get("aluno_id")
        or st.session_state.get("aluno_selecionado_id")
    )
    periodo_id_pref = st.session_state.get("aluno_contrato_periodo_id")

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
        escolha_al = st.selectbox("🔍 SELECIONE O ALUNO PARA GERAR O CONTRATO:", list(mapa_al.keys()))
        aluno_id = mapa_al[escolha_al]

    cursor.execute("SELECT * FROM alunos WHERE id = ?", (aluno_id,))
    row = cursor.fetchone()

    cursor.execute("""
        SELECT t.data_inicio, t.dia_semana, t.horario, t.curso
        FROM turma_alunos ta
        JOIN turmas t ON ta.turma_id = t.id
        WHERE ta.aluno_id = ?
        ORDER BY ta.id DESC LIMIT 1
    """, (aluno_id,))
    turma_vinc = cursor.fetchone()

    # Busca histórico de períodos / contratos do aluno (caso a tabela já exista)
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

    conn.close()

    if not row:
        st.error("Aluno não encontrado no banco de dados.")
        return

    al = dict(row)

    # Permite selecionar qual período/contrato imprimir caso o aluno tenha renovações
    contrato_ativo = {}
    if contratos_al:
        mapa_periodos = {
            f"{c['periodo_num']}º PERÍODO — {c['tipo_contrato']} | {c['curso']} | INÍCIO: {c['inicio_previsto'] or '-'} [{c['status_contrato']}]": c
            for c in contratos_al
        }
        labels_periodos = list(mapa_periodos.keys())
        idx_padrao_per = 0
        if periodo_id_pref:
            for idx_p, c_item in enumerate(contratos_al):
                if c_item["id"] == periodo_id_pref:
                    idx_padrao_per = idx_p
                    break

        per_escolhido_lbl = st.selectbox(
            "📑 PERÍODO / CONTRATO SELECIONADO PARA IMPRESSÃO:",
            labels_periodos,
            index=idx_padrao_per,
        )
        contrato_ativo = mapa_periodos[per_escolhido_lbl]

    fonte_dados = contrato_ativo if contrato_ativo else al
    periodo_num = int(contrato_ativo.get("periodo_num") or 1) if contrato_ativo else 1
    eh_renovacao = (periodo_num > 1)

    al_nome = limpar_texto(al.get("nome"))
    al_nasc = al.get("nascimento") or "-"

    if al.get("mesmo_beneficiario") == 1:
        resp_nome = al_nome
        resp_nasc = al_nasc
        resp_cpf = al.get("cpf") or "-"
        resp_rg = limpar_texto(al.get("rg")) or "-"
    else:
        resp_nome = limpar_texto(al.get("cont_nome")) or al_nome
        resp_nasc = al.get("cont_nascimento") or "-"
        resp_cpf = al.get("cont_cpf") or al.get("cpf") or "-"
        resp_rg = limpar_texto(al.get("cont_rg")) or limpar_texto(al.get("rg")) or "-"

    curso_str = limpar_texto(fonte_dados.get("curso") or al.get("curso") or (turma_vinc["curso"] if turma_vinc else ""))
    chk_ingles = "☑" if "INGLES" in curso_str else "☐"
    chk_info = "☑" if "INFORMATICA" in curso_str else "☐"
    chk_gestao = "☑" if "GESTAO" in curso_str else "☐"
    chk_libras = "☑" if "LIBRAS" in curso_str else "☐"
    outro_curso_txt = ""
    if curso_str and chk_ingles == "☐" and chk_info == "☐" and chk_gestao == "☐" and chk_libras == "☐":
        outro_curso_txt = f" &nbsp;&nbsp; OUTRO: <strong>☑ {curso_str}</strong>"

    carga_h = fonte_dados.get("carga_horaria") or 92
    inicio_prev = fonte_dados.get("inicio_previsto") or (turma_vinc["data_inicio"] if turma_vinc else "") or "&nbsp;&nbsp;&nbsp;&nbsp;/&nbsp;&nbsp;&nbsp;&nbsp;/&nbsp;&nbsp;&nbsp;&nbsp;"
    dia_sem = limpar_texto(fonte_dados.get("dia_semana_curso") or (turma_vinc["dia_semana"] if turma_vinc else "")) or "&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"
    horario_c = limpar_texto(fonte_dados.get("horario_curso") or (turma_vinc["horario"] if turma_vinc else "")) or "&nbsp;&nbsp;&nbsp;&nbsp;:&nbsp;&nbsp;&nbsp;&nbsp; AS &nbsp;&nbsp;&nbsp;&nbsp;:&nbsp;&nbsp;&nbsp;&nbsp;"

    qtd_p = int(fonte_dados.get("qtd_parcelas") or 0)
    v_parc_num = float(fonte_dados.get("valor_parcela") or 0.0)
    v_mat_num = float(fonte_dados.get("valor_matricula") or 0.0)
    v_cheio_num = float(fonte_dados.get("valor_total_cheio") or 0.0)
    v_desconto_num = (qtd_p * v_parc_num) + v_mat_num
    if v_cheio_num <= 0:
        v_cheio_num = v_desconto_num

    v_cheio = formatar_moeda(v_cheio_num)
    v_desconto = formatar_moeda(v_desconto_num)
    v_mat = formatar_moeda(v_mat_num)
    v_parc = formatar_moeda(v_parc_num)
    dia_venc = int(fonte_dados.get("dia_vencimento") or 10)

    if eh_renovacao:
        titulo_doc = f"CONTRATO DE RENOVAÇÃO DE MATRÍCULA ({periodo_num}º PERÍODO) — CURSO LIVRE E RESPONSABILIDADE FINANCEIRA"
        numero_contrato_txt = f"CONTRATO Nº {al['id']:04d}-{periodo_num} ({periodo_num}º PER.)"
        label_taxa_txt = "TAXA RENOVAÇÃO MATRÍCULA"
    else:
        titulo_doc = "CONTRATO DE PRESTAÇÃO DE SERVIÇOS DE CURSO LIVRE E RESPONSABILIDADE FINANCEIRA"
        numero_contrato_txt = f"CONTRATO Nº {al['id']:04d}"
        label_taxa_txt = "MATRÍCULA"

    data_extenso = data_por_extenso()
    logo_html = obter_logo_contrato_html()

    st.info("Contrato configurado em **2 folhas A4** com fonte ampliada e espaçamento equilibrado. Clique em **IMPRIMIR CONTRATO** para enviar à impressora ou salvar em PDF.")

    html_contrato = f"""
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
    <meta charset="UTF-8">
    <style>
        body {{
            font-family: Arial, Helvetica, sans-serif;
            font-size: 9.8pt;
            line-height: 1.38;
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
            margin: 0 auto 16px auto;
            background: white;
            box-shadow: 0 0 10px rgba(0,0,0,0.15);
            box-sizing: border-box;
        }}
        .page-break {{
            page-break-before: always;
            break-before: page;
        }}
        .titulo-principal {{
            text-align: center;
            font-size: 11.2pt;
            font-weight: bold;
            text-transform: uppercase;
            margin: 0 0 9px 0;
            padding-bottom: 5px;
            border-bottom: 1.5px solid #000;
        }}
        table.cabecalho {{
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 9px;
            font-size: 9.2pt;
        }}
        table.cabecalho td {{
            border: 1px solid #000;
            padding: 4.5px 7px;
            vertical-align: middle;
        }}
        .empresa-box {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
        }}
        .empresa-info {{
            font-size: 8.4pt;
            line-height: 1.32;
        }}
        .quadro-financeiro {{
            border: 1.5px solid #000;
            background-color: #f8f9fa;
            padding: 9px 11px;
            margin: 10px 0;
            font-size: 9.5pt;
            line-height: 1.75;
            font-weight: bold;
        }}
        p.clausula {{
            margin: 5.5px 0;
            text-align: justify;
            font-size: 9.5pt;
            line-height: 1.36;
        }}
        .subtitulo-sec {{
            text-align: center;
            font-size: 11.5pt;
            font-weight: bold;
            text-transform: uppercase;
            margin: 0 0 12px 0;
            padding-bottom: 6px;
            border-bottom: 1.5px solid #000;
        }}
        .assinaturas {{
            margin-top: 46px;
            width: 100%;
            display: flex;
            justify-content: space-around;
            gap: 40px;
        }}
        .ass-box {{
            width: 40%;
            text-align: center;
            border-top: 1px solid #000;
            padding-top: 5px;
            font-size: 9.8pt;
            font-weight: bold;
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
            <button class="btn-print" onclick="window.print()">🖨️ IMPRIMIR CONTRATO / SALVAR PDF</button>
        </div>

        <!-- FOLHA 1 -->
        <div class="page">
            <div class="titulo-principal">
                {titulo_doc}
            </div>

            <table class="cabecalho">
                <tr>
                    <td style="width:44%;"><strong>ALUNO:</strong> {al_nome}</td>
                    <td style="width:22%;"><strong>D. NASC.:</strong> {al_nasc}</td>
                    <td style="width:34%;"><strong>{numero_contrato_txt}</strong></td>
                </tr>
                <tr>
                    <td><strong>RESPONSÁVEL:</strong> {resp_nome}</td>
                    <td><strong>D. NASC.:</strong> {resp_nasc}</td>
                    <td rowspan="3" style="vertical-align: top;">
                        <div class="empresa-box">
                            <div class="empresa-info">
                                <strong>IBLE Macaé</strong><br>
                                CNPJ: 23.825.224/0001-38<br>
                                JSM VIANNA - ENSINO DE IDIOMAS<br>
                                Rua Doutor Bueno, nº 45.<br>
                                Centro - CEP 27913-190<br>
                                Macaé - RJ
                            </div>
                            <div>{logo_html}</div>
                        </div>
                    </td>
                </tr>
                <tr>
                    <td><strong>CPF:</strong> {resp_cpf}</td>
                    <td><strong>RG:</strong> {resp_rg}</td>
                </tr>
                <tr>
                    <td colspan="2">
                        <strong>CURSO CONTRATADO:</strong> &nbsp;
                        INGLÊS {chk_ingles} &nbsp;&nbsp;
                        INFORMÁTICA {chk_info} &nbsp;&nbsp;
                        GESTÃO {chk_gestao} &nbsp;&nbsp;
                        LIBRAS {chk_libras}{outro_curso_txt}
                    </td>
                </tr>
            </table>

            <p class="clausula">
                Pelo presente instrumento particular as partes supra nominadas e qualificadas, a primeira denominada CONTRATANTE e o segundo denominado CONTRATADO, tem entre si justo e acertado a prestação de serviços Educacionais nos termos e cláusulas a seguir elencadas.
            </p>

            <p class="clausula">
                <strong>1-</strong> O objeto do presente contrato é a prestação de serviços na área de ensino livre através do sistema IBLE CURSOS, em que o CONTRATADO se obriga a ministrar o curso especificado no quadro 01, conforme o período e horários estabelecidos no ato da matrícula/inscrição, nas modalidades de ensino a distância via internet e/ou presencial, em grupo de no mínimo 08 (oito) alunos.
            </p>

            <p class="clausula">
                <strong>2-</strong> A orientação técnica sobre a prestação do serviço relacionada com o curso a ser ministrado, aproveitamento, fixação e distribuição de carga horária, indicação de professores, orientação pedagógica, além de outras providências que a atividade exigir fica por conta do CONTRATADO.
            </p>

            <div class="quadro-financeiro">
                TOTAL DE [ {carga_h} ] HORAS &nbsp;&nbsp;|&nbsp;&nbsp;
                INÍCIO PREVISTO DAS AULAS: [ {inicio_prev} ] &nbsp;&nbsp;|&nbsp;&nbsp;
                DIA: [ {dia_sem} ] &nbsp;&nbsp;|&nbsp;&nbsp;
                HORÁRIO: [ {horario_c} ]<br>
                VALOR TOTAL DO CURSO CONTRATADO = [ {v_cheio} ]<br>
                VALOR TOTAL DO CURSO CONTRATADO COM DESCONTO = [ {v_desconto} ]<br>
                {label_taxa_txt}: [ {v_mat} ] &nbsp;|&nbsp;
                PAGAMENTO EM [ {qtd_p} ] PARCELAS DE [ {v_parc} ] COM VENCIMENTO NO DIA [ {dia_venc:02d} ]
            </div>

            <p class="clausula">
                <strong>3-</strong> Em caso do número de alunos inferior a 08 (oito), para modalidade de cursos presenciais, poderá o CONTRATADO adiar o início das aulas por até 90 dias. Expirado esse prazo, se não completar o número mínimo de alunos, poderá cancelar o curso sem prejuízo pecuniário, motivo de indenização para ambas as partes, ou remanejar os alunos matriculados para outros horários/dias.
            </p>

            <p class="clausula">
                <strong>4-</strong> Em caso de cancelamento de matrícula, transferência ou evasão de 50% ou mais dos alunos do grupo, fica a contratada autorizada a fazer o remanejamento dos alunos remanescentes do grupo para outra turma ou aguardar um novo enquadramento de nível.
            </p>

            <p class="clausula">
                <strong>5-</strong> O CONTRATADO disponibilizará ao CONTRATANTE, livro didático referente ao curso, contendo lições teóricas e práticas (textos para intelecção e exercícios), que deverá ser adquirido pelo CONTRATANTE em até 15 dias a contar do início das aulas.
            </p>

            <p class="clausula">
                <strong>6-</strong> O CONTRATANTE está obrigado ao uso do material didático indicado pelo CONTRATADO, e sua utilização ainda que parcial seja vedada a terceiros.
            </p>

            <p class="clausula">
                <strong>7-</strong> São de inteira responsabilidade do CONTRATANTE a aquisição do material didático disponibilizado pelo CONTRATADO restando este isento de qualquer responsabilidade quanto à deficiência de aprendizado em virtude de falta do referido material.
            </p>

            <p class="clausula">
                <strong>PARÁGRAFO PRIMEIRO:</strong> O curso adquirido é transferível devendo o CONTRATANTE indicar até 72 horas após a aquisição o nome da pessoa a qual realizará o curso, desde que a pessoa indicada atenda os pré-requisitos e tempo hábil para a matrícula.
            </p>

            <p class="clausula">
                <strong>PARÁGRAFO SEGUNDO:</strong> Não serão aceitas desistências ou cancelamentos de matrículas nos últimos 30 dias do encerramento do curso, para cursos superiores há 60 dias.
            </p>

            <p class="clausula">
                <strong>PARÁGRAFO TERCEIRO:</strong> Estarão impedidos da realização das avaliações os alunos que não estiverem com todas as atividades acadêmicas devidamente cumpridas, tais como exercícios e tarefas extraclasses.
            </p>

            <p class="clausula">
                <strong>8-</strong> O CONTRATANTE ou responsável por aluno menor de idade matriculado, responsabiliza-se expressamente por todos os danos por ele causados ao patrimônio da instituição em que for ministrado o curso, bem como pela destruição parcial ou total de carteiras, paredes, banheiros, ventiladores, caixas acústicas e outros, acarretando além da indenização e/ou reposição de todos os bens danificados, também sanções disciplinares desde a advertência até a exclusão.
            </p>

            <p class="clausula">
                <strong>9-</strong> Todas e quaisquer transferências, 2ª chamadas, declarações, certificados e 2ª via de qualquer documento, devem ser requeridos na secretaria, por escrito, em formulário próprio, mediante pagamento conforme a tabela estabelecida pelo CONTRATADO;
            </p>

            <p class="clausula">
                <strong>10-</strong> Os certificados, declarações de conclusão somente serão emitidos após avaliação da frequência do aluno e da média estabelecida como aprovação dos alunos e pagamento das taxas referentes a despesas de registro cartorário.
            </p>

            <p class="clausula">
                <strong>11-</strong> Será obrigatória a renovação de matrícula a cada módulo completado, prazo estabelecido para vigência deste contrato.
            </p>

            <p class="clausula">
                <strong>12-</strong> Pelo presente fica autorizado pelo aluno/responsável o direito de uso de imagem do mesmo desde que explicitamente vinculado à imagem do CONTRATADO em qualquer mídia ou propaganda que venha a ser comercializada na divulgação dos cursos oferecidos.
            </p>
        </div>

        <!-- FOLHA 2: DA RESPONSABILIDADE FINANCEIRA DO CONTRATANTE -->
        <div class="page page-break">
            <div class="subtitulo-sec">
                DA RESPONSABILIDADE FINANCEIRA DO CONTRATANTE
            </div>

            <p class="clausula">
                <strong>1-</strong> O presente contrato tem prazo determinado no quadro 03 da ficha de inscrição apostada no anverso deste;
            </p>

            <p class="clausula">
                <strong>2-</strong> O CONTRATANTE efetuará no ato da matrícula/inscrição o pagamento do valor correspondente ao curso/módulo escolhido, valor este demonstrado no quadro 03, assumindo o compromisso de pagar as parcelas mensais e sucessivas que foram estabelecidas pelo CONTRATADO na data estipulada, sendo facultado o reconhecimento do contrato via e-mail, valendo do referido instrumento eletrônico para comprovação em juízo dos serviços contratados ou dos acordos firmados entre as partes.
            </p>

            <p class="clausula">
                <strong>3-</strong> O pedido de cancelamento da matrícula deverá ser por escrito, com antecedência mínima de 30 dias, bem como o pagamento de todos os valores até a efetiva rescisão contratual, acompanhado da respectiva multa.
            </p>

            <p class="clausula">
                <strong>3.1-</strong> A desistência do curso implica em pagamento integral da mensalidade referente ao mês da desistência, independente da fração de dias em que tenha ocorrido.
            </p>

            <p class="clausula">
                <strong>3.2-</strong> O pagamento da multa, bem como das mensalidades independem do CONTRATANTE ter ou não assistido as aulas, bastando que não tenha formalizado seu pedido de cancelamento.
            </p>

            <p class="clausula">
                <strong>3.3-</strong> O não pagamento das parcelas até o dia do vencimento acordado implicará na incidência de mora, com juros legais e correção monetária, bem como de todas as despesas que o CONTRATADO tiver para o recebimento do débito.
            </p>

            <p class="clausula">
                <strong>3.4-</strong> Os contratantes que forem beneficiados com descontos, por algum motivo especial, perderão este desconto, quando deixarem de pagar a parcela no dia do vencimento.
            </p>

            <p class="clausula">
                <strong>3.5-</strong> O recebimento pelo CONTRATADO de eventual parcela em atraso, sem encargos será interpretado como mera liberalidade, não desconstituindo as condições pertinentes ora avençadas.
            </p>

            <p class="clausula">
                <strong>3.6-</strong> É obrigatório o pagamento integral das parcelas constantes do quadro 03 do curso contratado, mesmo que o encerramento do curso se dê anteriormente à forma de parcelamento estabelecida.
            </p>

            <p class="clausula">
                <strong>3.7-</strong> No caso de não pagamento das parcelas vencidas que trata o item 3.5, não será concedido desconto na renovação de matrícula e parcelas dos módulos posteriores.
            </p>

            <p class="clausula">
                <strong>3.8-</strong> Estarão impedidos os alunos que não estiverem em dia com suas mensalidades de realizarem as avaliações estipuladas pelo CONTRATADO.
            </p>

            <p class="clausula">
                <strong>4-</strong> O CONTRATANTE está ciente que o atraso superior a 30 dias no pagamento de qualquer parcela, implica na suspensão das aulas teóricas e/ou práticas, até a efetiva regularização do débito.
            </p>

            <p class="clausula">
                <strong>PARÁGRAFO PRIMEIRO:</strong> Após a suspensão das aulas, e o acúmulo de 02 (duas) mensalidades em atraso, fica o CONTRATADO autorizado a proceder à inscrição do nome do CONTRATANTE ou de seu responsável nos órgãos de proteção ao Crédito SPC/SERASA, bastando para tanto, em atendimento ao artigo 43 § 2º do Código de Defesa do Consumidor, uma comunicação prévia que se dará mediante o envio de carta com aviso de recebimento (AR.) ou e-mail.
            </p>

            <p class="clausula">
                <strong>5-</strong> Se efetivada a matrícula/inscrição, bem como reservada a vaga da aquisição de qualquer um dos cursos ou serviços oferecidos pelo CONTRATADO, e o CONTRATANTE desistir do curso no prazo superior a 07 (sete) dias, perderá em favor do CONTRATADO a taxa de matrícula, bem como qualquer valor pago à CONTRATADA a título de mensalidades, livros ou taxas.
            </p>

            <p class="clausula">
                <strong>PARÁGRAFO PRIMEIRO:</strong> Tendo em vista a taxa de matrícula ter como finalidade a reserva da vaga, o CONTRATANTE que desistir poderá ceder sua vaga a terceiro, por ele indicado, desde que cumpridas as obrigações estipuladas no item 05 da ficha de inscrição.
            </p>

            <p class="clausula">
                <strong>6-</strong> Poderá o CONTRATANTE rescindir o presente contrato, na vigência das aulas, com comunicação prévia de 30 dias, sujeitando-se ao pagamento de uma multa no valor de 50% do valor do curso escolhido proporcional ao tempo restante para o término do curso.
            </p>

            <p class="clausula">
                <strong>7-</strong> Fica desde já eleito o foro da Comarca do CONTRATADO estabelecido no Quadro 02, para dirimir as controvérsias oriundas do presente contrato, com renúncia expressa a qualquer outro por mais privilegiado que seja.
            </p>

            <p class="clausula" style="margin-top: 14px;">
                E por estarem justos e contratados assinam e datam o presente em duas vias de igual teor e forma.
            </p>

            <p style="margin-top: 18px; font-size: 9.8pt; font-weight: bold;">
                Macaé, {data_extenso}
            </p>

            <div class="assinaturas">
                <div class="ass-box">
                    CONTRATANTE
                </div>
                <div class="ass-box">
                    CONTRATADO
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    components.html(html_contrato, height=1180, scrolling=True)