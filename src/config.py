"""Configurações do projeto: pastas, nomes de colunas e ordem final."""
from pathlib import Path

# ---------------------------------------------------------------------------
# Pastas (tudo relativo à pasta do projeto)
# ---------------------------------------------------------------------------
RAIZ = Path(__file__).resolve().parent.parent
BRONZE = RAIZ / "dados" / "bronze"      # arquivos crus, do jeito que o TI manda
PRATA = RAIZ / "dados" / "prata"        # arquivos limpos, um por arquivo bronze
OURO = RAIZ / "dados" / "ouro"          # base final consolidada e categorizada
AJUSTES = RAIZ / "revisao" / "ajustes_manuais.csv"

# ---------------------------------------------------------------------------
# Colunas que vêm do sistema -> nome padronizado (snake_case)
# ---------------------------------------------------------------------------
RENOMEAR = {
    "Grupo": "grupo",
    "Cod_cliente": "cod_cliente",
    "Cod Agencia": "cod_agencia",
    "Emp Faturamento": "emp_faturamento",
    "Compet. Campanha": "competencia_campanha",
    "Emissão NF": "data_emissao_nf",
    "Transação": "transacao",
    "Numero Cloud": "numero_cloud",
    "Competencia": "competencia",
    "Natureza": "natureza",
    "Vlr, Liquido": "vlr_liquido",
    "Venc. Duplicata": "data_vencimento",
    "Data Pagto": "data_pagamento",
    "Cod Canc": "cod_cancelamento",
    "Data Canc": "data_cancelamento",
    "Obs. Canc": "obs_cancelamento",
    "Reemissao": "reemissao",
    "Descr. do Canc.": "desc_cancelamento",
}

# Colunas que eram preenchidas à mão (só existem no histórico jan-out/2026)
COLUNAS_MANUAIS = {"Mês": None, "Categoria": "categoria_antiga"}

COLUNAS_DATA = ["data_emissao_nf", "data_vencimento", "data_pagamento", "data_cancelamento"]
COLUNAS_CODIGO = ["emp_faturamento", "compet_campanha", "transacao", "numero_cloud",
                  "competencia", "competencia_campanha"]

MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho",
         "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]

# Ordem final das colunas na camada ouro
ORDEM_OURO = [
    "grupo", "cod_cliente", "cod_agencia", "emp_faturamento", "competencia_campanha",
    "data_emissao_nf", "transacao", "numero_cloud", "competencia", "natureza", "vlr_liquido",
    "data_vencimento", "data_pagamento", "cod_cancelamento", "data_cancelamento",
    "mes_cancelamento", "ano_mes_cancelamento", "dias_ate_cancelamento", "faixa_prazo",
    "flag_mes_diferente", "obs_cancelamento", "reemissao",
    "desc_cancelamento",
    # colunas geradas pelo projeto
    "motivo_resumido", "area_responsavel", "regional", "cod_categoria", "macro_categoria",
    "categoria", "origem_categoria", "flag_revisar", "categoria_antiga", "arquivo_origem",
]
