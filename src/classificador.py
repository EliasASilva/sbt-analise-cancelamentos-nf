"""Classificador de motivos de cancelamento - v1 (regras).

Separa duas perguntas:
  - QUEM errou  -> Área responsável (vem do Cod Canc)
  - O QUE aconteceu -> Macro-categoria / Categoria (vem do texto do motivo)
"""
import re
import unicodedata
from pathlib import Path

# ---------------------------------------------------------------------------
# 1) Taxonomia: código -> (macro, categoria, definição)
# ---------------------------------------------------------------------------
TAXONOMIA = {
    "VAL-1": ("Valor", "Condição comercial alterada e não ajustada a tempo",
              "Desconto, tabela, C/S, compensação ou revaloração mudou e o sistema não foi ajustado antes da emissão."),
    "VAL-2": ("Valor", "Valor incorreto enviado ou lançado",
              "O valor enviado ao faturamento (planilha, PI, contrato, negociação, cachê) já estava errado."),
    "VAL-3": ("Valor", "Divergência de centavos/arredondamento",
              "Diferença mínima que o cliente não aceita."),
    "VAL-4": ("Valor", "Agenciamento apurado incorretamente",
              "Erro no cálculo ou na cobrança de agenciamento."),
    "VAL-5": ("Valor", "Não faturar - cobrança indevida ou deduzida da VL",
              "Não deveria ter sido faturado: será deduzido da venda líquida do executivo, cachê indevido, repasse, custo inexistente."),
    "IBP-1": ("Falha de Ibope", "Falha de Ibope",
              "Só quando o motivo diz falha de Ibope e o produto é de veiculação. Geração, cachê e licenciamento são prestação de serviço (não há veiculação); agenciamento vai para o recálculo."),
    "EXI-1": ("Exibição", "Veiculação diferente do vendido",
              "Foi ao ar, mas errado: material, produto ou programa diferente do vendido."),
    "EXI-2": ("Exibição", "Veiculação não realizada (sem falha de Ibope)",
              "Não foi ao ar ou foi abatido (falhas de checking/CKIC, falhas regionais, praça, falta de espaço, ação não feita), mas o motivo não cita falha de Ibope."),
    "SRV-1": ("Prestação de serviço", "Serviço não prestado",
              "Produto que é prestação de serviço, sem veiculação (geração/tráfego de material, cachê, licenciamento de marca), que não foi realizado: material não trafegado, artista não fez ou recusou a ação, serviço não entregue."),
    "DAD-1": ("Dados da nota", "Cliente/CNPJ incorreto",
              "Nota emitida para o cliente ou CNPJ errado, ou troca do pagador."),
    "DAD-2": ("Dados da nota", "Agência incorreta ou cliente x agência invertidos",
              "Agência errada, emitida contra a agência, aos cuidados errado."),
    "DAD-3": ("Dados da nota", "Empresa de faturamento/vendas incorreta",
              "Emitida pela empresa SBT errada (ex.: 053 x 054) ou negociação na empresa de vendas errada."),
    "DAD-4": ("Dados da nota", "Dados cadastrais incorretos",
              "Endereço, inscrição municipal ou outro dado de cadastro desatualizado."),
    "DAD-5": ("Dados da nota", "Natureza de serviço incorreta",
              "Emitida com a natureza de serviço (produto) errada, o que afeta imposto e núcleo de venda."),
    "DAD-6": ("Dados da nota", "Faltou informação na nota",
              "Faltou PI, PP, OC, período, campanha, CNPJ da agência etc. na descrição."),
    "DAD-7": ("Dados da nota", "Informação/descrição incorreta na nota",
              "Descrição, período, número de PI/PC ou boletim errados na nota."),
    "DAD-8": ("Dados da nota", "Informação ou emissão incorreta (sem detalhe)",
              "O motivo só diz que a informação enviada (ou não enviada) ou a emissão estava errada, sem dizer o quê. A área responsável indica quem errou."),
    "SIS-1": ("Sistema e fiscal", "Imposto/retenção incorreto",
              "Retenção ou alíquota de INSS, ISS, IR/IRRF errada ou ausente (inclui notas de teste de retenção)."),
    "SIS-2": ("Sistema e fiscal", "Erro ou instabilidade do sistema",
              "Caracteres, campos não preenchidos, razão social cortada, integração SCTV/Oracle, sistema instável."),
    "SIS-3": ("Sistema e fiscal", "Erro da prefeitura/portal ou numeração",
              "Rejeição da prefeitura/SEFAZ, portal fora, quebra de sequência numérica."),
    "SIS-4": ("Sistema e fiscal", "Sistema faturou negociação que não deveria",
              "Negociação mãe/filha, modelo 21, consumo de saldo não reconhecido pelo sistema."),
    "SIS-5": ("Sistema e fiscal", "Cancelamento interno - processo administrativo prefeitura",
              "Cancelamento interno por falta de documentação para processo administrativo na prefeitura."),
    "NEG-1": ("Negociação", "PI/contrato em negociação errada",
              "PI/mapa na negociação errada ou com modelo errado (APX, pacote, saldo, bonificação, modelo 21/62); exige transferência."),
    "PRA-1": ("Prazo e fluxo", "Emitida sem liberação/autorização interna",
              "Faturado antes da liberação do suporte/comercial, sem OS, ou contra aviso de não faturar."),
    "PRA-2": ("Prazo e fluxo", "Alteração no fluxo de emissão/vencimento",
              "Data de corte, janela, competência, vencimento ou documentação exigida pelo cliente."),
    "PRA-3": ("Prazo e fluxo", "Antecipação de faturamento não aceita",
              "Faturamento antecipado (financeiro, comercial ou cliente) que depois precisou ser desfeito."),
    "QTD-1": ("Quantidade de notas", "Agrupar/desmembrar notas",
              "Cliente exige outra divisão: uma nota por PI/AP/CNPJ, rateio, ou uma nota única."),
    "DUP-1": ("Duplicidade", "Duplicidade",
              "A mesma cobrança foi enviada ou emitida duas vezes."),
    "DEC-1": ("Decisão/Outros", "Campanha/projeto cancelado",
              "Cliente desistiu, programa cancelado ou mídia retirada."),
    "DEC-2": ("Decisão/Outros", "Solicitação superior/decisão interna",
              "Cancelamento por decisão da gerência/diretoria ou regra interna."),
    "DEC-3": ("Decisão/Outros", "Nota enviada/recebida incorretamente",
              "Nota foi para o e-mail errado ou o destinatário diz não ter recebido."),
    "REV": ("Revisar", "Motivo insuficiente para classificar",
            "Texto genérico demais. Revisar manualmente."),
}

# ---------------------------------------------------------------------------
# 2) Regras em ordem de prioridade (a primeira que casar vence)
# ---------------------------------------------------------------------------
REGRAS = [
    ("VAL-5", r"deduzid[oa] da (vl|venda liquida)|abatid[oa]s? da (vl|venda liquida)|sair da vl|sairia da venda liquida|retiradas da vl e nao"),
    ("DAD-5", r"natureza de servico"),
    ("DAD-8", r"emitid[oa] incorretamente|emissao incorreta|informado os dados incorretos|equivoco no envio da documentacao|remissao da nota fiscal de forma erronea|informacoes nao foram repassadas"),
    ("PRA-2", r"fluxo de em"),
        ("DEC-2", r"solicitacao superior"),
    ("SIS-5", r"processo administrativo"),
    ("SIS-2", r"reforma tributaria"),
    ("SIS-1", r"reten|aliquota|imposto|\biss\b|inss|irrf|\bir\b|tributos"),
    ("SIS-2", r"caracter|intermediario|razao social (esta |consta como |saiu |na nota saiu )?incomplet|social do cliente esta incomplet"
           r"|razao social incompleta|campo d[eo] refer|mensagens legais|cortou as informa|sctv|dynamics|link do pdf"
           r"|carregamento das informa|erro na geracao do documento|instabilidade sistemica|processamento da nota fiscal"
           r"|parametriza|nfcom"),
    ("SIS-3", r"120 horas|prefeitura|portal de notas|\bgdf\b|numeracao|\bsequencia|recibo|ambiente nacional|sefaz|\bdps\b|municipio"),
    ("SIS-4", r"negociacao filha (esta|e) vinculada|associado a uma negociacao filha|emitindo nota fiscal mesmo quando"
           r"|consumindo de negociacao antiga|nao estao conectando"),
    ("IBP-1", r"ibope|ckic|checking|falhas? (regionais|apos)|falha total|baixaram horario|nao foi exibid|nao foi entregue"
           r"|nao quis fazer|entrega de impressao|exibicoes nao foram realizadas|^falha de$"),
    ("EXI-1", r"exibido so no|erro de exibicao|veiculado errado|veiculou o material incorreto|troca de produtos|nao ficou pronto|foi exibido no ratinho"),
    ("DUP-1", r"duplicid.*(envi|autoriza|carta|informado duas|solicit)|(envi|autoriza|carta|informado duas).*duplicid"),
    ("DUP-1", r"duplicid|duplicad|emissora .* emitiu|apresentador emitiu"),
    ("VAL-2", r"cach.*(valor|invertid|r\$)|valor.*cach"),
    ("VAL-5", r"cach"),
    ("VAL-4", r"agenciamento"),
    ("VAL-5", r"repasse|material indevidamente|nao teve custo|nao deveria ser gerado valor"),
    ("VAL-3", r"centavo|arredond|(?<![\d.,])0,01\b"),
    ("QTD-1", r"desmembr|rateio|individual por pi|uma nf por pi|por cliente/ap|nao e possivel seguir com apenas uma nota"
           r"|em apenas uma nf|um boleto para cada"),
    ("QTD-1", r"agrupad|unica nota|apenas 1 nota"),
    ("DEC-3", r"e-mail incorreto|enderecos de e-mail|nao ter recebido"),
    ("DAD-6", r"faltou|faltando|falta de envio de informa|sem o numero|nao enviou o numero|nao nos foi encaminhado o numero"
           r"|incompletas|precisa do periodo"),
    ("DAD-2", r"agencia x agencia|contra (a )?agencia|aos cuidados d|agencia (incorreta|errada)|cliente x agencia"
           r"|cliente no lugar da agencia|cliente foi no lugar|antiga agencia|agencia e cliente errado|troca de agencia"
           r"|invertido com o codigo da agencia"),
    ("DAD-3", r"empresa de (faturamento|vendas?)|pela empresa 053|faturada pela empresa"),
    ("DAD-1", r"cnpj|cliente (errado|incorreto)|codigo do cliente|cliente correto|secretaria"),
    ("DAD-4", r"endereco|inscricao municipal|cadastro"),
    ("DAD-7", r"descricao|natureza de servico|numero de pc|boletim|periodo incorreto|numero correto do pi|divergencias nas informa"),
    ("PRA-2", r"celic|compliance|os da prefeitura|cadastro no portal"),
    ("NEG-1", r"negociacao (errada|incorreta|correta|de consumo|paga|filha)|\bapx\b|apex|pacote|consum|transfer|bonific"
           r"|modelo 21|modelo 62|\bdeal\b|\bmma\b|option-in|tipo de midia|aberta (de forma )?incorret|duas negociacoes|2 negociacoes"),
    ("PRA-3", r"antecipa"),
    ("PRA-2", r"data de corte|janela|competencia|antes do termino|fora do prazo|fora da data|prazo acordado|ate o dia \d+"
           r"|data de emissao 20|vencimento|fechamento fiscal|antes do periodo|data retroativa|antes da (acao|os)"
           r"|antes do fechamento da comprova|mes corrente|mesmo mes|data fiscal|dia 20"),
    ("PRA-1", r"sem (a |o )?(libera|autoriza|ok|os\b)|antes da libera|nao deveria ser (faturad|emitid|reemitid)|nao foi sinalizad"
           r"|nao seguir com a emiss|aguardar libera|faturad[oa] indevidamente|emitidas? indevidamente|antes do prazo estabelecido"
           r"|liberei o faturamento sem|enquanto aguard"),
    ("DEC-1", r"projeto foi declinado|programa foi cancelado|retirar tudo|cancelamento da midia"),
    ("VAL-1", r"desconto|tabela|revalor|compensa|c/s|\bcs\b|valoracao|ajuste (nao|em)|ajustes nao|nao (foi )?ajust|nao realiz"
           r"|executivo|reducao do valor|valor diminuiu|condicao comercial|condicoes da negociacao|alteracao no valor"),
    ("VAL-2", r"planilha|valor|faturad[oa] (com )?(o )?valor|digit|ajustad[oa] (errad|incorret)|diferenca de r\$|pelo bruto|pelo liquido|nao .?batem|over de|maior que|menor que"),
]
REGRAS = [(c, re.compile(p)) for c, p in REGRAS]



# Textos que, sozinhos, não dizem o que aconteceu
GENERICOS = {"cliente"}


def sem_acento(t: str) -> str:
    t = unicodedata.normalize("NFKD", t)
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


# Casos lidos um a um em que a regra automática erraria (trecho do texto -> código).
# Ficam fora do código porque citam trechos reais de motivos (clientes, pessoas, números):
#   revisao/regras_locais.csv          -> regras reais (não vai para o GitHub)
#   revisao/regras_locais_exemplo.csv  -> versão anonimizada, usada com a base de exemplo
def _carregar_regras_locais() -> dict:
    pasta = Path(__file__).resolve().parent.parent / "revisao"
    for nome in ("regras_locais.csv", "regras_locais_exemplo.csv"):
        arq = pasta / nome
        if arq.exists():
            regras, usuarios = {}, []
            for linha in arq.read_text(encoding="utf-8-sig").splitlines()[1:]:
                if not linha.strip() or linha.startswith("#") or ";" not in linha:
                    continue
                trecho, cod = linha.rsplit(";", 1)
                if cod.strip().upper() == "USUARIO":      # login que assina o motivo (ex.: ANALISTA)
                    usuarios.append(re.escape(trecho.strip()))
                else:
                    regras[sem_acento(trecho.strip())] = cod.strip()
            return regras, usuarios
    return {}, []


AJUSTES_MANUAIS, USUARIOS = _carregar_regras_locais()
_RX_ASSINATURA = re.compile(r"\s-\s*(?:SOLIC\.|SOL\.|SOLICITADO POR|APROV" + "".join("|" + u for u in USUARIOS) + ")",
                            flags=re.I)


def motivo_resumido(texto) -> str:
    """Tira 'MOT.', solicitante, aprovador, datas e assinatura; sobra o motivo."""
    if not isinstance(texto, str):
        return ""
    s = texto.strip()
    s = re.sub(r"^\s*MOT(IVO)?\.?\s*[:\-]?\s*", "", s, flags=re.I)
    s = _RX_ASSINATURA.split(s)[0]
    s = re.sub(r"\s+", " ", s).strip(" .-")
    return s


# Falha de Ibope só quando o motivo diz "falha de Ibope" (falha do/no Ibope, falhas de Ibope...)
RX_FALHA_IBOPE = re.compile(r"falhas?\s+(de\s+|do\s+|no\s+|da\s+)?ibope")


def classificar(texto) -> str:
    """Recebe o texto da Obs. Canc e devolve o código da categoria."""
    m = sem_acento(motivo_resumido(texto))
    pode_ibope = bool(RX_FALHA_IBOPE.search(sem_acento(str(texto or "")).lower()))
    for trecho, cod in AJUSTES_MANUAIS.items():
        if trecho in m:
            if cod == "IBP-1" and not pode_ibope:
                outro = classificar_sem_ibope(m)
                return outro if outro in ("PRA-3", "EXI-1") else "EXI-2"
            return cod
    if not m or m.strip(" .") in GENERICOS or re.fullmatch(r"(solicitacao de cancelamento.*|pi\.? ?n[o°º ].*)", m):
        return "REV"
    pode_ibope = pode_ibope or m.strip(" .-") == "falha de"   # texto cortado: "FALHA DE"
    for cod, rx in REGRAS:
        if rx.search(m):
            if cod == "IBP-1" and not pode_ibope:
                outro = classificar_sem_ibope(m)
                return outro if outro in ("PRA-3", "EXI-1") else "EXI-2"
            return cod
    return "IBP-1" if pode_ibope else "REV"


def classificar_sem_ibope(m) -> str:
    for cod, rx in REGRAS:
        if cod != "IBP-1" and rx.search(m):
            return cod
    return "REV"


# ---------------------------------------------------------------------------
# 3) Área responsável a partir do Cod Canc
# ---------------------------------------------------------------------------
AREA = {
    **dict.fromkeys(["ESS", "ESA", "ESD", "ESR", "ESJ", "ESP", "ESB"], "Suporte de Vendas"),
    **dict.fromkeys(["ECS", "ECR", "ECD", "ECA", "ECP", "ECJ", "EMR"], "Comercial"),
    **dict.fromkeys(["EOP", "EOD"], "OPEC"),
    "ESI": "Sistema", "EFA": "Faturamento", "EAG": "Agência", "ECL": "Cliente",
    "EDP": "Prefeitura", "IBP": "Falha Ibope", "SFI": "Gerência Financeira",
    "SLP": "Solicitação Superior", "ECC": "Controle de Clientes", "ECH": "Checking",
    "ECO": "Contas a Receber", "EAL": "Licenciamento", "EMS": "Emissoras",
    "EPC": "Programação", "ERS": "Solutions",
}
REGIONAL = {"SP": "SP", "RJ": "RJ", "DF": "DF", "POA": "POA", "RP": "RP", "JA": "Jaú", "JAU": "Jaú", "BL": "Belém"}


def area_responsavel(cod) -> str:
    cod = (cod or "").strip() if isinstance(cod, str) else ""
    return AREA.get(cod, "Falha Ibope" if cod == "" else "Outros")


def regional(descr) -> str:
    if not isinstance(descr, str):
        return ""
    m = re.search(r"-\s*([A-Z]+)\s*$", descr.strip())
    return REGIONAL.get(m.group(1), "") if m else ""


# ---------------------------------------------------------------------------
# 4) Regra por produto (Natureza): Falha de Ibope só vale para produto de veiculação.
#    Se a falha afetou outro produto, a nota foi cancelada para recalcular esse produto.
# ---------------------------------------------------------------------------
NAO_VEICULACAO = ("GERA", "ANTCFA", "AGEN", "CACH", "LICENC")
PRESTACAO_SERVICO = ("GERA", "CACH", "LICENC")   # serviço sem veiculação: se falhou, o serviço não foi prestado


def classificar_linha(texto, natureza, cod_canc=None) -> str:
    cod = classificar(texto)
    if cod == "IBP-1" and area_responsavel(cod_canc) == "Faturamento":
        # Faturamento não tem como originar uma falha de Ibope: se o motivo fala em Ibope e o código
        # de cancelamento é do Faturamento, houve erro de lançamento de quem cancelou -> revisar.
        return "REV"
    nat = (natureza or "").strip().upper() if isinstance(natureza, str) else ""
    if cod in ("IBP-1", "EXI-2") and nat.startswith(NAO_VEICULACAO):
        if nat.startswith("AGEN"):
            return "VAL-4"                       # agenciamento recalculado por causa da falha
        if nat.startswith(PRESTACAO_SERVICO):
            return "SRV-1"                       # geração, cachê, licenciamento: serviço não prestado
        return "VAL-5"
    return cod
