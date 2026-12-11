"""Organiza o histórico da simulação para a auditoria por rodada."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .cenario import Chamado
    from .experimentos import Linha, Resultado
    from .visualizacao import Quadro


@dataclass(frozen=True)
class PropostaAuditada:
    equipe: str
    espera: int | None
    trajeto: int | None
    total: int


@dataclass(frozen=True)
class DecisaoAuditada:
    chamado: str
    equipe: str
    acao: str
    motivo: str
    propostas: tuple[PropostaAuditada, ...]


@dataclass(frozen=True)
class PassoAuditado:
    equipe: str
    chamado: str | None
    origem: tuple[int, int]
    destino: tuple[int, int]


@dataclass(frozen=True)
class RodadaAuditada:
    numero: int
    entradas: tuple[str, ...]
    passos: tuple[PassoAuditado, ...]
    chegadas: tuple[str, ...]
    decisoes: tuple[DecisaoAuditada, ...]
    fila: tuple[str, ...]


@dataclass(frozen=True)
class ResumoDespacho:
    exemplo: tuple[int, DecisaoAuditada] | None
    chamados_com_espera: int
    exemplo_urgente: tuple[int, DecisaoAuditada] | None


def nome_equipe(nome: str, equipes: set[str]) -> str:
    base, _, indice = nome.rpartition("_")
    if nome not in equipes and base and indice.isdecimal():
        return base
    return nome


def passos_da_rodada(anterior: Quadro | None, quadro: Quadro, equipes: set[str]) -> tuple[PassoAuditado, ...]:
    if anterior is None or quadro.rodada != anterior.rodada + 1:
        return ()

    chamados_em_rota = {
        nome_equipe(chamado.equipe, equipes): chamado.id
        for chamado in anterior.chamados
        if chamado.equipe is not None and chamado.chegada is None
    }
    posicoes_anteriores = {nome_equipe(equipe, equipes): posicao for equipe, posicao in anterior.equipes.items()}
    passos = []
    for nome, destino in sorted(quadro.equipes.items()):
        equipe = nome_equipe(nome, equipes)
        origem = posicoes_anteriores.get(equipe)
        if origem is not None and origem != destino:
            passos.append(PassoAuditado(equipe, chamados_em_rota.get(equipe), origem, destino))
    return tuple(passos)


def motivo_despacho(chamado: Chamado | None, somente_livres: bool, propostas: tuple[PropostaAuditada, ...],
                    equipe: str) -> str:
    if chamado is not None and chamado.urgente:
        return f"Prioridade {chamado.nivel.lower()}. Foi escolhida a equipe livre com o menor trajeto."
    if somente_livres:
        return "A regra de despacho imediato escolhe a equipe livre com o menor trajeto."

    escolhida = next((proposta for proposta in propostas if proposta.equipe == equipe), None)
    if escolhida is None or any(outra.total < escolhida.total for outra in propostas):
        return "O despachante enviou a equipe disponível registrada no histórico."
    empatadas = [outra for outra in propostas if outra.equipe != equipe and outra.total == escolhida.total]
    if empatadas and all(outra.espera is not None for outra in empatadas):
        criterio = "menor identificação da equipe" if any(outra.espera == 0 for outra in empatadas) else "disponibilidade imediata"
        return f"As previsões empataram. O desempate considerou {criterio}."
    return "A equipe livre apresentou a menor previsão de chegada."


def montar_propostas(tempos: list[tuple[str, int]], ocupacoes: dict[str, int] | None, equipes: set[str],
                    *, equipe_livre: str | None = None) -> tuple[PropostaAuditada, ...]:
    propostas = []
    for nome, total in tempos:
        equipe = nome_equipe(nome, equipes)
        espera = 0 if equipe == equipe_livre else None
        if espera is None and ocupacoes is not None and equipe in equipes:
            espera = ocupacoes.get(equipe, 0)
        if espera is not None and espera > total:
            espera = None
        propostas.append(PropostaAuditada(equipe, espera, None if espera is None else total - espera, total))
    return tuple(propostas)


def interpretar_decisao(texto: str, chamados: dict[str, Chamado], somente_livres: bool,
                       ocupacoes: dict[str, int] | None, equipes: set[str]) -> DecisaoAuditada:
    titulo, *partes = texto.split(" · ")
    chamado, separador, nome = titulo.partition(" para ")
    if separador and chamado and nome:
        equipe = nome_equipe(nome, equipes)
        tempos = []
        for parte in partes:
            nome_proposta, _, tempo = parte.rpartition(" ")
            if nome_proposta and tempo.isdecimal():
                tempos.append((nome_proposta, int(tempo)))
        propostas = montar_propostas(tempos, ocupacoes, equipes, equipe_livre=equipe)
        motivo = motivo_despacho(chamados.get(chamado), somente_livres, propostas, equipe)
        return DecisaoAuditada(chamado, equipe, "despachar", motivo, propostas)

    chamado, separador, nome = titulo.partition(" aguarda ")
    if separador and chamado and nome:
        equipe = nome_equipe(nome, equipes)
        previsao = next((parte.removeprefix("previsão ") for parte in partes if parte.startswith("previsão ")), "")
        total, _, total_livre = previsao.partition(" contra ")
        tempos = [(equipe, int(total))] if total.isdecimal() else []
        alternativa = None
        if total_livre.isdecimal():
            livres = sorted(equipes - ocupacoes.keys() - {equipe}) if ocupacoes is not None else []
            alternativa = livres[0] if len(livres) == 1 else "Equipe livre"
            tempos.append((alternativa, int(total_livre)))
        propostas = montar_propostas(tempos, ocupacoes, equipes, equipe_livre=alternativa)
        motivo = "O chamado permaneceu na fila para uma nova consulta."
        if alternativa:
            motivo = f"Esperar {equipe} tinha uma previsão de chegada menor que despachar a equipe livre."
        return DecisaoAuditada(chamado, equipe, "aguardar", motivo, propostas)

    return DecisaoAuditada("", "", "registro", texto, ())


def decisoes_da_rodada(quadro: Quadro, linhas: dict[str, Linha], somente_livres: bool,
                      equipes: set[str], ocupacao_conhecida: bool) -> tuple[DecisaoAuditada, ...]:
    chamados = {chamado.id: chamado for chamado in quadro.chamados}
    ocupacoes = None
    if ocupacao_conhecida:
        ocupacoes = {
            nome_equipe(linha.equipe, equipes): linha.chegada - quadro.rodada
            for linha in linhas.values()
            if linha.despacho < quadro.rodada < linha.chegada
        }

    decisoes = []
    for texto in quadro.decisoes:
        decisao = interpretar_decisao(texto, chamados, somente_livres, ocupacoes, equipes)
        decisoes.append(decisao)
        if decisao.acao == "registro":
            ocupacoes = None
        elif decisao.acao == "despachar" and ocupacoes is not None:
            linha = linhas.get(decisao.chamado)
            if (linha is None or linha.despacho != quadro.rodada
                    or nome_equipe(linha.equipe, equipes) != decisao.equipe or linha.chegada < quadro.rodada):
                ocupacoes = None
            elif linha.chegada > quadro.rodada:
                ocupacoes[decisao.equipe] = linha.chegada - quadro.rodada
    return tuple(decisoes)


def montar_auditoria(resultado: Resultado) -> tuple[RodadaAuditada, ...]:
    """Deriva os passos e recompõe propostas a partir dos quadros e horários salvos."""
    equipes = {equipe.id for equipe in resultado.equipes}
    linhas = {linha.chamado: linha for linha in resultado.linhas}
    ocupacao_conhecida = bool(linhas) and all(
        chamado.id in linhas for quadro in resultado.quadros for chamado in quadro.chamados
    )
    rodadas = []
    anterior = None
    for quadro in resultado.quadros:
        decisoes = decisoes_da_rodada(quadro, linhas, resultado.configuracao.somente_livres, equipes, ocupacao_conhecida)
        rodadas.append(RodadaAuditada(
            numero=quadro.rodada,
            entradas=tuple(chamado.id for chamado in quadro.chamados if chamado.entrada == quadro.rodada),
            passos=passos_da_rodada(anterior, quadro, equipes),
            chegadas=tuple(chamado.id for chamado in quadro.chamados if chamado.chegada == quadro.rodada),
            decisoes=decisoes,
            fila=quadro.fila,
        ))
        anterior = quadro
    return tuple(rodadas)


def resumir_despacho(resultado: Resultado) -> ResumoDespacho:
    linhas = {linha.chamado: linha for linha in resultado.linhas}
    esperas = set()
    exemplo_espera = primeiro_envio = exemplo_urgente = None
    for rodada in montar_auditoria(resultado):
        for decisao in rodada.decisoes:
            escolhida = next((p for p in decisao.propostas if p.equipe == decisao.equipe), None)
            linha = linhas.get(decisao.chamado)
            if escolhida is None or linha is None:
                continue
            exemplo = (rodada.numero, decisao)
            if decisao.acao == "aguardar" and any(p.espera == 0 and p.equipe != decisao.equipe for p in decisao.propostas):
                esperas.add(decisao.chamado)
                exemplo_espera = exemplo_espera or exemplo
            elif decisao.acao == "despachar":
                primeiro_envio = primeiro_envio or exemplo
                if exemplo_urgente is None and linha.prioridade >= 7 and any(
                    p.espera is not None and p.espera > 0 and p.total < escolhida.total for p in decisao.propostas
                ):
                    exemplo_urgente = exemplo

    return ResumoDespacho(exemplo_espera or exemplo_urgente or primeiro_envio, len(esperas), exemplo_urgente)
