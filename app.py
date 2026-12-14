import streamlit as st
import os
import base64
import random
import sqlite3
import zipfile
from datetime import datetime
from database import conectar, inicializar_banco, registrar_log
from utils import (
    data_por_extenso,
    limpar_texto,
    validar_e_formatar_cpf,
    validar_e_formatar_telefone,
    validar_e_formatar_data,
    formatar_cep,
)
from tela_alunos import tela_alunos
from tela_contrato import tela_contrato
from tela_declaracoes import tela_declaracoes
from tela_feriados import tela_feriados
from tela_turmas import tela_turmas
from tela_diario import tela_diario
from tela_aniversariantes import tela_aniversariantes
from tela_logs import tela_logs
from tela_rpi import tela_rpi
from tela_rpi_professor import tela_rpi_professor
from tela_caixa import tela_caixa

# Configuração da página
st.set_page_config(page_title="Sistema Escolar", page_icon="🎓", layout="wide")

# Inicializa o banco de dados ao abrir
inicializar_banco()

FRASES_MOTIVADORAS = [
    "A educação é a arma mais poderosa que você pode usar para mudar o mundo.",
    "O sucesso é a soma de pequenos esforços repetidos dia após dia.",
    "Ensinar é deixar uma marca eterna na vida de alguém.",
    "Cada aluno que entra pela porta é uma nova história de transformação.",
    "Excelência não é um ato, mas um hábito diário.",
    "Grandes conquistas começam com o compromisso de fazer bem feito hoje."
]

if "logado" not in st.session_state:
    st.session_state.logado = False
if "usuario_info" not in st.session_state:
    st.session_state.usuario_info = None
if "tela_atual" not in st.session_state:
    st.session_state.tela_atual = "painel"
if "frase_do_dia" not in st.session_state:
    st.session_state.frase_do_dia = random.choice(FRASES_MOTIVADORAS)


def obter_logo_base64():
    """Carrega logo.png ou logo.jpg da pasta raiz e devolve data URI pronta para HTML."""
    for nome_arq, mime in [("logo.png", "image/png"), ("logo.jpg", "image/jpeg"), ("logo.jpeg", "image/jpeg")]:
        if os.path.exists(nome_arq):
            with open(nome_arq, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")
            return f"data:{mime};base64,{b64}"
    return None


def fazer_logout():
    if st.session_state.usuario_info:
        registrar_log(st.session_state.usuario_info, "ACESSO", "LOGOUT", "SAIU DO SISTEMA")
    st.session_state.logado = False
    st.session_state.usuario_info = None
    st.session_state.tela_atual = "painel"
    st.session_state.frase_do_dia = random.choice(FRASES_MOTIVADORAS)


def gerar_backup_completo():
    """Cria uma cópia consistente do banco (Turso na nuvem ou SQLite local) + pasta fotos_alunos em arquivo ZIP."""
    pasta_backups = "backups"
    os.makedirs(pasta_backups, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    db_temp = os.path.join(pasta_backups, f"escola_temp_{timestamp}.db")
    zip_nome = f"backup_escola_{timestamp}.zip"
    zip_caminho = os.path.join(pasta_backups, zip_nome)

    tem_turso = bool(os.environ.get("TURSO_DATABASE_URL"))
    try:
        if not tem_turso and "TURSO_DATABASE_URL" in st.secrets:
            tem_turso = True
    except Exception:
        pass

    if os.path.exists("escola.db") and not tem_turso:
        origem = sqlite3.connect("escola.db")
        destino = sqlite3.connect(db_temp)
        with destino:
            origem.backup(destino)
        destino.close()
        origem.close()
    else:
        # Exporta todas as tabelas e registros do Turso na nuvem para um ficheiro SQLite real
        conn_nuvem = conectar()
        cur_nuvem = conn_nuvem.cursor()
        cur_nuvem.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        tabelas = cur_nuvem.fetchall()

        destino = sqlite3.connect(db_temp)
        cur_dest = destino.cursor()

        for tab in tabelas:
            nome_t = tab["name"]
            sql_create = tab["sql"]
            if sql_create:
                cur_dest.execute(sql_create)
            cur_nuvem.execute(f"SELECT * FROM {nome_t}")
            linhas = cur_nuvem.fetchall()
            if linhas:
                cols = list(linhas[0].keys())
                placeholders = ", ".join(["?"] * len(cols))
                cols_str = ", ".join(cols)
                for row in linhas:
                    cur_dest.execute(
                        f"INSERT INTO {nome_t} ({cols_str}) VALUES ({placeholders})",
                        tuple(row[c] for c in cols),
                    )

        destino.commit()
        destino.close()
        conn_nuvem.close()

    with zipfile.ZipFile(zip_caminho, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(db_temp, arcname="escola.db")
        if os.path.exists("fotos_alunos"):
            for raiz, _, arquivos in os.walk("fotos_alunos"):
                for arq in arquivos:
                    caminho_completo = os.path.join(raiz, arq)
                    zf.write(caminho_completo, arcname=caminho_completo)

    if os.path.exists(db_temp):
        os.remove(db_temp)

    with open(zip_caminho, "rb") as f:
        zip_bytes = f.read()

    return zip_nome, zip_caminho, zip_bytes


# ==========================================
# TELA 1: LOGIN
# ==========================================
def tela_login():
    col_esq, col_centro, col_dir = st.columns([1, 1.4, 1])

    with col_centro:
        st.markdown("<br>", unsafe_allow_html=True)
        with st.container(border=True):
            logo_uri = obter_logo_base64()
            if logo_uri:
                st.markdown(
                    f"""
                    <div style="text-align:center; margin-bottom:10px;">
                        <img src="{logo_uri}" style="width:155px; height:155px; border-radius:50%; object-fit:cover; box-shadow:0 2px 8px rgba(0,0,0,0.18);" />
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.markdown("<h2 style='text-align: center;'>🎓 LOGO ESCOLA</h2>", unsafe_allow_html=True)

            st.markdown("<h4 style='text-align: center; margin-bottom: 20px;'>Acesso ao Sistema</h4>", unsafe_allow_html=True)

            with st.form("form_login"):
                usuario = st.text_input("USUÁRIO")
                senha = st.text_input("SENHA", type="password")
                entrar = st.form_submit_button("ENTRAR", use_container_width=True, type="primary")

                if entrar:
                    usuario_limpo = limpar_texto(usuario)
                    conn = conectar()
                    cursor = conn.cursor()
                    cursor.execute("""
                        SELECT * FROM funcionarios 
                        WHERE UPPER(usuario) = ? AND senha = ?
                    """, (usuario_limpo, senha.strip()))
                    user = cursor.fetchone()
                    conn.close()

                    if user:
                        if user["inativo"] == 1:
                            registrar_log(dict(user), "ACESSO", "LOGIN NEGADO", "TENTATIVA DE ACESSO COM USUÁRIO INATIVO")
                            st.error("ESTE USUÁRIO ESTÁ MARCADO COMO INATIVO NO SISTEMA.")
                        else:
                            st.session_state.logado = True
                            st.session_state.usuario_info = dict(user)
                            st.session_state.tela_atual = "painel"
                            registrar_log(dict(user), "ACESSO", "LOGIN", f"USUÁRIO {user['usuario']} ENTROU NO SISTEMA")
                            st.rerun()
                    else:
                        registrar_log(usuario_limpo or "DESCONHECIDO", "ACESSO", "FALHA DE LOGIN", f"TENTATIVA COM USUÁRIO: {usuario_limpo}")
                        st.error("USUÁRIO OU SENHA INVÁLIDOS.")

            st.divider()
            st.markdown(f"<p style='text-align: center; font-weight: bold;'>📅 {data_por_extenso()}</p>", unsafe_allow_html=True)
            st.markdown(f"<p style='text-align: center; font-style: italic; color: #555;'>\"{st.session_state.frase_do_dia}\"</p>", unsafe_allow_html=True)


# ==========================================
# TELA 5: CADASTRO DE FUNCIONÁRIOS
# ==========================================
def tela_funcionarios():
    user = st.session_state.usuario_info
    eh_admin = (user["cargo"] == "Administrador")

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("👔 CADASTRO DE FUNCIONÁRIOS E PERMISSÕES")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()

    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nome, cargo, usuario, inativo FROM funcionarios ORDER BY nome")
    lista_funcs = cursor.fetchall()

    opcoes_busca = ["➕ NOVO CADASTRO"] + [
        f"CÓD. {f['id']} - {limpar_texto(f['nome'])} ({limpar_texto(f['cargo'])}){' [INATIVO]' if f['inativo'] else ''}"
        for f in lista_funcs
    ]

    escolha = st.selectbox("🔍 LOCALIZAR FUNCIONÁRIO (OU SELECIONE NOVO CADASTRO):", opcoes_busca)

    dados = {}
    if escolha != "➕ NOVO CADASTRO":
        id_escolhido = int(escolha.split(" - ")[0].replace("CÓD. ", ""))
        cursor.execute("SELECT * FROM funcionarios WHERE id = ?", (id_escolhido,))
        row = cursor.fetchone()
        if row:
            dados = dict(row)
    conn.close()

    with st.container(border=True):
        st.caption("⚠️ Padrão do sistema: textos são convertidos automaticamente para MAIÚSCULO e SEM ACENTOS ao gravar.")

        c1, c2, c3 = st.columns([1, 4, 2])
        with c1:
            st.text_input("CÓDIGO", value=str(dados.get("id", "NOVO")), disabled=True)
        with c2:
            nome = st.text_input("NOME COMPLETO *", value=dados.get("nome", ""), disabled=not eh_admin)
        with c3:
            cargos = ["Administrador", "Recepção", "Professor"]
            idx_cargo = cargos.index(dados["cargo"]) if dados.get("cargo") in cargos else 2
            cargo = st.selectbox("CARGO (NÍVEL DE PERMISSÃO) *", cargos, index=idx_cargo, disabled=not eh_admin)

        c4, c5 = st.columns([3, 2])
        with c4:
            endereco = st.text_input("ENDEREÇO", value=dados.get("endereco", "") or "", disabled=not eh_admin)
        with c5:
            bairro = st.text_input("BAIRRO", value=dados.get("bairro", "") or "", disabled=not eh_admin)

        c6, c7, c8, c9 = st.columns([3, 1, 1.5, 2])
        with c6:
            cidade = st.text_input("CIDADE", value=dados.get("cidade", "") or "", disabled=not eh_admin)
        with c7:
            uf = st.text_input("UF", value=dados.get("uf", "") or "", max_chars=2, disabled=not eh_admin)
        with c8:
            cep = st.text_input("CEP (8 DÍGITOS)", value=dados.get("cep", "") or "", max_chars=9, placeholder="00000-000", disabled=not eh_admin)
        with c9:
            cpf_cnpj = st.text_input("CPF (11 DÍGITOS)", value=dados.get("cpf_cnpj", "") or "", max_chars=14, placeholder="000.000.000-00", disabled=not eh_admin)

        c10, c11, c12, c13, c14 = st.columns(5)
        with c10:
            telefone = st.text_input("TELEFONE (10 DÍGITOS)", value=dados.get("telefone", "") or "", max_chars=14, placeholder="(00) 0000-0000", disabled=not eh_admin)
        with c11:
            celular = st.text_input("CELULAR (11 DÍGITOS)", value=dados.get("celular", "") or "", max_chars=15, placeholder="(00) 00000-0000", disabled=not eh_admin)
        with c12:
            data_nasc = st.text_input("DATA NASCIMENTO", value=dados.get("data_nascimento", "") or "", max_chars=10, placeholder="01/01/2000", disabled=not eh_admin)
        with c13:
            data_adm = st.text_input("DATA ADMISSÃO", value=dados.get("data_admissao", "") or "", max_chars=10, placeholder="01/01/2000", disabled=not eh_admin)
        with c14:
            data_dem = st.text_input("DATA DEMISSÃO", value=dados.get("data_demissao", "") or "", max_chars=10, placeholder="01/01/2000", disabled=not eh_admin)

        st.markdown("**DADOS DE ACESSO AO SISTEMA**")
        ca1, ca2, ca3 = st.columns([2, 2, 1])
        with ca1:
            usuario_login = st.text_input("USUÁRIO DE LOGIN *", value=dados.get("usuario", "") or "", disabled=not eh_admin)
        with ca2:
            senha_login = st.text_input("SENHA *", value=dados.get("senha", "") or "", type="password", disabled=not eh_admin)
        with ca3:
            st.markdown("<br>", unsafe_allow_html=True)
            inativo = st.checkbox("INATIVO", value=bool(dados.get("inativo", 0)), disabled=not eh_admin)

        observacao = st.text_input("OBSERVAÇÃO", value=dados.get("observacao", "") or "", disabled=not eh_admin)

        if eh_admin:
            st.markdown("<br>", unsafe_allow_html=True)
            b1, b2, b3, _ = st.columns([1, 1, 1, 3])
            with b1:
                if st.button("💾 GRAVAR", type="primary", use_container_width=True):
                    erros = []

                    nome_ok = limpar_texto(nome)
                    endereco_ok = limpar_texto(endereco)
                    bairro_ok = limpar_texto(bairro)
                    cidade_ok = limpar_texto(cidade)
                    uf_ok = limpar_texto(uf)
                    cep_ok = formatar_cep(cep)
                    usuario_ok = limpar_texto(usuario_login)
                    obs_ok = limpar_texto(observacao)

                    if not nome_ok or not usuario_ok or not senha_login.strip():
                        erros.append("Preencha os campos obrigatórios: NOME, USUÁRIO e SENHA.")

                    cpf_valido, cpf_res = validar_e_formatar_cpf(cpf_cnpj)
                    if not cpf_valido:
                        erros.append(f"CPF: {cpf_res}")

                    tel_valido, tel_res = validar_e_formatar_telefone(telefone, eh_celular=False)
                    if not tel_valido:
                        erros.append(f"Telefone: {tel_res}")

                    cel_valido, cel_res = validar_e_formatar_telefone(celular, eh_celular=True)
                    if not cel_valido:
                        erros.append(f"Celular: {cel_res}")

                    dn_valido, dn_res = validar_e_formatar_data(data_nasc)
                    if not dn_valido:
                        erros.append(f"Data Nascimento: {dn_res}")

                    da_valido, da_res = validar_e_formatar_data(data_adm)
                    if not da_valido:
                        erros.append(f"Data Admissão: {da_res}")

                    dd_valido, dd_res = validar_e_formatar_data(data_dem)
                    if not dd_valido:
                        erros.append(f"Data Demissão: {dd_res}")

                    if erros:
                        for e in erros:
                            st.error(e)
                    else:
                        conn = conectar()
                        cursor = conn.cursor()
                        try:
                            if dados.get("id"):
                                cursor.execute("""
                                    UPDATE funcionarios SET
                                        nome=?, endereco=?, bairro=?, cidade=?, uf=?, cep=?, cpf_cnpj=?,
                                        telefone=?, celular=?, data_nascimento=?, data_admissao=?, data_demissao=?,
                                        observacao=?, cargo=?, usuario=?, senha=?, inativo=?
                                    WHERE id=?
                                """, (
                                    nome_ok, endereco_ok, bairro_ok, cidade_ok, uf_ok, cep_ok, cpf_res,
                                    tel_res, cel_res, dn_res, da_res, dd_res,
                                    obs_ok, cargo, usuario_ok, senha_login.strip(), int(inativo),
                                    dados["id"]
                                ))
                                registrar_log(user, "FUNCIONARIOS", "ALTERACAO", f"EDITOU FUNCIONÁRIO CÓD. {dados['id']} - {nome_ok} (CARGO: {cargo})")
                                st.success("CADASTRO ATUALIZADO COM SUCESSO!")
                            else:
                                cursor.execute("""
                                    INSERT INTO funcionarios (
                                        nome, endereco, bairro, cidade, uf, cep, cpf_cnpj,
                                        telefone, celular, data_nascimento, data_admissao, data_demissao,
                                        observacao, cargo, usuario, senha, inativo
                                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """, (
                                    nome_ok, endereco_ok, bairro_ok, cidade_ok, uf_ok, cep_ok, cpf_res,
                                    tel_res, cel_res, dn_res, da_res, dd_res,
                                    obs_ok, cargo, usuario_ok, senha_login.strip(), int(inativo)
                                ))
                                novo_id = cursor.lastrowid
                                registrar_log(user, "FUNCIONARIOS", "CADASTRO", f"CADASTROU FUNCIONÁRIO CÓD. {novo_id} - {nome_ok} (CARGO: {cargo})")
                                st.success("FUNCIONÁRIO CADASTRADO COM SUCESSO!")
                            conn.commit()
                            st.rerun()
                        except Exception as e:
                            st.error(f"ERRO AO GRAVAR (VERIFIQUE SE O USUÁRIO JÁ EXISTE): {e}")
                        finally:
                            conn.close()

            with b2:
                if dados.get("id") and st.button("🗑️ EXCLUIR", use_container_width=True):
                    if dados["id"] == user["id"]:
                        st.error("VOCÊ NÃO PODE EXCLUIR O PRÓPRIO USUÁRIO LOGADO.")
                    else:
                        conn = conectar()
                        cursor = conn.cursor()
                        cursor.execute("DELETE FROM funcionarios WHERE id = ?", (dados["id"],))
                        conn.commit()
                        conn.close()
                        registrar_log(user, "FUNCIONARIOS", "EXCLUSAO", f"EXCLUIU FUNCIONÁRIO CÓD. {dados['id']} - {dados.get('nome', '')}")
                        st.success("REGISTRO EXCLUÍDO!")
                        st.rerun()

            with b3:
                if st.button("❌ CANCELAR", use_container_width=True):
                    st.rerun()
        else:
            st.info("MODO APENAS CONSULTA PARA O PERFIL RECEPÇÃO.")


# ==========================================
# PAINÉIS (TELAS 2, 7 E 8)
# ==========================================
def tela_painel():
    user = st.session_state.usuario_info
    cargo = user["cargo"]
    logo_uri = obter_logo_base64()

    col_logo, col_h1, col_h2 = st.columns([0.9, 4.3, 1.0])
    with col_logo:
        if logo_uri:
            st.markdown(
                f"""
                <div style="display:flex; align-items:center; justify-content:center; padding-top:4px;">
                    <img src="{logo_uri}" style="width:92px; height:92px; border-radius:50%; object-fit:cover; box-shadow:0 2px 6px rgba(0,0,0,0.18);" />
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown("<h2 style='text-align:center;'>🎓</h2>", unsafe_allow_html=True)

    with col_h1:
        if cargo == "Administrador":
            st.title("🛡️ PAINEL DO ADMINISTRADOR")
        elif cargo == "Recepção":
            st.title("🖥️ PAINEL DA RECEPÇÃO")
        else:
            st.title("📚 PAINEL DO PROFESSOR")
        st.markdown(f"**BEM-VINDO(A), {limpar_texto(user['nome'])}!** | PERFIL: `{limpar_texto(cargo)}`")

    with col_h2:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🚪 SAIR", use_container_width=True):
            fazer_logout()
            st.rerun()

    st.divider()

    # TELA 2: PAINEL ADM
    if cargo == "Administrador":
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            with st.container(border=True):
                st.markdown("### 🎓 ALUNOS")
                st.caption("Cadastro, matrículas e contratos")
                if st.button("ACESSAR ALUNOS", key="btn_adm_aluno", type="primary", use_container_width=True):
                    st.session_state.tela_atual = "alunos"
                    st.rerun()
        with c2:
            with st.container(border=True):
                st.markdown("### 💰 CAIXA")
                st.caption("Lançamentos diários e fechamentos")
                if st.button("ACESSAR CAIXA", key="btn_adm_caixa", type="primary", use_container_width=True):
                    st.session_state.tela_atual = "caixa"
                    st.rerun()
        with c3:
            with st.container(border=True):
                st.markdown("### 🏫 TURMAS")
                st.caption("Horários, vagas e enturmação")
                if st.button("ACESSAR TURMAS", key="btn_adm_turma", use_container_width=True):
                    st.session_state.tela_atual = "turmas"
                    st.rerun()
        with c4:
            with st.container(border=True):
                st.markdown("### 📖 DIÁRIOS")
                st.caption("Chamada, notas e coordenação")
                if st.button("ACESSAR DIÁRIOS", key="btn_adm_diario", use_container_width=True):
                    st.session_state.tela_atual = "diario"
                    st.rerun()

        c5, c6, c7, c8 = st.columns(4)
        with c5:
            with st.container(border=True):
                st.markdown("### 👔 FUNCIONÁRIOS")
                st.caption("Equipe, professores e permissões")
                if st.button("ACESSAR FUNCIONÁRIOS", key="btn_adm_func", use_container_width=True):
                    st.session_state.tela_atual = "funcionarios"
                    st.rerun()
        with c6:
            with st.container(border=True):
                st.markdown("### 🚨 RELATÓRIO RPI")
                st.caption("Faltas seguidas, atrasos e IR")
                if st.button("ABRIR RPI", key="btn_adm_rpi", use_container_width=True):
                    st.session_state.tela_atual = "rpi"
                    st.rerun()
        with c7:
            with st.container(border=True):
                st.markdown("### 🎂 ANIVERSARIANTES")
                st.caption("Lista do dia e do mês")
                if st.button("VER ANIVERSARIANTES", key="btn_adm_aniv", use_container_width=True):
                    st.session_state.tela_atual = "aniversariantes"
                    st.rerun()
        with c8:
            with st.container(border=True):
                st.markdown("### 📅 FERIADOS")
                st.caption("Recessos e calendário letivo")
                if st.button("ACESSAR FERIADOS", key="btn_adm_feriado", use_container_width=True):
                    st.session_state.tela_atual = "feriados"
                    st.rerun()

        c9, _, _, _ = st.columns(4)
        with c9:
            with st.container(border=True):
                st.markdown("### 🕵️ AUDITORIA")
                st.caption("Logs e histórico de usuários")
                if st.button("RELATÓRIO DE LOGS", key="btn_adm_logs", use_container_width=True):
                    st.session_state.tela_atual = "logs"
                    st.rerun()

        # Bloco de Segurança e Backup do Banco de Dados
        st.markdown("<br>", unsafe_allow_html=True)
        with st.container(border=True):
            cb1, cb2 = st.columns([3.5, 1.5])
            with cb1:
                st.markdown("#### 💾 BACKUP DO SISTEMA (BANCO DE DADOS + FOTOS)")
                st.caption("Gera uma cópia segura de todos os cadastros, caixa, turmas, diários e fotos em um único arquivo .ZIP dentro de C:\\SISTEMA\\backups e libera para download.")
            with cb2:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.button("📦 GERAR BACKUP AGORA", type="primary", use_container_width=True):
                    zip_nome, zip_caminho, zip_bytes = gerar_backup_completo()
                    st.session_state.ultimo_backup = (zip_nome, zip_caminho, zip_bytes)
                    registrar_log(user, "BACKUP", "GERACAO DE BACKUP", f"ARQUIVO: {zip_nome}")

            if "ultimo_backup" in st.session_state:
                b_nome, b_caminho, b_bytes = st.session_state.ultimo_backup
                st.success(f"Backup salvo localmente em: `C:\\SISTEMA\\{b_caminho}`")
                st.download_button(
                    label=f"⬇️ BAIXAR ARQUIVO ({b_nome})",
                    data=b_bytes,
                    file_name=b_nome,
                    mime="application/zip",
                )

    # TELA 7: PAINEL RECEPÇÃO
    elif cargo == "Recepção":
        c1, c2, c3 = st.columns(3)
        with c1:
            with st.container(border=True):
                st.markdown("### 🎓 ALUNOS")
                st.caption("Cadastro, matrículas e contratos")
                if st.button("ACESSAR ALUNOS", key="btn_rec_aluno", type="primary", use_container_width=True):
                    st.session_state.tela_atual = "alunos"
                    st.rerun()
        with c2:
            with st.container(border=True):
                st.markdown("### 💰 CAIXA")
                st.caption("Lançamentos diários e fechamentos")
                if st.button("ACESSAR CAIXA", key="btn_rec_caixa", type="primary", use_container_width=True):
                    st.session_state.tela_atual = "caixa"
                    st.rerun()
        with c3:
            with st.container(border=True):
                st.markdown("### 🏫 TURMAS")
                st.caption("Consultar turmas e incluir alunos")
                if st.button("ACESSAR TURMAS", key="btn_rec_turma", use_container_width=True):
                    st.session_state.tela_atual = "turmas"
                    st.rerun()

        c4, c5, c6 = st.columns(3)
        with c4:
            with st.container(border=True):
                st.markdown("### 🚨 RELATÓRIO RPI")
                st.caption("Faltas seguidas, atrasos e IR")
                if st.button("ABRIR RPI", key="btn_rec_rpi", use_container_width=True):
                    st.session_state.tela_atual = "rpi"
                    st.rerun()
        with c5:
            with st.container(border=True):
                st.markdown("### 👔 FUNCIONÁRIOS")
                st.caption("Consulta de instrutores e equipe")
                if st.button("CONSULTAR FUNCIONÁRIOS", key="btn_rec_func", use_container_width=True):
                    st.session_state.tela_atual = "funcionarios"
                    st.rerun()
        with c6:
            with st.container(border=True):
                st.markdown("### 🎂 ANIVERSARIANTES")
                st.caption("Lista do dia e do mês para impressão")
                if st.button("VER ANIVERSARIANTES", key="btn_rec_aniv", use_container_width=True):
                    st.session_state.tela_atual = "aniversariantes"
                    st.rerun()

    # TELA 8: PAINEL PROFESSOR
    elif cargo == "Professor":
        c1, c2, _ = st.columns([1.2, 1.2, 1.6])
        with c1:
            with st.container(border=True):
                st.markdown("### 📖 DIÁRIO DE CLASSE")
                st.caption("Chamada, notas e observações das suas turmas")
                if st.button("ABRIR DIÁRIO", key="btn_prof_diario", type="primary", use_container_width=True):
                    st.session_state.tela_atual = "diario"
                    st.rerun()
        with c2:
            with st.container(border=True):
                st.markdown("### 🚨 RELATÓRIO RPI (IR)")
                st.caption("Registrar irregularidades dos seus alunos")
                if st.button("ABRIR RPI / IR", key="btn_prof_rpi", use_container_width=True):
                    st.session_state.tela_atual = "rpi_professor"
                    st.rerun()


# ==========================================
# ROTEADOR DE TELAS
# ==========================================
if not st.session_state.logado:
    tela_login()
else:
    if st.session_state.tela_atual == "funcionarios":
        tela_funcionarios()
    elif st.session_state.tela_atual == "alunos":
        tela_alunos()
    elif st.session_state.tela_atual == "caixa":
        tela_caixa()
    elif st.session_state.tela_atual == "contrato":
        tela_contrato()
    elif st.session_state.tela_atual == "declaracoes":
        tela_declaracoes()
    elif st.session_state.tela_atual == "turmas":
        tela_turmas()
    elif st.session_state.tela_atual == "feriados":
        tela_feriados()
    elif st.session_state.tela_atual == "diario":
        tela_diario()
    elif st.session_state.tela_atual == "aniversariantes":
        tela_aniversariantes()
    elif st.session_state.tela_atual == "logs":
        tela_logs()
    elif st.session_state.tela_atual == "rpi":
        tela_rpi()
    elif st.session_state.tela_atual == "rpi_professor":
        tela_rpi_professor()
    else:
        tela_painel()