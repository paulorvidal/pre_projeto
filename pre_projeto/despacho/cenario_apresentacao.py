"""Prepara o cenário fictício único exibido no painel de apresentação."""

import json
from itertools import cycle, islice
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile

from .base_ocorrencias import PerfilBase


# Rodada de entrada, célula, prioridade inicial e, quando presente, sinal fictício de triagem.
CHAMADOS = (
    (0, (4, 5), 5, None),
    (0, (9, 4), 5, "situacao_em_andamento"),
    (1, (3, 7), 3, None),
    (2, (10, 5), 6, None),
    (6, (5, 7), 4, "necessidade_socorro_relatada"),
    (6, (10, 3), 5, None),
    (7, (6, 5), 2, None),
    (8, (12, 5), 5, "situacao_em_andamento"),
    (12, (4, 8), 3, None),
    (12, (13, 5), 6, "necessidade_socorro_relatada"),
    (13, (6, 8), 5, "situacao_em_andamento"),
    (14, (14, 7), 4, None),
    (18, (3, 5), 5, None),
    (18, (12, 7), 6, None),
    (19, (5, 3), 6, "necessidade_socorro_relatada"),
    (20, (10, 7), 3, None),
    (24, (3, 2), 5, "situacao_em_andamento"),
    (24, (9, 8), 5, None),
    (25, (6, 2), 2, None),
    (26, (12, 9), 5, "situacao_em_andamento"),
)
TOTAL_CHAMADOS = len(CHAMADOS)


def descricoes_do_perfil(perfil: PerfilBase) -> list[tuple[str, str]]:
    """Reserva uma vaga por categoria e distribui as demais conforme a frequência."""
    categorias = perfil.categorias[:4]
    registros = sum(categoria.registros for categoria in categorias)
    vagas = TOTAL_CHAMADOS - len(categorias)
    proporcoes = [divmod(categoria.registros * vagas, registros) for categoria in categorias]
    quantidades = [1 + cota for cota, _ in proporcoes]
    restantes = TOTAL_CHAMADOS - sum(quantidades)
    ordem = sorted(range(len(categorias)), key=lambda indice: -proporcoes[indice][1])
    for indice in ordem[:restantes]:
        quantidades[indice] += 1

    descricoes = [
        (categoria.crime, categoria.local or "local não informado na base")
        for categoria, quantidade in zip(categorias, quantidades)
        for _ in range(quantidade)
    ]
    Random(21).shuffle(descricoes)
    return descricoes


def gerar_cenario_apresentacao(destino: Path, perfil: PerfilBase | None = None) -> Path:
    """Salva os vinte chamados do painel sem copiar registros individuais da base."""
    original = Path(__file__).with_name("dados_simulados.json")
    modelo = json.loads(original.read_text(encoding="utf-8-sig"))
    if perfil and perfil.categorias:
        descricoes = descricoes_do_perfil(perfil)
    else:
        categorias = [(item["crime"], item["local"]) for item in modelo["ocorrencias"]]
        descricoes = list(islice(cycle(categorias), TOTAL_CHAMADOS))

    ocorrencias = []
    for numero, (plano, descricao) in enumerate(zip(CHAMADOS, descricoes, strict=True), 1):
        rodada, posicao, prioridade, sinal = plano
        crime, local = descricao
        chamado = {
            "id_ocorrencia": f"OC{numero:03d}",
            "crime": crime,
            "violencia_domestica": True,
            "local": local,
            "posicao": posicao,
            "prioridade": prioridade,
            "instante_chamado": rodada,
            "status": "pendente",
        }
        if sinal:
            chamado[sinal] = "sim"
        ocorrencias.append(chamado)

    dados = {"equipes": modelo["equipes"], "ocorrencias": ocorrencias}
    if perfil and perfil.categorias:
        dados["referencia_base"] = {
            "arquivo": perfil.arquivo.name,
            "registros_lidos": perfil.registros,
            "campos_utilizados": ["crime", "local"],
            "criterio": "Até quatro tipos mais frequentes, com vagas distribuídas conforme a frequência.",
        }

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = NamedTemporaryFile(mode="w", encoding="utf-8", dir=destino.parent, delete=False)
    caminho_temporario = Path(temporario.name)
    try:
        with temporario as saida:
            json.dump(dados, saida, ensure_ascii=False, indent=2)
            saida.write("\n")
        caminho_temporario.replace(destino)
    finally:
        caminho_temporario.unlink(missing_ok=True)
    return destino
