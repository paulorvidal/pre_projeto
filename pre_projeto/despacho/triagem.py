def sugerir_prioridade(item):
    """Aplica as regras da simulação aos sinais relatados no registro."""
    if item.get("necessidade_socorro_relatada") == "sim":
        return 10, "Necessidade de socorro relatada no cenário"

    if item.get("situacao_em_andamento") == "sim":
        return 7, "Situação em andamento relatada no cenário"

    return None, "Nenhuma condição das regras experimentais foi acionada"
