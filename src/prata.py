"""Camada PRATA: lê o arquivo cru (bronze) e devolve uma tabela limpa.

O que é feito:
  1. Lê .xlsx/.xls/.csv sem deixar o Excel/pandas "adivinhar" tipos (tudo como texto).
  2. Renomeia as colunas para o padrão snake_case.
  3. Converte datas (tira a hora) e valores (formato americano ou brasileiro -> número).
  4. Remove linhas 100% duplicadas (aconteceu em nov/2026: 90 linhas repetidas).
"""
import re
from pathlib import Path

import pandas as pd

from config import COLUNAS_CODIGO, COLUNAS_DATA, COLUNAS_MANUAIS, RENOMEAR


class ErroDeColunas(Exception):
    pass


def ler_bronze(caminho: Path) -> pd.DataFrame:
    if caminho.suffix.lower() in (".xlsx", ".xls", ".xlsm"):
        return pd.read_excel(caminho, dtype=str)
    # CSV: tenta ; (padrão Brasil) e depois ,
    for sep in (";", ","):
        df = pd.read_csv(caminho, sep=sep, dtype=str, encoding="utf-8-sig")
        if df.shape[1] > 5:
            return df
    raise ErroDeColunas(f"Não consegui ler o CSV {caminho.name}: separador não reconhecido.")


def converter_valor(txt):
    """'11459.84' (EUA), '11.459,84' (BR), 'R$ 11.459,84' ou 11459.84 -> 11459.84"""
    if txt is None or (isinstance(txt, float) and pd.isna(txt)):
        return None
    s = re.sub(r"[^\d,.\-]", "", str(txt))
    if not s:
        return None
    if "," in s and "." in s:
        # o separador que aparece por último é o decimal
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def limpar(caminho: Path) -> tuple[pd.DataFrame, dict]:
    bruto = ler_bronze(caminho)
    bruto.columns = [str(c).strip() for c in bruto.columns]

    faltando = [c for c in RENOMEAR if c not in bruto.columns]
    if faltando:
        raise ErroDeColunas(
            f"{caminho.name}: faltam as colunas {faltando}. "
            "Confira se o TI mudou o layout da base."
        )

    df = bruto[list(RENOMEAR)].rename(columns=RENOMEAR).copy()
    if "Categoria" in bruto.columns:
        df[COLUNAS_MANUAIS["Categoria"]] = bruto["Categoria"].str.strip()
    else:
        df["categoria_antiga"] = None

    # Texto: tira espaços e transforma 'NULL'/vazio em nulo
    for c in df.columns:
        df[c] = df[c].astype("string").str.strip().replace({"NULL": pd.NA, "": pd.NA, "nan": pd.NA})

    # Datas (sem hora)
    for c in COLUNAS_DATA:
        df[c] = pd.to_datetime(df[c], format="mixed", errors="coerce").dt.normalize()

    # Valor
    df["vlr_liquido"] = df["vlr_liquido"].map(converter_valor).astype(float)

    # Códigos numéricos guardados como texto (sem '.0' do Excel)
    for c in COLUNAS_CODIGO:
        if c in df:
            df[c] = df[c].str.replace(r"\.0$", "", regex=True)
    df["emp_faturamento"] = df["emp_faturamento"].str.zfill(3)

    # Cod Canc vazio com descrição de Ibope -> IBP
    sem_cod = df["cod_cancelamento"].isna() & df["desc_cancelamento"].str.contains("IBOPE", case=False, na=False)
    df.loc[sem_cod, "cod_cancelamento"] = "IBP"

    # Duplicadas exatas
    n_antes = len(df)
    df = df.drop_duplicates().reset_index(drop=True)

    df["arquivo_origem"] = caminho.name

    info = {
        "arquivo": caminho.name,
        "linhas_lidas": n_antes,
        "duplicadas_removidas": n_antes - len(df),
        "linhas_finais": len(df),
        "datas_invalidas": int(df["data_cancelamento"].isna().sum()),
        "valores_invalidos": int(df["vlr_liquido"].isna().sum()),
        "cod_ibp_preenchido": int(sem_cod.sum()),
    }
    return df, info
