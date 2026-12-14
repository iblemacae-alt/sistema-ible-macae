import unicodedata
import re
from datetime import datetime

MESES_PT = {
    1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril",
    5: "maio", 6: "junho", 7: "julho", 8: "agosto",
    9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro"
}

def data_por_extenso(dt=None):
    if dt is None:
        dt = datetime.now()
    return f"{dt.day:02d} de {MESES_PT[dt.month]} de {dt.year}"

def limpar_texto(texto):
    """Converte para MAIÚSCULO e remove todos os acentos e cedilhas."""
    if not texto:
        return ""
    texto = str(texto).strip().upper()
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))

def apenas_numeros(valor):
    if not valor:
        return ""
    return re.sub(r"\D", "", str(valor))

def validar_e_formatar_cpf(cpf_str):
    """
    Valida o CPF matematicamente e retorna (eh_valido, cpf_formatado_ou_erro).
    Se estiver vazio, retorna (True, "").
    """
    nums = apenas_numeros(cpf_str)
    if not nums:
        return True, ""
    if len(nums) != 11:
        return False, "O CPF deve conter exatamente 11 dígitos."
    if nums == nums[0] * 11:
        return False, "CPF inválido (números repetidos)."

    # Cálculo do 1º dígito verificador
    soma1 = sum(int(nums[i]) * (10 - i) for i in range(9))
    dig1 = (soma1 * 10 % 11) % 10

    # Cálculo do 2º dígito verificador
    soma2 = sum(int(nums[i]) * (11 - i) for i in range(10))
    dig2 = (soma2 * 10 % 11) % 10

    if int(nums[9]) != dig1 or int(nums[10]) != dig2:
        return False, "CPF inválido (dígitos verificadores não conferem)."

    formatado = f"{nums[:3]}.{nums[3:6]}.{nums[6:9]}-{nums[9:]}"
    return True, formatado

def validar_e_formatar_telefone(tel_str, eh_celular=False):
    """
    Valida e formata Telefone (10 dígitos) ou Celular (11 dígitos).
    Se estiver vazio, retorna (True, "").
    """
    nums = apenas_numeros(tel_str)
    if not nums:
        return True, ""
    if eh_celular:
        if len(nums) != 11:
            return False, "O Celular deve conter 11 dígitos (DDD + 9 + número)."
        return True, f"({nums[:2]}) {nums[2:7]}-{nums[7:]}"
    else:
        if len(nums) != 10:
            return False, "O Telefone fixo deve conter 10 dígitos (DDD + número)."
        return True, f"({nums[:2]}) {nums[2:6]}-{nums[6:]}"

def validar_e_formatar_data(data_str):
    """
    Valida datas no padrão DD/MM/AAAA (ex: 01/01/2000).
    Aceita digitado com ou sem barras (ex: 01012000 ou 01/01/2000).
    """
    nums = apenas_numeros(data_str)
    if not nums:
        return True, ""
    if len(nums) != 8:
        return False, "A data deve estar completa no padrão 01/01/2000."
    data_fmt = f"{nums[:2]}/{nums[2:4]}/{nums[4:]}"
    try:
        datetime.strptime(data_fmt, "%d/%m/%Y")
        return True, data_fmt
    except ValueError:
        return False, f"Data inválida: {data_fmt}."

def formatar_cep(cep_str):
    nums = apenas_numeros(cep_str)
    if len(nums) == 8:
        return f"{nums[:5]}-{nums[5:]}"
    return nums