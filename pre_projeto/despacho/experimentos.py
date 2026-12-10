import csv
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic

from .cenario import Chamado, DadosEquipe
from .visualizacao import Quadro


@dataclass(frozen=True)
class Configuracao:
    chave: str
    titulo: str
    cenario: Path
    fifo: bool = False
    somente_livres: bool = False
    triagem: bool = False


@dataclass(frozen=True)
class Linha:
    chamado: str
    prioridade: int
    nivel: str
    equipe: str
    entrada: int
    despacho: int
    chegada: int
    espera: int
    resposta: int
    passos: int
    prioridade_informada: int | None
    prioridade_sugerida: int | None
    origem_prioridade: str
    motivo_prioridade: str


@dataclass(frozen=True)
class Resultado:
    configuracao: Configuracao
    csv: Path
    linhas: tuple[Linha, ...]
    quadros: tuple[Quadro, ...]
    equipes: tuple[DadosEquipe, ...]


class FalhaExperimento(RuntimeError):
    pass


def exportar_historico(arquivo, quadros, equipes):
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    dados = {
        "quadros": [asdict(quadro) for quadro in quadros],
        "equipes": [asdict(equipe) for equipe in equipes],
    }
    with arquivo.open("w", encoding="utf-8") as saida:
        json.dump(dados, saida, ensure_ascii=False)


def carregar_historico(arquivo):
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    equipes = tuple(DadosEquipe(**{**equipe, "base": tuple(equipe["base"])}) for equipe in dados["equipes"])
    quadros = tuple(
        Quadro(
            rodada=quadro["rodada"],
            equipes={nome: tuple(posicao) for nome, posicao in quadro["equipes"].items()},
            fila=tuple(quadro["fila"]),
            chamados=[Chamado(**{**chamado, "destino": tuple(chamado["destino"])}) for chamado in quadro["chamados"]],
            decisoes=tuple(quadro["decisoes"]),
        )
        for quadro in dados["quadros"]
    )
    return quadros, equipes


def carregar_linhas(arquivo):
    with arquivo.open(encoding="utf-8-sig", newline="") as entrada:
        return tuple(
            Linha(
                chamado=linha["chamado"], prioridade=int(linha["prioridade"]), nivel=linha["nivel"],
                equipe=linha["equipe"], entrada=int(linha["entrada"]), despacho=int(linha["despacho"]),
                chegada=int(linha["chegada"]), espera=int(linha["espera"]), resposta=int(linha["resposta"]),
                passos=int(linha["passos"]),
                prioridade_informada=int(linha["prioridade_informada"]) if linha["prioridade_informada"] else None,
                prioridade_sugerida=int(linha["prioridade_sugerida"]) if linha["prioridade_sugerida"] else None,
                origem_prioridade=linha["origem_prioridade"], motivo_prioridade=linha["motivo_prioridade"],
            )
            for linha in csv.DictReader(entrada, delimiter=";")
        )


def executar_processo(comando, titulo, cancelar, tempo_limite):
    if cancelar is not None and cancelar.is_set():
        raise FalhaExperimento("Execução cancelada.")

    limite = monotonic() + tempo_limite
    with subprocess.Popen(
        comando, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as processo:
        try:
            while True:
                if cancelar is not None and cancelar.is_set():
                    raise FalhaExperimento("Execução cancelada.")
                restante = limite - monotonic()
                if restante <= 0:
                    raise FalhaExperimento(f"{titulo} excedeu {tempo_limite:g} segundos de execução.")
                try:
                    saida, erros = processo.communicate(timeout=min(restante, 0.25))
                except subprocess.TimeoutExpired:
                    continue
                break
        finally:
            if processo.poll() is None:
                processo.kill()
                processo.communicate()

    if processo.returncode != 0:
        mensagem = erros.strip() or next((linha for linha in saida.splitlines() if "ERRO" in linha), "")
        if not mensagem:
            mensagem = f"O simulador saiu com código {processo.returncode}."
        raise FalhaExperimento(f"{titulo}. {mensagem[-350:]}")


def executar(configuracao, pasta_saida, *, cancelar: Event | None = None, tempo_limite=90, progresso=None):
    """Executa uma simulação isolada e devolve seus dados para o painel e o replay."""
    if cancelar is not None and cancelar.is_set():
        raise FalhaExperimento("Execução cancelada.")

    pasta_saida = Path(pasta_saida).resolve()
    pasta_saida.mkdir(parents=True, exist_ok=True)
    simulador = Path(__file__).resolve().parents[1] / "prototipo_terminal.py"
    arquivo_csv = pasta_saida / f"{configuracao.chave}.csv"
    arquivo_historico = arquivo_csv.with_suffix(".json")

    with TemporaryDirectory(dir=pasta_saida, prefix="simulacao_") as pasta:
        csv_provisorio = Path(pasta) / "resultados.csv"
        historico_provisorio = Path(pasta) / "historico.json"
        comando = [
            sys.executable, "-B", "-X", "utf8", str(simulador),
            "--cenario", str(configuracao.cenario), "--saida", str(csv_provisorio),
            "--historico", str(historico_provisorio),
        ]
        if configuracao.fifo:
            comando.append("--fifo")
        if configuracao.somente_livres:
            comando.append("--somente-livres")
        if configuracao.triagem:
            comando.append("--triagem")
        if progresso is not None:
            comando.extend(("--progresso", str(progresso)))

        executar_processo(comando, configuracao.titulo, cancelar, tempo_limite)
        linhas = carregar_linhas(csv_provisorio)
        quadros, equipes = carregar_historico(historico_provisorio)
        if not quadros:
            raise FalhaExperimento(f"{configuracao.titulo} terminou sem rodadas para reproduzir.")

        historico_provisorio.replace(arquivo_historico)
        csv_provisorio.replace(arquivo_csv)

    return Resultado(configuracao, arquivo_csv, linhas, quadros, equipes)
