import json
from dataclasses import dataclass
from pathlib import Path

from .triagem import sugerir_prioridade


MAPA = "Mapa"
CANAL = "Despacho"
LARGURA, ALTURA = 16, 10
# A divisória central tem passagens nas linhas 2 e 8.
PAREDES = (
    {(7, y) for y in range(ALTURA) if y not in (2, 8)}
    | {(x, 4) for x in range(1, 6) if x != 3}
    | {(x, 6) for x in range(9, 15) if x != 12}
    | {(11, y) for y in range(2, 5)}
)


@dataclass(frozen=True)
class MapaCenario:
    largura: int
    altura: int
    paredes: frozenset[tuple[int, int]]

    def como_json(self):
        return {"largura": self.largura, "altura": self.altura, "paredes": sorted(self.paredes)}


MAPA_PADRAO = MapaCenario(LARGURA, ALTURA, frozenset(PAREDES))


@dataclass(frozen=True)
class DadosEquipe:
    id: str
    nome: str
    especialidade: str
    integrantes: int
    base: tuple[int, int]


@dataclass
class Chamado:
    id: str
    crime: str
    violencia_domestica: bool
    local: str
    destino: tuple[int, int]
    prioridade: int
    entrada: int
    equipe: str | None = None
    despacho: int | None = None
    chegada: int | None = None
    passos: int | None = None
    prioridade_informada: int | None = None
    prioridade_sugerida: int | None = None
    origem_prioridade: str = "informada"
    motivo_prioridade: str = "Prioridade cadastrada no cenário"

    @property
    def urgente(self):
        return self.prioridade >= 7

    @property
    def nivel(self):
        if self.prioridade == 10:
            return "Crítica"
        if self.urgente:
            return "Alta"
        if self.prioridade >= 4:
            return "Moderada"
        return "Baixa"

    @property
    def status(self):
        if self.chegada is not None:
            return "atendido"
        if self.equipe is not None:
            return "em_deslocamento"
        return "pendente"


def posicao_livre(valores, identificador, mapa=MAPA_PADRAO):
    if isinstance(valores, (tuple, list)) and len(valores) == 2 and all(type(valor) is int for valor in valores):
        x, y = valores
        if 0 <= x < mapa.largura and 0 <= y < mapa.altura and (x, y) not in mapa.paredes:
            return x, y
    raise ValueError(f"{identificador}: posição fora da grade ou em uma parede.")


def mapa_dos_dados(dados):
    if "mapa" not in dados:
        return MAPA_PADRAO
    mapa = dados["mapa"]
    if not isinstance(mapa, dict):
        raise ValueError("Informe o tamanho e as paredes da grade.")
    largura, altura = mapa["largura"], mapa["altura"]
    if any(type(tamanho) is not int or tamanho < 1 for tamanho in (largura, altura)):
        raise ValueError("A largura e a altura da grade devem ser inteiros positivos.")
    grade_vazia = MapaCenario(largura, altura, frozenset())
    lista_paredes = mapa["paredes"]
    if not isinstance(lista_paredes, (list, tuple)):
        raise ValueError("Informe as paredes como uma lista de posições da grade.")
    paredes = frozenset(posicao_livre(parede, "Parede", grade_vazia) for parede in lista_paredes)
    if len(paredes) != len(lista_paredes):
        raise ValueError("As posições das paredes devem ser distintas.")
    return MapaCenario(largura, altura, paredes)


def carregar_cenario(arquivo=None, *, usar_triagem=False, incluir_mapa=False):
    if arquivo is None:
        arquivo = Path(__file__).with_name("dados_simulados.json")

    dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    mapa = mapa_dos_dados(dados)
    equipes = [
        DadosEquipe(
            item["id_equipe"], item["nome"], item["especialidade"],
            item["integrantes"], posicao_livre(item["posicao_base"], item["id_equipe"], mapa),
        )
        for item in dados["equipes"]
    ]
    if not equipes or len({equipe.id for equipe in equipes}) != len(equipes):
        raise ValueError("Cadastre equipes com identificadores únicos.")

    chamados = []
    for item in dados["ocorrencias"]:
        id_chamado = item["id_ocorrencia"]
        entrada = item["instante_chamado"]
        informada = item.get("prioridade")
        if informada is not None and (type(informada) is not int or not 1 <= informada <= 10):
            raise ValueError(f"{id_chamado}: prioridade deve ser um inteiro de 1 a 10.")

        sugerida = None
        origem = "informada"
        motivo = "Prioridade cadastrada no cenário"
        if usar_triagem:
            sugerida, motivo = sugerir_prioridade(item)
            if sugerida is None:
                origem = "informada_revisao"
                motivo += ". Revisar dados de entrada"
            else:
                origem = "regra_experimental"

        prioridade = informada if sugerida is None else sugerida
        if prioridade is None:
            raise ValueError(f"{id_chamado}: informe uma prioridade de 1 a 10 para executar o cenário.")
        if type(entrada) is not int or entrada < 0 or item["status"] != "pendente":
            raise ValueError(f"{id_chamado}: informe uma rodada inicial válida e status pendente.")
        chamados.append(Chamado(
            id_chamado, item["crime"], item["violencia_domestica"], item["local"],
            posicao_livre(item["posicao"], id_chamado, mapa), prioridade, entrada,
            prioridade_informada=informada, prioridade_sugerida=sugerida,
            origem_prioridade=origem, motivo_prioridade=motivo,
        ))

    if len({chamado.id for chamado in chamados}) != len(chamados):
        raise ValueError("Cada ocorrência precisa ter um identificador único.")
    if incluir_mapa:
        return equipes, chamados, mapa
    return equipes, chamados
