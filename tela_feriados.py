import streamlit as st
from datetime import datetime, timedelta
from database import conectar, registrar_log
from utils import limpar_texto, validar_e_formatar_data


def obter_conjunto_datas_feriados():
    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("SELECT data_inicio, data_fim FROM feriados")
    registros = cursor.fetchall()
    conn.close()

    datas_bloqueadas = set()
    for r in registros:
        try:
            d1 = datetime.strptime(r["data_inicio"], "%d/%m/%Y").date()
            d2 = datetime.strptime(r["data_fim"], "%d/%m/%Y").date()
            atual = d1
            while atual <= d2:
                datas_bloqueadas.add(atual)
                atual += timedelta(days=1)
        except Exception:
            pass
    return datas_bloqueadas


def tela_feriados():
    user = st.session_state.usuario_info
    eh_admin = (user["cargo"] == "Administrador")

    col_t1, col_t2 = st.columns([4, 1])
    with col_t1:
        st.subheader("📅 TELA 10 — CADASTRO DE FERIADOS E RECESSOS")
    with col_t2:
        if st.button("⬅️ VOLTAR AO PAINEL", use_container_width=True):
            st.session_state.tela_atual = "painel"
            st.rerun()

    st.divider()
    st.caption("ℹ️ Todas as datas cadastradas aqui serão descontadas automaticamente no cálculo das 41 aulas das turmas e no Diário de Classe.")

    if eh_admin:
        with st.container(border=True):
            st.markdown("#### ➕ NOVO FERIADO OU PERÍODO DE RECESSO")
            c1, c2, c3, c4 = st.columns([1.4, 1.4, 3, 1.2])
            with c1:
                data_ini = st.text_input("DATA INÍCIO *", placeholder="01/01/2000", max_chars=10)
            with c2:
                data_fim = st.text_input("DATA FIM (OPCIONAL)", placeholder="01/01/2000", max_chars=10)
            with c3:
                descricao = st.text_input("DESCRIÇÃO DO FERIADO / RECESSO *")
            with c4:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.button("💾 GRAVAR", type="primary", use_container_width=True):
                    erros = []
                    desc_ok = limpar_texto(descricao)
                    if not desc_ok:
                        erros.append("Informe a DESCRIÇÃO do feriado ou recesso.")

                    v1, d1_ok = validar_e_formatar_data(data_ini)
                    if not v1 or not d1_ok:
                        erros.append("Data Início inválida ou não preenchida (use 01/01/2000).")

                    if data_fim.strip():
                        v2, d2_ok = validar_e_formatar_data(data_fim)
                        if not v2:
                            erros.append(f"Data Fim inválida: {d2_ok}")
                    else:
                        d2_ok = d1_ok

                    if not erros:
                        dt1 = datetime.strptime(d1_ok, "%d/%m/%Y")
                        dt2 = datetime.strptime(d2_ok, "%d/%m/%Y")
                        if dt2 < dt1:
                            erros.append("A Data Fim não pode ser anterior à Data Início.")

                    if erros:
                        for e in erros:
                            st.error(e)
                    else:
                        conn = conectar()
                        cursor = conn.cursor()
                        cursor.execute("""
                            INSERT INTO feriados (data_inicio, data_fim, descricao)
                            VALUES (?, ?, ?)
                        """, (d1_ok, d2_ok, desc_ok))
                        conn.commit()
                        conn.close()
                        registrar_log(user, "FERIADOS", "CADASTRO", f"CADASTROU FERIADO/RECESSO: {d1_ok} A {d2_ok} - {desc_ok}")
                        st.success("FERIADO / RECESSO CADASTRADO COM SUCESSO!")
                        st.rerun()

    conn = conectar()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM feriados ORDER BY substr(data_inicio,7,4)||substr(data_inicio,4,2)||substr(data_inicio,1,2)")
    lista = cursor.fetchall()
    conn.close()

    st.markdown("#### 📋 FERIADOS E RECESSOS CADASTRADOS")
    if not lista:
        st.info("Nenhum feriado ou recesso cadastrado ainda.")
    else:
        for item in lista:
            with st.container(border=True):
                col1, col2, col3 = st.columns([2, 4, 1])
                with col1:
                    if item["data_inicio"] == item["data_fim"]:
                        st.write(f"**📆 {item['data_inicio']}**")
                    else:
                        st.write(f"**📆 {item['data_inicio']} até {item['data_fim']}**")
                with col2:
                    st.write(item["descricao"])
                with col3:
                    if eh_admin and st.button("🗑️ EXCLUIR", key=f"del_fer_{item['id']}", use_container_width=True):
                        conn = conectar()
                        cursor = conn.cursor()
                        cursor.execute("DELETE FROM feriados WHERE id = ?", (item["id"],))
                        conn.commit()
                        conn.close()
                        registrar_log(user, "FERIADOS", "EXCLUSAO", f"EXCLUIU FERIADO/RECESSO: {item['data_inicio']} - {item['descricao']}")
                        st.rerun()