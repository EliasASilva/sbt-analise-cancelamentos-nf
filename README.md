# Análise de cancelamentos de notas fiscais · SBT

Pipeline de dados em Python que limpa, consolida e **classifica automaticamente os motivos de cancelamento** de notas fiscais, com regras de negócio e um **modelo de machine learning** de classificação de texto. O resultado alimenta um relatório em **Power BI** com o impacto em imposto e a penalidade prevista pela reforma tributária.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-2.x-150458?logo=pandas&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.x-F7931E?logo=scikitlearn&logoColor=white)
![Power BI](https://img.shields.io/badge/Power%20BI-PBIP-F2C811?logo=powerbi&logoColor=black)

> **Dados anonimizados.** Este repositório é uma cópia do projeto em produção, preparada para portfólio:
> - clientes, agências e grupos foram substituídos por códigos fictícios (`CLI001`, `AGE001`, `GRP001`);
> - números de transação, PI e NF foram trocados;
> - nomes de pessoas, empresas e usuários citados nos motivos foram removidos;
> - os valores foram alterados.
>
> Datas, produtos, códigos de cancelamento e a estrutura dos motivos foram preservados. Por isso a classificação produz o mesmo resultado da base original.

---

## Contexto

Todo mês, o Faturamento analisa as notas fiscais canceladas, extraídas do sistema **SCTV**. O motivo de cada cancelamento é registrado em **texto livre**, e até então era lido e classificado manualmente, nota por nota, para montar a apresentação mensal.

Esse processo tinha três problemas:

- **Tempo:** centenas de notas lidas à mão a cada fechamento.
- **Inconsistência:** o mesmo motivo recebia categorias diferentes em meses diferentes, o que impedia comparar a evolução.
- **Risco fiscal sem medida:** a reforma tributária (LC 214/2025, art. 341-G, XVII) prevê multa para cancelamentos depois do fato gerador ou do prazo. Faltava estimar quanto isso representa.

## Solução

```mermaid
flowchart LR
    A[Base extraída do SCTV<br/>.xlsx / .csv] --> B[Bronze<br/>arquivo original]
    B --> C[Prata<br/>limpeza e padronização]
    C --> D[Ouro<br/>classificação por regras]
    D --> E[Power BI<br/>9 páginas de análise]
    D --> F[Modelo de ML<br/>sugestões e divergências]
    F --> G[Revisão humana<br/>revisar.xlsx]
    G -->|próxima execução| D
```

O Power BI usa sempre a **categoria oficial**, definida pelas regras e pelos ajustes manuais. O modelo não altera nenhuma categoria sozinho: ele sugere e aponta divergências, e o que for confirmado na revisão entra na base na execução seguinte e chega ao relatório.

| Camada | O que acontece |
|---|---|
| **Bronze** | O arquivo original, sem nenhuma alteração. |
| **Prata** | Padroniza nomes de colunas, converte datas e valores (formatos brasileiro e americano), corrige códigos e remove linhas duplicadas. |
| **Ouro** | Consolida todos os meses, calcula prazos e indicadores, identifica a área responsável e classifica cada motivo. Gera o CSV que o Power BI lê. |

O pipeline sempre reprocessa todos os arquivos da camada bronze. Pode ser executado quantas vezes for preciso, sem duplicar nada.

## Classificação dos motivos

Cada nota recebe duas informações independentes:

| Dimensão | Pergunta | Origem |
|---|---|---|
| **Área responsável** | Quem originou o erro? | Código de cancelamento registrado no sistema |
| **Categoria** | O que aconteceu? | Texto do motivo, interpretado por regras |

São **32 categorias em 12 grupos**: Valor, Falha de Ibope, Exibição, Prestação de serviço, Dados da nota, Sistema e fiscal, Negociação, Prazo e fluxo, Quantidade de notas, Duplicidade, Decisão/Outros e Revisar. A definição de cada uma está em `dados/ouro/dicionario_categorias.csv`.

O classificador (`src/classificador.py`) aplica, nesta ordem:

1. **Regras locais** (`revisao/regras_locais.csv`): casos específicos, validados um a um.
2. **Regras gerais**: expressões regulares por categoria. A primeira que se aplica ao texto define a categoria.
3. **Regras de negócio:**
   - *Falha de Ibope* só quando o motivo cita a falha de Ibope.
   - Falha de Ibope só existe em produto de veiculação. Geração (tráfego de material), cachê e licenciamento de marca são **prestação de serviço**, sem veiculação: se o serviço não aconteceu, a categoria é *Serviço não prestado*. No agenciamento, a nota vai para o recálculo do agenciamento.
4. **Ajustes manuais** (`revisao/ajustes_manuais.csv`): correção pontual de uma nota, sem alterar o código.

Motivos genéricos demais para classificar recebem o código `REV` e vão para revisão.

**Checagem de consistência:** o Faturamento não tem como originar uma falha de Ibope. Quando o motivo cita falha de Ibope e o código de cancelamento é do Faturamento, a combinação indica um erro de lançamento de quem cancelou a nota. Ela vai para revisão com um alerta, em vez de ser classificada automaticamente.

## Modelo de machine learning

As regras definem a categoria oficial. O modelo funciona como **segunda opinião**: aprende com as notas já classificadas e prevê a categoria só a partir do texto.

| Etapa | Como é feito |
|---|---|
| Entrada | Motivo resumido, produto (natureza) e área responsável |
| Representação | TF-IDF de palavras (1 e 2 palavras) e de trechos de 3 a 5 letras, que toleram erros de digitação e abreviações |
| Classificador | Regressão logística com pesos balanceados entre as categorias |
| Regras de negócio | As previsões respeitam a mesma restrição das regras: produto que não é veiculação nunca é Falha de Ibope nem Veiculação não realizada |
| Validação | Validação cruzada em 5 partes, **agrupada por texto**: motivos idênticos ficam sempre na mesma parte, então o modelo é testado só em textos que nunca viu |

**Resultados na validação** (`dados/ouro/modelo_metricas.txt`):

| Métrica | Valor |
|---|---|
| Acerto em textos nunca vistos | 74,5% |
| F1 médio por categoria | 64,5% |
| Referência: chutar sempre a categoria mais comum | 10,1% |
| Acerto quando a confiança é de 60% ou mais (43% das notas) | **94,4%** |

**Como o resultado é usado** (`dados/ouro/modelo_previsoes.csv`):
- **Planilha de revisão (`revisao/revisar.xlsx`):** a cada execução, o pipeline gera uma planilha com duas abas: **revisar** (notas sem categoria, decisão obrigatória) e **divergencias** (notas em que o modelo discorda das regras com confiança alta, revisão opcional), mostrando lado a lado a categoria atual e a sugestão do modelo com a confiança. A pessoa escolhe a categoria correta numa lista suspensa. Na execução seguinte, as decisões são gravadas em `revisao/ajustes_manuais.csv` (histórico permanente) e a planilha volta só com o que ainda falta decidir. A decisão final continua sendo humana.
- **Divergências com confiança alta:** notas em que o modelo discorda das regras com segurança. São as primeiras a conferir, porque indicam uma regra que errou ou um texto ambíguo.
- **Confiança como critério:** acima de 60%, o modelo acerta 94% das vezes. Abaixo disso, a decisão fica com a revisão manual.

**Limitações:**
- **Rótulos vindos das regras:** as respostas usadas no treino vêm das regras e dos ajustes manuais. O acerto mede o quanto o modelo reproduz essa classificação, e não se ela está correta. O próximo passo é rotular manualmente uma amostra para medir a qualidade de verdade.
- **Categorias com um único texto repetido:** o modelo não consegue aprendê-las na validação agrupada, e elas aparecem com acerto zero no relatório por categoria.
- **Base pequena:** 1.250 notas para 32 categorias. O desempenho tende a melhorar a cada mês, conforme a base cresce.

## Principais resultados

Números da base de janeiro a novembro de 2026 (1.250 notas). Os percentuais da base anonimizada ficam próximos aos da base original.

- **9 das 32 categorias** concentram **80% do valor cancelado**. A principal, solicitação superior/decisão interna, responde sozinha por cerca de 22%.
- **73% das notas** são canceladas em um mês diferente do mês de emissão, o que afeta fechamentos já encerrados.
- **22% do valor** é cancelado **mais de 180 dias** depois da emissão.
- **37% do valor** cancelado **não é reemitido**: é receita que de fato deixa de ser faturada.
- **10 clientes** respondem por **60% do valor**, de um total de 316.
- Só **0,4% das notas** ficam sem classificação automática.

## Relatório em Power BI

O relatório (`powerbi/Cancelamentos.pbip`) segue a identidade visual da marca e tem navegação entre as páginas:

| Página | Pergunta que responde |
|---|---|
| Cenário anual | Quanto foi cancelado no ano, mês a mês, e qual o imposto e a penalidade estimados? |
| Motivos do mês | O que levou aos cancelamentos no mês escolhido? |
| Responsabilidade | Quais áreas e regionais originaram os cancelamentos? |
| Onde atacar | Quais poucos motivos explicam a maior parte do valor (Pareto)? |
| Tendência | Os motivos estão aumentando ou diminuindo? |
| Prazo e reemissão | Quanto tempo leva para cancelar e quanto do valor não volta a ser faturado? |
| Produto e clientes | Em quais produtos e clientes os cancelamentos se concentram? |

**Imposto estimado:** valor cancelado × alíquota (padrão de 28%, ajustável no relatório). **Penalidade:** 66% do imposto quando o cancelamento é posterior ao fato gerador, e 33% quando é posterior ao prazo. Os valores são estimativas para dimensionar o risco, não um cálculo fiscal oficial.

A explicação de cada página está em [`powerbi/README.md`](powerbi/README.md).

## Como executar

**Requisitos:** Python 3.11 ou superior e Power BI Desktop.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
python executar.py              # ou dois cliques em executar.bat
```

O resumo da execução aparece na tela e também fica salvo em `dados/ouro/log_execucao.txt`: notas por mês, duplicadas removidas, notas para revisão e o desempenho do modelo.

**Para abrir o relatório:**
1. Abra `powerbi/Cancelamentos.pbip`.
2. Vá em **Transformar dados → Editar parâmetros → Pasta** e informe o caminho completo da pasta `dados/ouro`.
3. Clique em **Atualizar**.

## Estrutura

```
├── executar.py / executar.bat     # executa o pipeline completo
├── requirements.txt
├── src/
│   ├── config.py                  # caminhos, colunas e ordem final
│   ├── prata.py                   # limpeza e padronização
│   ├── ouro.py                    # enriquecimento, classificação e exportação
│   ├── classificador.py           # taxonomia e regras
│   ├── modelo.py                  # modelo de machine learning (scikit-learn)
│   └── revisao.py                 # planilha de revisão com escolha da categoria
├── revisao/
│   ├── regras_locais.csv          # regras de casos específicos
│   ├── revisar.xlsx               # planilha de revisão (gerada a cada execução)
│   └── ajustes_manuais.csv        # decisões da revisão (histórico de correções por nota)
├── dados/
│   ├── bronze/                    # arquivo original
│   ├── prata/                     # arquivo limpo
│   └── ouro/                      # base final, dicionário, notas para revisar e saídas do modelo
└── powerbi/                       # relatório no formato PBIP (modelo TMDL + relatório PBIR)
```

## Dicionário de dados (colunas geradas)

| Coluna | Descrição |
|---|---|
| `dias_ate_cancelamento` / `faixa_prazo` | Dias entre emissão e cancelamento, e a faixa (até 7, 8–30, 31–90, 91–180, mais de 180) |
| `flag_mes_diferente` | `S` quando a nota foi cancelada em mês diferente da emissão |
| `motivo_resumido` | Texto do motivo sem cabeçalho, solicitante, aprovador e assinatura |
| `area_responsavel` / `regional` | Quem originou o cancelamento e a regional |
| `cod_categoria` / `macro_categoria` / `categoria` | O que aconteceu, na taxonomia do projeto |
| `origem_categoria` | `regra` (classificador) ou `ajuste_manual` |
| `flag_revisar` | `S` quando o motivo não permite classificar |

## Próximos passos

- Rotular manualmente uma amostra de notas para medir a qualidade real das regras e do modelo.
- Testar representações de texto mais ricas (embeddings) quando a base estiver maior.
- Levar as sugestões do modelo para uma página do relatório em Power BI.
- Gerar alertas automáticos quando uma categoria crescer acima da média dos meses anteriores.

## Tecnologias

Python · pandas · scikit-learn · openpyxl · Power BI (DAX, Power Query, PBIP/TMDL) · arquitetura medalhão

---

**Elias Silva** · Analista de Dados e Faturamento
[LinkedIn](https://www.linkedin.com/in/elias-silva-b45428116/) · [GitHub](https://github.com/EliasASilva)
