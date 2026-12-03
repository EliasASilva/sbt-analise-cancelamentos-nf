# Projeto Cancelamentos – Faturamento SBT

> **Dados anonimizados.** Este repositório é uma cópia do projeto real, feita para portfólio.
> Clientes, agências e grupos viraram códigos fictícios (`CLI001`, `AGE001`, `GRP001`);
> transações e números de PI/NF foram trocados; nomes de pessoas, empresas e logins nos motivos
> foram substituídos; e os valores foram alterados. Datas, produtos, códigos de cancelamento e a
> estrutura dos motivos foram mantidos, por isso a classificação dá o mesmo resultado da base real.


Automatiza a análise mensal de notas canceladas: limpa a base que o TI envia,
categoriza os motivos de cancelamento e gera a base final para o Power BI.

Segue a **arquitetura medalhão**:

| Camada | Pasta | O que tem |
|---|---|---|
| Bronze | `dados/bronze/` | O arquivo **cru**, exatamente como o TI mandou. Nunca editar. |
| Prata | `dados/prata/` | Um CSV limpo por arquivo bronze (datas, valores, nomes de colunas, sem duplicadas). |
| Ouro | `dados/ouro/` | Base única de todos os meses, categorizada, pronta para o BI. |

---

## 1. Preparar o computador (só na primeira vez)

### 1.1 Instalar o Python
1. Acesse https://www.python.org/downloads/ e baixe a versão mais recente (3.11 ou superior).
2. Na instalação, **marque a opção "Add python.exe to PATH"** e clique em *Install Now*.
3. Para conferir, abra o **Prompt de Comando** (tecla Windows → digite `cmd`) e rode:
   ```
   python --version
   ```
   Deve aparecer algo como `Python 3.12.x`.

> Se o computador da empresa bloquear a instalação, peça ao TI para instalar o Python
> ou use o Anaconda/Miniconda, se já estiver liberado.

### 1.2 Instalar as bibliotecas do projeto
No Prompt de Comando, entre na pasta do projeto e instale:
```
cd caminho\da\pasta\projeto_cancelamentos
pip install -r requirements.txt
```

---

## 2. Rotina mensal (todo fechamento)

1. **Peça a base ao TI** como você já faz.
2. **Salve o arquivo em `dados/bronze/`** sem mexer em nada. Use um nome com ano e mês,
   por exemplo `2026_12_cancelamentos.xlsx`. Pode ser `.xlsx` ou `.csv`.
3. **Rode o projeto**: dê dois cliques em `executar.bat`.
   (Ou, no Prompt de Comando, dentro da pasta: `python executar.py`.)
4. **Leia o resumo** que aparece na tela (também fica salvo em `dados/ouro/log_execucao.txt`):
   quantas notas por mês, quantas duplicadas foram removidas e quantas precisam de revisão.
5. **Revise** `dados/ouro/para_revisar.csv`. Se alguma nota estiver na categoria errada,
   corrija em `revisao/ajustes_manuais.csv` (ver seção 4) e rode de novo.
6. **Atualize o Power BI** (botão *Atualizar*). Ele lê `dados/ouro/cancelamentos.csv`.

O projeto sempre reprocessa **todos** os arquivos da pasta bronze. Então pode rodar quantas
vezes quiser: o resultado é sempre o mesmo e nada é duplicado.

---

## 3. O que é gerado na pasta `dados/ouro/`

| Arquivo | Para que serve |
|---|---|
| `cancelamentos.csv` | Fonte do Power BI (separador `;`, decimal `,`, datas `AAAA-MM-DD`). |
| `cancelamentos.xlsx` | Mesma base em Excel formatado, para consulta e tabela dinâmica. |
| `dicionario_categorias.csv` | Lista de categorias com definição. Use como tabela dimensão no BI. |
| `para_revisar.csv` | Notas com motivo genérico demais (código `REV`). |
| `log_execucao.txt` | Resumo da última execução. |

### Colunas da base
- **Vêm do sistema** (só renomeadas): `grupo`, `cod_cliente`, `cod_agencia`, `emp_faturamento`,
  `competencia_campanha`, `data_emissao_nf`, `transacao`, `numero_cloud`, `competencia`,
  `natureza`, `vlr_liquido`, `data_vencimento`, `data_pagamento`, `cod_cancelamento`,
  `data_cancelamento`, `obs_cancelamento`, `reemissao`, `desc_cancelamento`.
- **Geradas pelo projeto**:
  - `mes_cancelamento` / `ano_mes_cancelamento` – a partir de `data_cancelamento`.
  - `dias_ate_cancelamento` / `faixa_prazo` – dias entre `data_emissao_nf` e `data_cancelamento`, e a faixa (até 7, 8–30, 31–90, 91–180, mais de 180 dias).
  - `flag_mes_diferente` – `S` quando a nota foi cancelada em mês diferente do mês de emissão.
  - `motivo_resumido` – o texto do motivo sem "MOT.", solicitante, aprovador e assinatura.
  - `area_responsavel` – **quem** errou, a partir de `cod_cancelamento`.
  - `regional` – SP, RJ, DF… a partir de `desc_cancelamento`.
  - `cod_categoria`, `macro_categoria`, `categoria` – **o que** aconteceu.
  - `origem_categoria` – `regra` (classificador) ou `ajuste_manual` (corrigido por você).
  - `flag_revisar` – `S` quando o motivo não permite classificar.
  - `categoria_antiga` – sua categorização manual de jan–out/2026 (só histórico).
  - `arquivo_origem` – de qual arquivo bronze a nota veio.

---

## 4. Corrigindo uma categoria (sem mexer no código)

Abra `revisao/ajustes_manuais.csv` no Excel ou Bloco de Notas e acrescente uma linha:
```
transacao;emp_faturamento;cod_categoria;observacao
2601840060;053;SIS-2;caracteres - conferido
```
- `transacao` e `emp_faturamento` identificam a nota (a mesma transação pode existir em empresas diferentes).
- `cod_categoria` precisa existir em `dicionario_categorias.csv`. Código inválido é ignorado e avisado no log.
- O ajuste manual **sempre vence** a regra automática.

Esses ajustes também vão servir de material de treino quando formos para o Machine Learning.

---

## 5. Como a categorização funciona

O arquivo `src/classificador.py` tem três partes:
1. **TAXONOMIA** – as categorias, com código, grupo e definição.
2. **REGRAS** – expressões genéricas que levam a cada categoria. A primeira que "casar" com o
   motivo vence.
3. **Regras locais** (`revisao/regras_locais.csv`) – casos lidos um a um, com trechos reais de
   motivos (nomes de clientes, pessoas, números de PI). Têm prioridade sobre as REGRAS. Linhas com `USUARIO` na segunda coluna são os logins que assinam o
   motivo (ex.: `ANALISTA;USUARIO`), para o texto da assinatura não entrar no motivo.
4. **Falha de Ibope** – só quando o motivo diz "falha de Ibope", e nunca com responsabilidade
   do Faturamento. O que não foi ao ar sem citar Ibope vai para *Veiculação não realizada*.
5. **Regra por produto** – *Falha de Ibope* só vale para produto de veiculação.
   Se a falha afetou Geração, ANTCFA, Agenciamento, Cachê ou Licenciamento, a nota vai para
   o recálculo do produto (`VAL-4` para agenciamento, `VAL-5` para os demais).

Se uma situação nova começar a se repetir nos ajustes manuais, vale transformar em regra.

---

## 6. Estrutura do projeto
```
projeto_cancelamentos/
├── executar.py            # roda tudo: bronze -> prata -> ouro
├── executar.bat           # atalho de dois cliques no Windows
├── requirements.txt
├── src/
│   ├── config.py          # pastas, nomes de colunas, ordem final
│   ├── prata.py           # limpeza
│   ├── ouro.py            # enriquecimento, ajustes, exportação
│   └── classificador.py   # categorias e regras
├── revisao/
│   ├── ajustes_manuais.csv          # correções por nota
│   └── regras_locais.csv            # regras de casos específicos
├── powerbi/                         # relatório (PBIP) e README das análises
└── dados/
    ├── bronze/
    ├── prata/
    └── ouro/
```

## 7. Se der erro
- **"faltam as colunas …"**: o TI mudou o layout da base. Compare os nomes das colunas com
  `RENOMEAR` em `src/config.py`.
- **"ATENÇÃO: datas/valores que não puderam ser convertidos"**: abra o arquivo bronze e veja
  se veio algum formato diferente nessas colunas.
- **Arquivo aberto no Excel**: feche `cancelamentos.xlsx` antes de rodar, senão o Windows
  não deixa sobrescrever.

## 8. Sobre os dados deste repositório
A pasta `dados/` traz a base anonimizada (janeiro a novembro de 2026) e o resultado já
processado. Para testar, basta rodar o `executar.bat`: ele refaz `prata/` e `ouro/` a partir de
`bronze/`. No projeto real, a pasta `dados/` fica fora do GitHub.
