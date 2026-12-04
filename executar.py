"""Roda o projeto inteiro: bronze -> prata -> ouro.

Uso:  python executar.py
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import pandas as pd  # noqa: E402

from config import AJUSTES, BRONZE, OURO, PRATA, RENOMEAR  # noqa: E402
from ouro import aplicar_ajustes, enriquecer, exportar, finalizar  # noqa: E402
from prata import ErroDeColunas, limpar  # noqa: E402
from revisao import gerar_planilha, importar_planilha  # noqa: E402

EXTENSOES = (".xlsx", ".xls", ".xlsm", ".csv")


def main() -> int:
    log = [f"Execução em {datetime.now():%d/%m/%Y %H:%M}", ""]

    def dizer(msg=""):
        print(msg)
        log.append(msg)

    arquivos = sorted(p for p in BRONZE.iterdir() if p.suffix.lower() in EXTENSOES and not p.name.startswith("~$"))
    if not arquivos:
        dizer(f"Nenhum arquivo em {BRONZE}. Coloque a base do TI nessa pasta e rode de novo.")
        return 1

    # ---------------- BRONZE -> PRATA ----------------
    dizer("=== PRATA (limpeza) ===")
    PRATA.mkdir(parents=True, exist_ok=True)
    tabelas = []
    for arq in arquivos:
        try:
            df, info = limpar(arq)
        except ErroDeColunas as e:
            dizer(f"ERRO  {e}")
            return 1
        df.to_csv(PRATA / f"{arq.stem}.csv", sep=";", decimal=",", index=False,
                  encoding="utf-8-sig", date_format="%Y-%m-%d")
        tabelas.append(df)
        dizer(f"{info['arquivo']}: {info['linhas_lidas']} lidas, "
              f"{info['duplicadas_removidas']} duplicadas removidas, {info['linhas_finais']} finais")
        if info["datas_invalidas"] or info["valores_invalidos"]:
            dizer(f"  ATENÇÃO: {info['datas_invalidas']} datas de cancelamento e "
                  f"{info['valores_invalidos']} valores que não puderam ser convertidos.")

    # ---------------- PRATA -> OURO ----------------
    dizer("")
    dizer("=== OURO (consolidação e categorização) ===")
    base = pd.concat(tabelas, ignore_index=True)
    colunas_sistema = list(RENOMEAR.values())
    n = len(base)
    base = base.drop_duplicates(subset=colunas_sistema, keep="first")
    if n - len(base):
        dizer(f"{n - len(base)} notas repetidas entre arquivos diferentes foram removidas.")

    base = enriquecer(base)
    PLANILHA_REVISAO = AJUSTES.parent / "revisar.xlsx"
    for msg in importar_planilha(PLANILHA_REVISAO, AJUSTES):
        dizer(msg)
    base, avisos = aplicar_ajustes(base, AJUSTES)
    for a in avisos:
        dizer(f"  {a}")
    base = finalizar(base)

    # ---------------- MODELO (machine learning) ----------------
    dizer("")
    dizer("=== MODELO (machine learning) ===")
    OURO.mkdir(parents=True, exist_ok=True)
    sugestoes, extras = None, []
    try:
        from modelo import executar_modelo
        linhas, sugestoes = executar_modelo(base, OURO)
        for linha in linhas:
            dizer(linha)
        extras = [OURO / "modelo_previsoes.csv", OURO / "modelo_metricas.txt"]
    except ImportError:
        dizer("scikit-learn não instalado: rode  pip install -r requirements.txt  (o restante foi gerado normalmente)")
    saidas = exportar(base, OURO, sugestoes) + extras
    dizer("")
    for msg in gerar_planilha(base, sugestoes, PLANILHA_REVISAO):
        dizer(msg)

    # ---------------- RESUMO ----------------
    dizer("")
    dizer("=== RESUMO POR MÊS ===")
    resumo = base.groupby("ano_mes_cancelamento").agg(notas=("transacao", "size"),
                                                      valor=("vlr_liquido", "sum"),
                                                      revisar=("flag_revisar", lambda s: (s == "S").sum()))
    for mes, r in resumo.iterrows():
        valor = f"{r.valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        dizer(f"{mes}: {int(r.notas):>4} notas | R$ {valor:>16} | {int(r.revisar)} para revisar")
    dizer("")
    dizer(f"Total: {len(base)} notas | ajustes manuais aplicados: {(base.origem_categoria == 'ajuste_manual').sum()}")
    dizer("Arquivos gerados:")
    for s in saidas:
        dizer(f"  {s.relative_to(OURO.parent.parent)}")

    (OURO / "log_execucao.txt").write_text("\n".join(log), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
