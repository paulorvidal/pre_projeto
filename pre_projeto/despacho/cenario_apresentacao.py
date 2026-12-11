"""Prepara o cenário fictício único exibido no painel de apresentação."""

import json
from itertools import cycle, islice
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile

from .base_ocorrencias import PerfilBase
from .cenario import ALTURA, LARGURA, PAREDES, MapaCenario
from .triagem import PRIORIDADE_BASE


TOTAL_CHAMADOS = 20
TOTAL_PAREDES = len(PAREDES)
MAX_CHAMADOS = 60
MIN_LARGURA, MAX_LARGURA = 4, 24
MIN_ALTURA, MAX_ALTURA = 4, 16

SINAIS = (
    (),
    ("historico_ocorrencias_anteriores",),
    ("situacao_em_andamento", "risco_de_agressao"),
    ("risco_imediato_a_vida",),
    ("situacao_em_andamento",),
    ("necessidade_socorro_relatada",),
    (),
    ("historico_ocorrencias_anteriores",),
    (),
    ("situacao_em_andamento", "risco_de_agressao"),
    (),
    (),
)
_CAMPOS_TRIAGEM = tuple(dict.fromkeys(campo for sinais in SINAIS for campo in sinais))


def descricoes_do_perfil(perfil: PerfilBase, quantidade=TOTAL_CHAMADOS, *, sorteio=None) -> list[tuple[str, str]]:
    """Reserva uma vaga por categoria e distribui as demais conforme a frequência."""
    categorias = perfil.categorias[:min(4, quantidade)]
    registros = sum(categoria.registros for categoria in categorias)
    vagas = quantidade - len(categorias)
    proporcoes = [divmod(categoria.registros * vagas, registros) for categoria in categorias]
    quantidades = [1 + cota for cota, _ in proporcoes]
    restantes = quantidade - sum(quantidades)
    ordem = sorted(range(len(categorias)), key=lambda indice: -proporcoes[indice][1])
    for indice in ordem[:restantes]:
        quantidades[indice] += 1

    descricoes = [
        (categoria.crime, categoria.local or "local não informado na base")
        for categoria, quantidade in zip(categorias, quantidades)
        for _ in range(quantidade)
    ]
    (sorteio if sorteio is not None else Random(21)).shuffle(descricoes)
    return descricoes


def celulas_vizinhas(celula):
    x, y = celula
    return (x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)


def livres_conectadas(livres):
    origem = next(iter(livres))
    fronteira = [origem]
    visitadas = {origem}
    while fronteira:
        for vizinha in celulas_vizinhas(fronteira.pop()):
            if vizinha in livres and vizinha not in visitadas:
                visitadas.add(vizinha)
                fronteira.append(vizinha)
    return len(visitadas) == len(livres)


def trechos_por_quadrante(largura, altura, sorteio):
    quadrantes = []
    for colunas in (range(1, largura // 2), range(largura // 2, largura - 1)):
        for linhas in (range(1, altura // 2), range(altura // 2, altura - 1)):
            trechos = []
            for x in colunas:
                for y in linhas:
                    for dx, dy in ((1, 0), (0, 1)):
                        for tamanho in (2, 3):
                            if x + dx * (tamanho - 1) in colunas and y + dy * (tamanho - 1) in linhas:
                                trechos.append(tuple((x + dx * i, y + dy * i) for i in range(tamanho)))
            sorteio.shuffle(trechos)
            quadrantes.append(trechos)
    sorteio.shuffle(quadrantes)
    return quadrantes


def gerar_mapa(largura, altura, quantidade_paredes, sorteio):
    """Espalha trechos de parede e mantém as células livres conectadas."""
    livres = {(x, y) for x in range(largura) for y in range(altura)}
    paredes = set()
    quadrantes = trechos_por_quadrante(largura, altura, sorteio) if quantidade_paredes >= 2 else ()
    while quantidade_paredes - len(paredes) >= 2 and any(quadrantes):
        for trechos in quadrantes:
            while trechos and quantidade_paredes - len(paredes) >= 2:
                trecho = trechos.pop()
                if len(trecho) > quantidade_paredes - len(paredes) or paredes.intersection(trecho):
                    continue
                if any(paredes.intersection(celulas_vizinhas(celula)) for celula in trecho):
                    continue
                restantes = livres.difference(trecho)
                if livres_conectadas(restantes):
                    livres = restantes
                    paredes.update(trecho)
                    break

    # Complete a contagem com células avulsas quando faltar espaço para novos trechos.
    while len(paredes) < quantidade_paredes:
        candidatas = sorted(livres)
        sorteio.shuffle(candidatas)
        candidatas.sort(key=lambda p: p[0] in (0, largura - 1) or p[1] in (0, altura - 1))
        for celula in candidatas:
            restantes = livres - {celula}
            if livres_conectadas(restantes):
                livres = restantes
                paredes.add(celula)
                if len(paredes) == quantidade_paredes:
                    break
    return MapaCenario(largura, altura, frozenset(paredes)), sorted(livres)


def validar_parametros(quantidade_chamados, largura, altura, quantidade_paredes):
    for nome, valor, minimo, maximo in (
        ("Chamados", quantidade_chamados, 1, MAX_CHAMADOS),
        ("Colunas", largura, MIN_LARGURA, MAX_LARGURA),
        ("Linhas", altura, MIN_ALTURA, MAX_ALTURA),
    ):
        if type(valor) is not int or not minimo <= valor <= maximo:
            raise ValueError(f"Informe de {minimo} a {maximo} no campo {nome.lower()}.")
    maximo_paredes = largura * altura - 2
    if type(quantidade_paredes) is not int or not 0 <= quantidade_paredes <= maximo_paredes:
        raise ValueError(f"Essa grade comporta de 0 a {maximo_paredes} paredes.")


def gerar_cenario_apresentacao(
    destino: Path, perfil: PerfilBase | None = None, *, quantidade_chamados=TOTAL_CHAMADOS,
    largura=LARGURA, altura=ALTURA, quantidade_paredes=TOTAL_PAREDES, semente=None,
) -> Path:
    """Salva um cenário reproduzível sem copiar registros individuais da base."""
    validar_parametros(quantidade_chamados, largura, altura, quantidade_paredes)

    if semente is None:
        semente = Random().getrandbits(32)
    sorteio = Random(semente)
    mapa, livres = gerar_mapa(largura, altura, quantidade_paredes, sorteio)
    sorteio.shuffle(livres)

    original = Path(__file__).with_name("dados_simulados.json")
    modelo = json.loads(original.read_text(encoding="utf-8-sig"))
    equipes = modelo["equipes"]
    bases = sorted(livres[:len(equipes)], reverse=True)
    for equipe, base in zip(equipes, bases, strict=True):
        equipe["posicao_base"] = base

    if perfil and perfil.categorias:
        descricoes = descricoes_do_perfil(perfil, quantidade_chamados, sorteio=sorteio)
    else:
        categorias = [(item["crime"], item["local"]) for item in modelo["ocorrencias"]]
        descricoes = list(islice(cycle(categorias), quantidade_chamados))
        sorteio.shuffle(descricoes)

    destinos = cycle(livres[len(equipes):] or livres)
    sinais = list(islice(cycle(SINAIS), quantidade_chamados))
    sorteio.shuffle(sinais)

    ocorrencias = []
    for indice, ((crime, local), sinais_chamado) in enumerate(zip(descricoes, sinais, strict=True)):
        grupo, intervalo = divmod(indice, 3)
        chamado = {
            "id_ocorrencia": f"OC{indice + 1:03d}",
            "crime": crime,
            "violencia_domestica": True,
            "local": local,
            "posicao": next(destinos),
            "prioridade": PRIORIDADE_BASE,
            "instante_chamado": grupo * 4 + (intervalo == 2),
            "status": "pendente",
        }
        chamado.update({campo: "sim" if campo in sinais_chamado else "nao" for campo in _CAMPOS_TRIAGEM})
        ocorrencias.append(chamado)

    dados = {"mapa": mapa.como_json(), "semente": semente, "equipes": equipes, "ocorrencias": ocorrencias}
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
