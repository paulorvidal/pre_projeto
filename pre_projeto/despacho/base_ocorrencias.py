"""Lê categorias agregadas de uma base e dá contexto a chamados fictícios."""

import csv
import gzip
import json
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event


CRIMES = {
    "ameaca": "Ameaça",
    "lesao corporal": "Lesão corporal",
    "descumprimento mpu": "Descumprimento de medida protetiva",
    "violencia domestica": "Violência doméstica",
    "perseguicao": "Perseguição",
    "violencia psicologica": "Violência psicológica",
    "estupro": "Estupro",
    "outros crimes": "Outros crimes",
    "vias de fato": "Vias de fato",
    "homicidio": "Homicídio",
    "feminicidio": "Feminicídio",
    "importunacao sexual": "Importunação sexual",
    "injuria calunia difamacao": "Injúria, calúnia ou difamação",
}

# Só são reaproveitados rótulos de local reconhecidos como tipos de lugar.
LOCAIS = {
    "casa": "casa",
    "residencia": "casa",
    "domicilio": "casa",
    "residencia rural": "residência rural",
    "apartamento": "apartamento",
    "edificio residencial": "edifício residencial",
    "via publica": "via pública",
    "via de acesso publica": "via pública",
    "via de acesso particular/privada": "via de acesso particular",
    "comercio": "estabelecimento comercial",
    "outros - estabelecimentos comerciais / servicos": "estabelecimento comercial",
    "loja diversa": "estabelecimento comercial",
    "mercearia / sacolao / supermercado": "estabelecimento comercial",
    "bar / lanchonete / restaurante / similar": "bar, lanchonete ou restaurante",
    "ambiente web": "ambiente virtual",
    "sitio": "sítio, fazenda ou chácara",
    "fazenda": "sítio, fazenda ou chácara",
    "chacara": "sítio, fazenda ou chácara",
    "casa/sitio em condominio fechado": "condomínio residencial",
    "jardim / parque / praca": "parque ou praça",
    "hospital/santa casa": "hospital",
    "escola": "escola",
    "outro local": "outro tipo de local",
}
SEM_CATEGORIA = {"", "ignorado", "desconhecido", "nao informado", "sem informacao", "n/a", "null"}


@dataclass(frozen=True)
class CategoriaBase:
    crime: str
    registros: int
    local: str | None


@dataclass(frozen=True)
class PerfilBase:
    arquivo: Path
    registros: int
    colunas: tuple[str, ...]
    categorias: tuple[CategoriaBase, ...]


@lru_cache(maxsize=256)
def normalizar(valor: str) -> str:
    decomposicao = unicodedata.normalize("NFKD", valor)
    sem_acentos = "".join(letra for letra in decomposicao if not unicodedata.combining(letra))
    return " ".join(sem_acentos.casefold().replace("_", " ").split())


def ler_base(arquivo: Path, *, cancelar: Event | None = None) -> PerfilBase:
    """Conta os tipos registrados e seus locais sem guardar as linhas da base."""
    if cancelar is not None and cancelar.is_set():
        raise RuntimeError("Leitura da base cancelada.")

    arquivo = Path(arquivo).resolve()
    abrir = gzip.open if arquivo.suffix.lower() == ".gz" else open
    crimes = Counter()
    locais_por_crime = defaultdict(Counter)
    rotulos = {}
    registros = 0

    with abrir(arquivo, "rt", encoding="utf-8-sig", newline="") as entrada:
        leitor = csv.reader(entrada, strict=True)
        try:
            colunas = tuple(coluna.strip() for coluna in next(leitor, ()))
            chaves = tuple(coluna.casefold() for coluna in colunas)
            if chaves.count("crime") != 1 or chaves.count("local") != 1:
                raise ValueError("A base precisa ter uma coluna crime e uma coluna local.")
            coluna_crime, coluna_local = chaves.index("crime"), chaves.index("local")

            for linha in leitor:
                if cancelar is not None and cancelar.is_set():
                    raise RuntimeError("Leitura da base cancelada.")
                if not linha:
                    continue
                if len(linha) != len(colunas):
                    raise ValueError(f"Quantidade de colunas inesperada na linha {leitor.line_num}.")

                registros += 1
                classe = normalizar(linha[coluna_crime])
                if classe in SEM_CATEGORIA:
                    continue
                crimes[classe] += 1
                if classe not in rotulos:
                    rotulo_original = " ".join(linha[coluna_crime].replace("_", " ").split())
                    rotulos[classe] = CRIMES.get(classe, rotulo_original.capitalize())
                local = LOCAIS.get(normalizar(linha[coluna_local]))
                if local is not None:
                    locais_por_crime[classe][local] += 1
        except csv.Error as erro:
            raise ValueError(f"CSV inválido na linha {leitor.line_num}: {erro}") from erro
        except EOFError as erro:
            raise ValueError("O arquivo compactado terminou antes do fim.") from erro

    if not crimes:
        raise ValueError("A base não contém registros com tipo de ocorrência preenchido.")

    categorias = []
    for classe in sorted(crimes, key=lambda classe: (-crimes[classe], classe)):
        locais = locais_por_crime[classe]
        mais_comum = min(locais, key=lambda local: (-locais[local], local), default=None)
        categorias.append(CategoriaBase(rotulos[classe], crimes[classe], mais_comum))
    return PerfilBase(arquivo, registros, colunas, tuple(categorias))


def gerar_cenario_base(perfil: PerfilBase, molde: Path, destino: Path) -> Path:
    """Copia o cenário e preenche tipo e local com categorias agregadas."""
    dados = json.loads(Path(molde).read_text(encoding="utf-8-sig"))
    for chamado, categoria in zip(dados["ocorrencias"], perfil.categorias):
        chamado["crime"] = categoria.crime
        chamado["local"] = categoria.local or "local não informado na base"

    dados["referencia_base"] = {
        "arquivo": perfil.arquivo.name,
        "registros_lidos": perfil.registros,
        "campos_utilizados": ["crime", "local"],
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
