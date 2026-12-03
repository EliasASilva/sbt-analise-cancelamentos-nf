"""Camada OURO: junta todas as tabelas prata, categoriza e exporta para o BI."""
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from classificador import (TAXONOMIA, area_responsavel, classificar_linha,
                           motivo_resumido, regional)
from config import MESES, ORDEM_OURO


# ---------------------------------------------------------------------------
# 1) Enriquecimento: colunas que não vêm do sistema
# ---------------------------------------------------------------------------
def enriquecer(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    dc = df["data_cancelamento"]
    df["mes_cancelamento"] = dc.dt.month.map(lambda m: MESES[int(m) - 1] if pd.notna(m) else None)
    df["ano_mes_cancelamento"] = dc.dt.strftime("%Y-%m")
    # Prazo entre a emissão e o cancelamento
    dias = (dc - df["data_emissao_nf"]).dt.days
    df["dias_ate_cancelamento"] = dias.astype("Int64")
    df["faixa_prazo"] = pd.cut(dias, bins=[-10**6, 7, 30, 90, 180, 10**6],
                               labels=["1. Até 7 dias", "2. 8 a 30 dias", "3. 31 a 90 dias",
                                       "4. 91 a 180 dias", "5. Mais de 180 dias"]).astype("string")
    mesmo_mes = df["data_emissao_nf"].dt.to_period("M") == dc.dt.to_period("M")
    df["flag_mes_diferente"] = (~mesmo_mes).map({True: "S", False: "N"})
    df["motivo_resumido"] = df["obs_cancelamento"].map(motivo_resumido)
    df["area_responsavel"] = df["cod_cancelamento"].map(area_responsavel)
    df["regional"] = df["desc_cancelamento"].map(regional)
    df["cod_categoria"] = [classificar_linha(t, n, c) for t, n, c in
                          zip(df["obs_cancelamento"], df["natureza"], df["cod_cancelamento"])]
    df["origem_categoria"] = "regra"
    return df


# ---------------------------------------------------------------------------
# 2) Ajustes manuais (revisao/ajustes_manuais.csv) têm prioridade sobre as regras
# ---------------------------------------------------------------------------
def aplicar_ajustes(df: pd.DataFrame, caminho: Path) -> tuple[pd.DataFrame, list[str]]:
    avisos = []
    if not caminho.exists():
        return df, avisos
    aj = pd.read_csv(caminho, sep=";", dtype=str, comment="#", encoding="utf-8-sig").dropna(how="all")
    if aj.empty:
        return df, avisos
    aj.columns = [c.strip().lower() for c in aj.columns]
    aj["transacao"] = aj["transacao"].str.strip()
    aj["emp_faturamento"] = aj["emp_faturamento"].str.strip().str.zfill(3)
    aj["cod_categoria"] = aj["cod_categoria"].str.strip().str.upper()

    invalidos = aj[~aj["cod_categoria"].isin(TAXONOMIA)]
    for _, r in invalidos.iterrows():
        avisos.append(f"Ajuste ignorado: código '{r.cod_categoria}' não existe (transação {r.transacao}).")
    aj = aj[aj["cod_categoria"].isin(TAXONOMIA)].drop_duplicates(["transacao", "emp_faturamento"], keep="last")

    chave = ["transacao", "emp_faturamento"]
    df = df.merge(aj[chave + ["cod_categoria"]].rename(columns={"cod_categoria": "_ajuste"}), on=chave, how="left")
    tem = df["_ajuste"].notna()
    df.loc[tem, "cod_categoria"] = df.loc[tem, "_ajuste"]
    df.loc[tem, "origem_categoria"] = "ajuste_manual"
    df = df.drop(columns="_ajuste")

    nao_achados = aj.merge(df[chave].drop_duplicates(), on=chave, how="left", indicator=True)
    for _, r in nao_achados[nao_achados["_merge"] == "left_only"].iterrows():
        avisos.append(f"Ajuste sem nota correspondente: transação {r.transacao} / empresa {r.emp_faturamento}.")
    return df, avisos


# ---------------------------------------------------------------------------
# 3) Fechamento: descrições da categoria e flag de revisão
# ---------------------------------------------------------------------------
def finalizar(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["macro_categoria"] = df["cod_categoria"].map(lambda c: TAXONOMIA[c][0])
    df["categoria"] = df["cod_categoria"].map(lambda c: TAXONOMIA[c][1])
    df["flag_revisar"] = (df["cod_categoria"] == "REV").map({True: "S", False: "N"})
    df = df.sort_values(["data_cancelamento", "emp_faturamento", "transacao"]).reset_index(drop=True)
    return df[ORDEM_OURO]


def dicionario() -> pd.DataFrame:
    return pd.DataFrame(
        [(c, m, cat, d) for c, (m, cat, d) in TAXONOMIA.items()],
        columns=["cod_categoria", "macro_categoria", "categoria", "definicao"],
    )


# ---------------------------------------------------------------------------
# 4) Exportação
# ---------------------------------------------------------------------------
def exportar(df: pd.DataFrame, pasta: Path, sugestoes: pd.DataFrame | None = None) -> list[Path]:
    pasta.mkdir(parents=True, exist_ok=True)
    dic = dicionario()
    rev = df[df["flag_revisar"] == "S"].copy()
    diverg = None
    if sugestoes is not None:
        # Sugestão do modelo para cada nota em revisão + a linha pronta para o ajustes_manuais.csv
        s = sugestoes.loc[rev.index]
        rev["sugestao_cod_categoria"] = s["cod_categoria_ml"]
        rev["sugestao_categoria"] = s["categoria_ml"]
        rev["sugestao_confianca"] = s["confianca_ml"]
        rev["linha_para_ajustes_manuais"] = (rev["transacao"].astype(str) + ";" + rev["emp_faturamento"].astype(str)
                                             + ";" + rev["sugestao_cod_categoria"] + ";sugestão do modelo")
        diverg = sugestoes[sugestoes["situacao"] == "diverge_com_confianca"].rename(columns={
            "cod_categoria": "cod_categoria_regra", "categoria": "categoria_regra"})

    # CSV para o Power BI (ponto e vírgula, decimal com vírgula, datas ISO)
    csv = pasta / "cancelamentos.csv"
    df.to_csv(csv, sep=";", decimal=",", index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    dic.to_csv(pasta / "dicionario_categorias.csv", sep=";", index=False, encoding="utf-8-sig")
    rev.to_csv(pasta / "para_revisar.csv", sep=";", decimal=",", index=False, encoding="utf-8-sig",
               date_format="%Y-%m-%d")

    # Excel formatado (para consulta e tabela dinâmica)
    xlsx = pasta / "cancelamentos.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
        df.to_excel(w, sheet_name="base", index=False)
        dic.to_excel(w, sheet_name="dicionario", index=False)
        rev.to_excel(w, sheet_name="para_revisar", index=False)
        if diverg is not None:
            diverg.drop(columns="situacao").to_excel(w, sheet_name="divergencias_modelo", index=False)
    _formatar_excel(xlsx)
    return [csv, xlsx, pasta / "dicionario_categorias.csv", pasta / "para_revisar.csv"]


def _formatar_excel(caminho: Path) -> None:
    wb = load_workbook(caminho)
    fonte = Font(name="Arial", size=10)
    cab = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    azul, azul_claro = PatternFill("solid", fgColor="1F3864"), PatternFill("solid", fgColor="2E75B6")
    larguras = {"obs_cancelamento": 50, "motivo_resumido": 50, "categoria": 42, "categoria_antiga": 40,
                "sugestao_categoria": 42, "categoria_ml": 42, "categoria_regra": 42, "linha_para_ajustes_manuais": 42,
                "desc_cancelamento": 28, "definicao": 80}
    for ws in wb.worksheets:
        nomes = [c.value for c in ws[1]]
        gerada = nomes.index("motivo_resumido") if "motivo_resumido" in nomes else len(nomes)
        for i, nome in enumerate(nomes, 1):
            letra = get_column_letter(i)
            ws.column_dimensions[letra].width = larguras.get(nome, 16)
            h = ws.cell(1, i)
            h.font, h.fill = cab, (azul_claro if i - 1 >= gerada and ws.title != "dicionario" else azul)
            h.alignment = Alignment(vertical="center")
            fmt = ("DD/MM/YYYY" if str(nome).startswith("data_") else '"R$" #,##0.00' if nome == "vlr_liquido"
                   else "0%" if "confianca" in str(nome) else None)
            for (cel,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                cel.font = fonte
                if fmt:
                    cel.number_format = fmt
        ws.freeze_panes = "A2"
        if ws.max_row > 1:
            t = Table(displayName=f"tb_{ws.title}", ref=f"A1:{get_column_letter(ws.max_column)}{ws.max_row}")
            t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
            ws.add_table(t)
    wb.save(caminho)
