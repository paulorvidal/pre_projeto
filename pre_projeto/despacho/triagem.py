PRIORIDADE_BASE = 3


def sugerir_prioridade(item):
    """Aplica as regras da simulação aos sinais relatados no registro."""
    if item.get("risco_imediato_a_vida") == "sim":
        return 10, "Risco imediato à vida no cenário"

    if item.get("necessidade_socorro_relatada") == "sim":
        return 10, "Necessidade de socorro relatada no cenário"

    if item.get("risco_de_agressao") == "sim":
        return 7, "Risco de agressão relatado no cenário"

    # Os cenários anteriores usavam só o indicador de situação em andamento.
    if "risco_de_agressao" not in item and item.get("situacao_em_andamento") == "sim":
        return 7, "Situação em andamento relatada no cenário"

    if item.get("historico_ocorrencias_anteriores") == "sim":
        return 5, "Ocorrências anteriores no cenário"

    if item.get("prioridade") == PRIORIDADE_BASE and all(item.get(campo) == "nao" for campo in (
        "risco_imediato_a_vida", "necessidade_socorro_relatada", "risco_de_agressao",
        "historico_ocorrencias_anteriores",
    )):
        return PRIORIDADE_BASE, "Sem sinais de risco ou de ocorrências anteriores no cenário"

    return None, "Nenhuma condição das regras experimentais foi acionada"
