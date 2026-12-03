"""Modelo de machine learning para classificar os motivos de cancelamento.

O classificador de regras (classificador.py) continua sendo quem define a categoria oficial.
O modelo aprende com as notas já classificadas e serve como segunda opinião:
  - mede quanto a categoria pode ser prevista só a partir do texto (validação cruzada);
  - aponta notas em que o modelo discorda das regras (possível erro de regra ou caso novo);
  - sugere uma categoria, com grau de confiança, para as notas em "Revisar".

Técnica: TF-IDF (palavras e pedaços de palavras) + regressão logística, com scikit-learn.
Arquivos gerados em dados/ouro/:
  - modelo_previsoes.csv : previsão do modelo para cada nota
  - modelo_metricas.txt  : desempenho do modelo
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline

from classificador import NAO_VEICULACAO, TAXONOMIA, sem_acento

MIN_EXEMPLOS = 3          # categorias com menos exemplos ficam fora do treino (não dá para aprender)
CONFIANCA_ALTA = 0.60     # a partir daqui a sugestão é considerada confiável


def texto_modelo(df: pd.DataFrame) -> pd.Series:
    """Motivo resumido + produto + área (o produto e a área também influenciam a categoria)."""
    motivo = df["motivo_resumido"].fillna("").map(sem_acento)
    produto = "produto_" + df["natureza"].fillna("").str.lower()
    area = "area_" + df["area_responsavel"].fillna("").map(sem_acento).str.replace(" ", "_")
    return motivo + " " + produto + " " + area


def novo_modelo() -> Pipeline:
    return Pipeline([
        ("tfidf", FeatureUnion([
            ("palavras", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
            ("trechos", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)),
        ])),
        ("clf", LogisticRegression(C=10, class_weight="balanced", max_iter=5000)),
    ])


def aplicar_regras_negocio(proba: np.ndarray, classes: np.ndarray, df: pd.DataFrame) -> np.ndarray:
    """O modelo segue as mesmas regras de negócio do classificador:
    - responsabilidade do Faturamento nunca é Falha de Ibope;
    - produto que não é veiculação nunca é Falha de Ibope nem Veiculação não realizada."""
    proba = proba.copy()
    cls = list(classes)
    fat = df["area_responsavel"].eq("Faturamento").values
    nat = df["natureza"].fillna("").str.strip().str.upper().str.startswith(NAO_VEICULACAO).values
    if "IBP-1" in cls:
        proba[fat | nat, cls.index("IBP-1")] = 0
    if "EXI-2" in cls:
        proba[nat, cls.index("EXI-2")] = 0
    soma = proba.sum(axis=1, keepdims=True)
    return np.divide(proba, soma, out=np.zeros_like(proba), where=soma > 0)


def _nome(cod: str) -> str:
    return TAXONOMIA.get(cod, ("", cod, ""))[1]


def avaliar(x: pd.Series, y: pd.Series, grupos: pd.Series, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Validação cruzada em 5 partes. Textos iguais ficam sempre na mesma parte,
    para o modelo nunca ser testado num texto que ele já viu no treino.
    Devolve a previsão e a confiança de cada nota, feitas por um modelo que não a viu."""
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
    prev = np.empty(len(y), dtype=object)
    conf = np.zeros(len(y))
    for treino, teste in cv.split(x, y, grupos):
        m = novo_modelo().fit(x.iloc[treino], y.iloc[treino])
        p = aplicar_regras_negocio(m.predict_proba(x.iloc[teste]), m.classes_, df.iloc[teste])
        prev[teste] = m.classes_[p.argmax(axis=1)]
        conf[teste] = p.max(axis=1)
    return prev, conf


def executar_modelo(base: pd.DataFrame, pasta: Path) -> tuple[list[str], pd.DataFrame]:
    """Treina, avalia e prevê. Devolve as linhas do resumo e a tabela de previsões (mesmo índice da base)."""
    warnings.filterwarnings("ignore")
    linhas = []
    x_todos = texto_modelo(base)
    rotulado = base["cod_categoria"].ne("REV")
    contagem = base.loc[rotulado, "cod_categoria"].value_counts()
    validas = contagem[contagem >= MIN_EXEMPLOS].index
    treino = rotulado & base["cod_categoria"].isin(validas)

    x, y = x_todos[treino], base.loc[treino, "cod_categoria"]
    grupos = base.loc[treino, "motivo_resumido"].fillna("").map(sem_acento)

    # 1) Avaliação honesta (validação cruzada por texto)
    prev_cv, conf_cv = avaliar(x, y, grupos, base[treino])
    acc = accuracy_score(y, prev_cv)
    f1m = f1_score(y, prev_cv, average="macro")
    f1w = f1_score(y, prev_cv, average="weighted")
    base_ref = y.value_counts(normalize=True).iloc[0]

    # 2) Modelo final, treinado com tudo
    modelo = novo_modelo().fit(x, y)
    proba = aplicar_regras_negocio(modelo.predict_proba(x_todos), modelo.classes_, base)
    classes = modelo.classes_
    cod_ml = classes[proba.argmax(axis=1)]
    conf = proba.max(axis=1)

    prev = base[["transacao", "emp_faturamento", "data_cancelamento", "area_responsavel", "natureza",
                 "motivo_resumido", "vlr_liquido", "cod_categoria", "categoria"]].copy()
    # Notas do treino: vale a previsão da validação cruzada (feita sem ver a nota).
    # Demais (Revisar e categorias raras): previsão do modelo final.
    cod_ml = pd.Series(cod_ml, index=base.index)
    conf = pd.Series(conf, index=base.index)
    cod_ml[treino] = prev_cv
    conf[treino] = conf_cv
    prev["cod_categoria_ml"] = cod_ml
    prev["categoria_ml"] = cod_ml.map(_nome)
    prev["confianca_ml"] = conf.round(3)
    prev["situacao"] = np.select(
        [base["cod_categoria"].eq("REV"), base["cod_categoria"].eq(cod_ml),
         conf >= CONFIANCA_ALTA],
        ["sugestao_para_revisar", "concorda", "diverge_com_confianca"], default="diverge_sem_confianca")
    ordem = {"sugestao_para_revisar": 0, "diverge_com_confianca": 1, "diverge_sem_confianca": 2, "concorda": 3}
    tabela = prev.copy()
    prev = prev.sort_values(["situacao", "confianca_ml"], key=lambda s: s.map(ordem) if s.name == "situacao" else -s)
    prev.to_csv(pasta / "modelo_previsoes.csv", sep=";", decimal=",", index=False, encoding="utf-8-sig",
                date_format="%Y-%m-%d")

    # 3) Métricas
    alta = conf_cv >= CONFIANCA_ALTA
    acc_alta = (prev_cv[alta] == y.values[alta]).mean() if alta.any() else 0
    diverge = (prev["situacao"] == "diverge_com_confianca").sum()
    sugest = prev[prev["situacao"] == "sugestao_para_revisar"]
    rel = [
        "MODELO DE MACHINE LEARNING - CLASSIFICAÇÃO DOS MOTIVOS",
        "Técnica: TF-IDF (palavras e trechos de 3 a 5 letras) + regressão logística",
        "Entrada: motivo, produto (natureza) e área responsável; as previsões seguem as regras de negócio",
        "(Faturamento nunca é Falha de Ibope; produto que não é veiculação nunca é Ibope nem Veiculação não realizada)",
        f"Notas usadas no treino: {treino.sum()} de {len(base)} "
        f"({rotulado.sum() - treino.sum()} em categorias com menos de {MIN_EXEMPLOS} exemplos ficaram de fora; "
        f"{(~rotulado).sum()} em Revisar)",
        f"Categorias aprendidas: {len(classes)}",
        "",
        "DESEMPENHO EM TEXTOS NUNCA VISTOS (validação cruzada em 5 partes, agrupada por texto)",
        f"  Acerto geral:            {acc:.1%}",
        f"  F1 médio por categoria:  {f1m:.1%}   (cada categoria com o mesmo peso)",
        f"  F1 ponderado:            {f1w:.1%}",
        f"  Referência (chutar sempre a categoria mais comum): {base_ref:.1%}",
        "",
        "ATENÇÃO: as respostas certas vêm das regras e dos ajustes manuais. O acerto mede o quanto o",
        "modelo reproduz essa classificação a partir do texto, não se a classificação está correta.",
        "",
        f"Quando a confiança é >= {CONFIANCA_ALTA:.0%} ({alta.mean():.1%} das notas), o acerto sobe para {acc_alta:.1%}",
        f"Notas em que o modelo discorda das regras com confiança alta: {diverge}  (ver modelo_previsoes.csv)",
        "  -> são as primeiras a conferir: ou a regra errou, ou o texto é ambíguo.",
        "",
        "Categorias com recall 0 costumam ter um único texto repetido em todas as notas: como textos",
        "iguais ficam juntos na validação, o modelo nunca viu um exemplo dela antes do teste.",
        f"Sugestões para notas em Revisar: {len(sugest)}",
        "",
        "DESEMPENHO POR CATEGORIA (validação cruzada)",
        classification_report(y, prev_cv, zero_division=0, digits=2),
    ]
    (pasta / "modelo_metricas.txt").write_text("\n".join(rel), encoding="utf-8")

    linhas.append(f"Acerto em textos nunca vistos: {acc:.1%} (F1 médio por categoria: {f1m:.1%})")
    linhas.append(f"Com confiança >= {CONFIANCA_ALTA:.0%} ({alta.mean():.0%} das notas): acerto de {acc_alta:.1%}")
    linhas.append(f"Notas em que o modelo discorda das regras com confiança alta: {diverge}")
    for _, r in sugest.iterrows():
        nivel = "" if r.confianca_ml >= CONFIANCA_ALTA else " - confiança baixa, decidir manualmente"
        linhas.append(f"  Sugestão para {r.transacao}: {r.categoria_ml} ({r.confianca_ml:.0%}){nivel}")
    return linhas, tabela
