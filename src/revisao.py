"""Planilha de revisão: revisao/revisar.xlsx

A cada execução o programa:
  1. LÊ a planilha anterior e guarda em revisao/ajustes_manuais.csv o que foi preenchido na
     coluna "categoria_correta" (a decisão fica salva para sempre);
  2. aplica os ajustes;
  3. GERA a planilha de novo, só com o que ainda falta decidir:
     - notas em Revisar (o classificador não soube a categoria);
     - notas em que o modelo discorda das regras com confiança alta.

Abas:
  revisar      -> notas sem categoria (obrigatório decidir)
  divergencias -> notas em que o modelo discorda das regras (opcional; em branco = mantém a atual)
Para decidir: escolha a categoria na lista da coluna "categoria_correta", salve e feche a planilha.
"""
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from classificador import TAXONOMIA

COLUNAS = ["tipo", "transacao", "emp_faturamento", "data_cancelamento", "area_responsavel", "natureza",
           "vlr_liquido", "motivo_resumido", "alerta", "categoria_atual", "sugestao_modelo", "confianca_modelo",
           "categoria_correta", "observacao"]


def _rotulo(cod: str) -> str:
    return f"{cod} - {TAXONOMIA[cod][1]}" if cod in TAXONOMIA else str(cod)


def importar_planilha(xlsx: Path, csv: Path) -> list[str]:
    """Copia as decisões preenchidas na planilha para o ajustes_manuais.csv."""
    if not xlsx.exists():
        return []
    try:
        abas = pd.read_excel(xlsx, sheet_name=None, dtype=str)
    except Exception:
        return ["Planilha de revisão não pôde ser lida. Nada importado."]
    partes = [d.fillna("") for nome, d in abas.items()
              if nome in ("revisar", "divergencias") and "categoria_correta" in d.columns]
    if not partes:
        return []
    df = pd.concat(partes, ignore_index=True)
    df = df[df["categoria_correta"].str.strip() != ""]
    if df.empty:
        return []

    msgs, linhas = [], []
    for _, r in df.iterrows():
        cod = r["categoria_correta"].split(" - ")[0].strip().upper()
        if cod not in TAXONOMIA:
            msgs.append(f"Revisão ignorada: categoria '{r['categoria_correta']}' não existe (transação {r['transacao']}).")
            continue
        obs = r.get("observacao", "").strip() or "revisado na planilha"
        obs = obs.replace(";", ",").replace("\n", " ")
        linhas.append(f"{r['transacao'].strip()};{r['emp_faturamento'].strip().zfill(3)};{cod};{obs}")

    if linhas:
        texto = csv.read_text(encoding="utf-8-sig") if csv.exists() else \
            "transacao;emp_faturamento;cod_categoria;observacao\n"
        if not texto.endswith("\n"):
            texto += "\n"
        csv.write_text(texto + "\n".join(linhas) + "\n", encoding="utf-8-sig")
        msgs.insert(0, f"{len(linhas)} decisões da planilha de revisão salvas em ajustes_manuais.csv.")
    return msgs


def gerar_planilha(base: pd.DataFrame, sugestoes: pd.DataFrame | None, xlsx: Path) -> list[str]:
    """Gera a planilha com o que falta decidir."""
    rev = base["cod_categoria"].eq("REV")
    tipo = pd.Series("", index=base.index)
    tipo[rev] = "1. Revisar"
    if sugestoes is not None:
        div = sugestoes["situacao"].eq("diverge_com_confianca")
        tipo[div & ~rev] = "2. Divergência do modelo"
    sel = tipo.ne("")

    df = base.loc[sel, ["transacao", "emp_faturamento", "data_cancelamento", "area_responsavel", "natureza",
                        "vlr_liquido", "motivo_resumido", "cod_categoria"]].copy()
    df.insert(0, "tipo", tipo[sel])
    ibope = df["motivo_resumido"].fillna("").str.contains(r"ibope", case=False)
    df["alerta"] = ""
    df.loc[ibope & df["area_responsavel"].eq("Faturamento"),
           "alerta"] = "Possível erro de lançamento: motivo de falha de Ibope com código de cancelamento do Faturamento"
    df["categoria_atual"] = df.pop("cod_categoria").map(_rotulo)
    if sugestoes is not None:
        df["sugestao_modelo"] = sugestoes.loc[df.index, "cod_categoria_ml"].map(_rotulo)
        df["confianca_modelo"] = sugestoes.loc[df.index, "confianca_ml"]
    else:
        df["sugestao_modelo"], df["confianca_modelo"] = "", None
    df["categoria_correta"], df["observacao"] = "", ""
    df = df.sort_values(["tipo", "motivo_resumido", "transacao"])[COLUNAS]

    rev_df = df[df["tipo"] == "1. Revisar"].drop(columns="tipo")
    div_df = df[df["tipo"] != "1. Revisar"].drop(columns="tipo")
    try:
        with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
            rev_df.to_excel(w, sheet_name="revisar", index=False)
            div_df.to_excel(w, sheet_name="divergencias", index=False)
            pd.DataFrame({"categorias": [_rotulo(c) for c in TAXONOMIA if c != "REV"]}).to_excel(
                w, sheet_name="categorias", index=False)
    except PermissionError:
        return ["ATENÇÃO: feche o revisar.xlsx no Excel e rode de novo (a planilha não foi atualizada)."]

    _formatar(xlsx, {"revisar": len(rev_df), "divergencias": len(div_df)})
    return [f"Planilha revisao/revisar.xlsx: aba 'revisar' com {len(rev_df)} notas (obrigatório) e "
            f"aba 'divergencias' com {len(div_df)} notas (opcional)."]


def _formatar(xlsx: Path, linhas: dict) -> None:
    wb = load_workbook(xlsx)
    for aba, n in linhas.items():
        _formatar_aba(wb[aba], n)
    wb["categorias"].column_dimensions["A"].width = 60
    wb.save(xlsx)


def _formatar_aba(ws, n: int) -> None:
    cols = COLUNAS[1:]
    fonte, cab = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True, color="FFFFFF")
    azul, amarelo = PatternFill("solid", fgColor="1F3864"), PatternFill("solid", fgColor="FFF2CC")
    larguras = {"transacao": 13, "emp_faturamento": 9, "data_cancelamento": 12,
                "area_responsavel": 20, "natureza": 10, "vlr_liquido": 15, "motivo_resumido": 70, "alerta": 40,
                "categoria_atual": 40, "sugestao_modelo": 40, "confianca_modelo": 11,
                "categoria_correta": 45, "observacao": 30}
    for i, nome in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = larguras[nome]
        h = ws.cell(1, i)
        h.font, h.fill = cab, (PatternFill("solid", fgColor="C00000") if nome == "categoria_correta" else azul)
        h.alignment = Alignment(vertical="center", wrap_text=True)
        for linha in range(2, n + 2):
            c = ws.cell(linha, i)
            c.font = fonte
            c.alignment = Alignment(vertical="top", wrap_text=nome in ("motivo_resumido", "alerta"))
            if nome == "alerta" and c.value:
                c.font = Font(name="Arial", size=10, bold=True, color="C00000")
            if nome == "vlr_liquido":
                c.number_format = '"R$" #,##0.00'
            elif nome == "confianca_modelo":
                c.number_format = "0%"
            elif nome == "data_cancelamento":
                c.number_format = "DD/MM/YYYY"
            elif nome in ("categoria_correta", "observacao"):
                c.fill = amarelo
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(n + 1, 2)}"
    if n:
        col = get_column_letter(cols.index("categoria_correta") + 1)
        dv = DataValidation(type="list", formula1=f"=categorias!$A$2:$A${len(TAXONOMIA)}", allow_blank=True,
                            showErrorMessage=True, errorTitle="Categoria inválida",
                            error="Escolha uma categoria da lista.")
        dv.add(f"{col}2:{col}{n + 1}")
        ws.add_data_validation(dv)
