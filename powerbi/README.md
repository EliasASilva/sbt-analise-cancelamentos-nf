# Relatório de cancelamentos de notas fiscais

Relatório em Power BI que acompanha, mês a mês, as notas fiscais canceladas pelo Faturamento. Ele mostra quanto foi cancelado, por que, quem originou o cancelamento e quanto isso custaria em imposto e penalidade com a reforma tributária.

## De onde vêm os dados

1. A TI envia a base de cancelamentos do mês.
2. O `executar.bat` limpa a base, junta com os meses anteriores e classifica cada motivo (Obs. Canc) em uma categoria.
3. O resultado fica em `dados\ouro\cancelamentos.csv` e `dados\ouro\dicionario_categorias.csv`.
4. No Power BI, **Página Inicial → Atualizar** lê esses dois arquivos.

> **Dados anonimizados.** Para abrir no seu computador: **Página Inicial → Transformar dados → Editar parâmetros → Pasta**, cole o caminho completo da pasta `dados\ouro` do projeto (terminando em `\`) e clique em **Atualizar**.

Cada nota cancelada é uma linha. O valor usado em todo o relatório é o **valor líquido** da nota.

## Como ler a classificação

Cada nota tem duas informações diferentes:

| Informação | Pergunta que responde | De onde vem |
|---|---|---|
| **Área responsável** | Quem errou? | Código de cancelamento (Cod Canc) informado no sistema |
| **Categoria** e **grupo de motivo** | O que aconteceu? | Texto do motivo (Obs. Canc), lido pelas regras do classificador |

São 31 categorias, organizadas em 11 grupos de motivo: Valor, Falha de Ibope, Exibição, Dados da nota, Sistema e fiscal, Negociação, Prazo e fluxo, Quantidade de notas, Duplicidade, Decisão/Outros e Revisar. A definição de cada categoria está em `dicionario_categorias.csv`.

Regras importantes:

- **Falha de Ibope:** só quando o motivo diz "falha de Ibope". Nunca quando a responsabilidade é do Faturamento.
- **Veiculação não realizada (sem falha de Ibope):** casos que não foram ao ar ou foram abatidos, mas o motivo não cita Ibope. Exemplos: falhas de checking/CKIC, falhas regionais, praça que não exibiu, ação não realizada.
- **Produtos que não são veiculação:** se o problema aconteceu em geração, agenciamento, cachê, licenciamento ou ANTCFA, a nota vai para a categoria de recálculo do produto, e não para Falha de Ibope.
- **Revisar:** o motivo não tem informação suficiente. Defina a categoria em `revisao\ajustes_manuais.csv`.

## Imposto e penalidade

- **Imposto estimado** = valor cancelado × alíquota. A alíquota padrão é **28%**, informada pela área fiscal. Para simular outra, escolha o valor na lista "alíquota do imposto" (páginas 03 e 04).
- **Penalidade (66%)** = 66% do imposto estimado. É a multa quando a nota é cancelada depois do fato gerador.
- **Penalidade (33%)** = 33% do imposto estimado. É a multa quando a nota é cancelada depois do prazo.

Base legal: LC 214/2025, art. 341-G, XVII (incluído pela LC 227/2026). Em 2026 a cobrança é educativa, e as multas valem a partir de 2027. Os valores do relatório são uma **estimativa** para dimensionar o risco, não um cálculo fiscal oficial.

---

## As páginas

### 01 · Capa e 02 · Menu
Abertura e navegação. Na capa, clique em qualquer lugar para ir ao menu. Em todas as páginas, o menu do topo leva a qualquer outra página, e a página atual aparece em azul.

### 03 · Cenário anual
**Pergunta:** quanto cancelamos no ano e quanto isso custaria com a reforma tributária?

- **Cartões:**
  - **Notas canceladas** e **valor cancelado:** o tamanho do problema no período.
  - **Média mensal de notas:** o ritmo normal, para comparar com cada mês.
  - **Imposto estimado** e **penalidades (66% e 33%):** quanto isso custaria em imposto e multa.
- **Tabela por mês:** quantidade, valor, participação de cada mês no total, imposto e as duas penalidades.

**O que observar:** meses muito acima da média e o peso de cada mês no total do ano. Um mês com poucas notas pode ter muito valor, se alguma nota grande foi cancelada.

**Filtros:** ano e alíquota.

### 04 · Motivos do mês
**Pergunta:** o que levou ao cancelamento das notas no mês escolhido?

- **Cartões:** notas, valor, imposto e penalidades do mês.
- **Tabela por motivo:** grupo de motivo, com cada categoria dentro dele (clique no **+** para abrir), do maior para o menor valor.

**O que observar:** quais motivos puxaram o valor do mês. É a página do fechamento mensal, que substitui o slide de motivos por mês.

**Filtros:** mês (um por vez; sem seleção, mostra o período todo) e alíquota.

### 05 · Responsabilidade
**Pergunta:** quem originou os cancelamentos?

- **Tabela por área responsável:** abra cada área para ver as regionais (SP, RJ, DF, POA, RP, Jaú, Belém).
- **Barras:** valor cancelado por área, do maior para o menor.

**O que observar:** as áreas que concentram o valor. É por elas que se combinam planos de ação e cobrança. Regionais em branco são notas sem regional na descrição do cancelamento.

**Filtro:** mês.

### 06 · Onde atacar
**Pergunta:** quais poucos motivos explicam a maior parte do valor?

- **Pareto:**
  - **Colunas:** o valor das 10 categorias que mais pesam.
  - **Linha:** quanto essas categorias acumulam do total.
  - **Nomes resumidos:** no eixo, os nomes das categorias aparecem resumidos para caber. O nome completo está nas tabelas.
- **Grupo de motivo × área responsável:** cruza o que aconteceu com quem errou. Cada célula mostra quanto foi cancelado naquela combinação.

**O que observar:** a regra 80/20. Em geral, poucas categorias passam de 80% do valor. Se for preciso escolher onde agir, comece pelas primeiras colunas e use a tabela de baixo para saber com qual área falar.

**Filtro:** mês.

### 07 · Tendência
**Pergunta:** os motivos estão aumentando ou diminuindo? As correções estão funcionando?

- **Linhas:** quantidade de notas de cada grupo de motivo, mês a mês. Passe o mouse para ver a legenda.
- **Contra o mês anterior:** valor de cada mês, valor do mês anterior e a variação em %.

**O que observar:** grupos que crescem por vários meses seguidos indicam um problema que está piorando. Grupos que caem depois de uma ação mostram que a correção funcionou. Use o filtro de grupo para acompanhar um motivo específico.

**Filtro:** grupo de motivo.

### 08 · Prazo e reemissão
**Pergunta:** quanto tempo leva para uma nota ser cancelada, e quanto do valor não volta a ser faturado?

- **Cartões:**
  - **Prazo mediano (dias):** metade das notas é cancelada em até esse número de dias depois da emissão.
  - **Canceladas em outro mês:** percentual de notas emitidas em um mês e canceladas em outro. Afetam o fechamento contábil e fiscal do mês de emissão.
  - **Valor sem reemissão** e **% sem reemissão:** quanto foi cancelado e não voltou a ser faturado. É a receita que de fato se perdeu ou foi adiada.
- **Prazo até o cancelamento:** valor cancelado por faixa de dias (até 7, 8 a 30, 31 a 90, 91 a 180, mais de 180).
- **Reemitido x não reemitido:** quanto do valor voltou a ser faturado.

**O que observar:**
- **Cancelamentos com mais de 180 dias:** são os mais arriscados, porque a nota já pode ter sido paga ou contabilizada.
- **Valor sem reemissão:** quanto maior, mais receita foi perdida de fato.

**Filtro:** mês.

### 09 · Produto e clientes
**Pergunta:** em quais produtos e em quais clientes os cancelamentos se concentram?

- **Por produto:** valor cancelado por natureza de serviço (veiculação, geração, merchandising, cachê etc.).
- **10 clientes com maior valor:** quantidade de notas, valor e participação de cada um no total.

**O que observar:** produtos e clientes que se repetem. Poucos clientes costumam concentrar boa parte do valor, e um alinhamento com eles (cadastro, fluxo de emissão, exigências de nota) evita cancelamentos recorrentes.

**Filtro:** grupo de motivo.

---

## Rotina mensal

1. Salve a base nova da TI em `dados\bronze`.
2. Dê dois cliques em `executar.bat`.
3. Confira `dados\ouro\para_revisar.csv`. Se houver notas, defina a categoria em `revisao\ajustes_manuais.csv` e rode o `executar.bat` de novo.
4. No Power BI, clique em **Atualizar**.

## Problemas comuns

| Problema | Solução |
|---|---|
| Erro de caminho ao atualizar | **Transformar dados → Editar parâmetros → Pasta**: cole o caminho da pasta `dados\ouro`, terminando em `\` |
| Imposto e penalidades zerados | Limpe a seleção do filtro de alíquota (volta para 28%) ou escolha um valor maior que zero |
| Nota em uma categoria errada | Corrija em `revisao\ajustes_manuais.csv` e rode o `executar.bat` |
| Fonte diferente do guia da marca | Instale a fonte Kumbh Sans e reabra o arquivo |
