"""Gera o dashboard offline com os resultados da simulação."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from html import escape
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING

from .dados_auditoria import nome_equipe, resumir_despacho

if TYPE_CHECKING:
    from .base_ocorrencias import PerfilBase
    from .dados_auditoria import DecisaoAuditada
    from .experimentos import Linha, Resultado


@dataclass(frozen=True)
class ComparacaoDashboard:
    titulo: str
    contexto: str
    rotulo_a: str
    rotulo_b: str
    a: Resultado
    b: Resultado
    destaque: str
    explicacao: str


ESTILO = """
:root {
    color-scheme: light;
    --tinta: #142637;
    --secundaria: #466078;
    --linha: #d9e3ed;
    --superficie: #fff;
    --fundo: #eef3f8;
    --a: #526879;
    --b: #1769aa;
    --foco: #075b9b;
}
* { box-sizing: border-box; }
body {
    background: var(--fundo); color: var(--tinta); margin: 0;
    font: 1rem/1.5 system-ui, -apple-system, 'Segoe UI', sans-serif;
}
main { max-width: 64rem; margin: auto; padding: 2.5rem 1rem 3rem; }
h1, h2, p { margin: 0; }
h1 { font-size: clamp(2rem, 5vw, 3.25rem); line-height: 1.08; }
h2 { font-size: 1.45rem; line-height: 1.2; }
header > p { color: var(--secundaria); margin: .7rem 0 1.6rem; }
.resumos { display: grid; gap: .85rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); }
.resumo, .comparacao { background: var(--superficie); border: 1px solid var(--linha); border-radius: .9rem; }
.resumo { padding: 1.2rem; display: flex; align-items: flex-start; flex-direction: column; }
.resumo h2 { font-size: 1rem; }
.resumo .destaque { font-weight: 700; font-size: 1.25rem; margin: .65rem 0 .35rem; }
.resumo .explicacao { color: var(--secundaria); margin-bottom: .9rem; }
.resumo a { margin-top: auto; color: var(--foco); font-weight: 600; text-underline-offset: .2em; }
.termo {
    cursor: help; position: relative; text-decoration: underline dotted;
    text-underline-offset: .2em; border-radius: .15rem;
}
:focus-visible { outline: 2px solid var(--foco); outline-offset: 4px; }
.dica {
    position: absolute; z-index: 2; visibility: hidden; opacity: 0;
    top: calc(100% + .35rem); left: 0; width: min(15rem, 55vw); padding: .65rem .8rem;
    color: white; background: var(--tinta); border-radius: .5rem; box-shadow: 0 .3rem 1rem #14263729;
    font-size: .9rem; font-weight: normal; text-align: left; text-decoration: none;
}
.termo:hover > .dica, .termo:focus > .dica { opacity: 1; visibility: visible; }
.comparacao { margin-top: 1rem; padding: clamp(.7rem, 3vw, 1.4rem); scroll-margin-top: 1rem; }
.comparacao h2 + p { color: var(--secundaria); margin: .35rem 0 .9rem; }
.grupo-resultados { margin-top: 1.7rem; }
.grupo-resultados > h2 + p { color: var(--secundaria); margin: .35rem 0 .8rem; }
.quadro-tabela { overflow-x: auto; }
.matriz { min-width: 40rem; table-layout: auto; }
.matriz th[scope="row"] { font-weight: 600; }
.matriz .numero { text-align: center; font-variant-numeric: tabular-nums; }
.matriz th:nth-child(3) .dica { left: auto; right: 0; }
.base { margin-bottom: 1rem; }
.base table { margin-bottom: .9rem; }
.base .legenda { color: var(--secundaria); margin-top: .65rem; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; }
th, td { text-align: left; border-bottom: 1px solid var(--linha); vertical-align: middle; padding: .65rem .5rem; overflow-wrap: anywhere; }
thead th { background: #f2f6fa; font-size: .9rem; }
thead th:first-child, thead th:last-child { width: 22%; }
thead th:last-child .dica { left: auto; right: 0; }
.matriz thead th { width: auto; }
tbody th { font-size: .92rem; }
tbody th small { display: block; color: var(--secundaria); font-weight: normal; }
tr:last-child > * { border-bottom: none; }
.serie { display: inline-block; margin-right: .28rem; width: .65rem; height: .65rem; border-radius: .17rem; }
.serie-a { background: var(--a); }
.serie-b { background: var(--b); }
.medida { display: flex; gap: .45rem; align-items: center; }
.medida strong { min-width: 1.5em; font-variant-numeric: tabular-nums; }
.trilho { flex: 1; height: .62rem; background: #e7edf4; border-radius: .2rem; }
.barra { display: block; height: 100%; border-radius: .2rem; }
.diferenca { font-size: .88rem; }
.reduziu { color: #155c42; }
.aumentou { color: #873123; }
.igual { color: var(--secundaria); }
.vazio { color: var(--secundaria); text-align: center; }
.somente-leitor {
    position: absolute; overflow: hidden; clip-path: inset(50%); width: 1px; height: 1px; white-space: nowrap;
}
footer { color: var(--secundaria); font-size: .9rem; margin-top: 1.25rem; }
@media (max-width: 34rem) {
    th, td { padding: .45rem .25rem; }
    tbody th small { font-size: .75rem; }
    .medida { flex-direction: column; align-items: stretch; gap: .24rem; }
    .trilho { flex: none; }
    .diferenca { font-size: .79rem; }
}
@media print {
    :root { --fundo: #fff; }
    body { print-color-adjust: exact; -webkit-print-color-adjust: exact; }
    main { padding: 0; }
    .comparacao, .resumo { break-inside: avoid; }
    .resumo a, .dica { display: none; }
    .termo { text-decoration: none; }
    .matriz { min-width: 0; }
}
"""


def termo(rotulo: str, ajuda: str, identificador: str) -> str:
    return (
        f'<span class="termo" tabindex="0" aria-describedby="{identificador}">{escape(rotulo)}'
        f'<span class="dica" id="{identificador}" role="tooltip">{escape(ajuda)}</span></span>'
    )


def descrever_diferenca(a: int | None, b: int | None) -> tuple[str, str]:
    if a is None or b is None:
        return "igual", "Sem comparação"
    if a == b:
        return "igual", "Sem mudança"
    diferenca = abs(b - a)
    unidade = "rodada" if diferenca == 1 else "rodadas"
    if b < a:
        return "reduziu", f"{diferenca} {unidade} a menos"
    return "aumentou", f"{diferenca} {unidade} a mais"


def desenhar_barra(tempo: float | None, maior: float, serie: str) -> str:
    if tempo is None:
        return "—"
    largura = tempo * 100 / maior
    unidade = "rodada" if tempo == 1 else "rodadas"
    return (
        f'<div class="medida"><strong>{formatar_numero(tempo)}<span class="somente-leitor"> {unidade}</span></strong>'
        f'<span class="trilho" aria-hidden="true"><span class="barra serie-{serie}" '
        f'style="width:{largura:.2f}%"></span></span></div>'
    )


def desenhar_tabela(comparacao: ComparacaoDashboard, numero: int) -> str:
    a = {linha.chamado: linha.resposta for linha in comparacao.a.linhas}
    b = {linha.chamado: linha.resposta for linha in comparacao.b.linhas}
    maior = max(1, max((*a.values(), *b.values()), default=0))
    tipos = {}
    for resultado in (comparacao.a, comparacao.b):
        if resultado.quadros:
            tipos.update((chamado.id, chamado.crime) for chamado in resultado.quadros[-1].chamados)

    linhas = []
    for chamado in sorted(a.keys() | b.keys()):
        tempo_a, tempo_b = a.get(chamado), b.get(chamado)
        classe, diferenca = descrever_diferenca(tempo_a, tempo_b)
        tipo = f"<small>{escape(tipos[chamado])}</small>" if chamado in tipos else ""
        linhas.append(f"""<tr>
    <th scope="row">{escape(chamado)}{tipo}</th>
    <td>{desenhar_barra(tempo_a, maior, 'a')}</td>
    <td>{desenhar_barra(tempo_b, maior, 'b')}</td>
    <td class="diferenca {classe}">{diferenca}</td>
  </tr>""")
    corpo = "\n".join(linhas) or '<tr><td class="vazio" colspan="4">Nenhum chamado registrado.</td></tr>'
    cabecalho_chamado = termo("Chamado", "Identificador de uma ocorrência fictícia no mapa.", f"chamado-{numero}")
    cabecalho_diferenca = termo(
        "Diferença", "Quanto o tempo da segunda condição mudou em relação à primeira.", f"diferenca-{numero}",
    )
    return f"""<table aria-labelledby="titulo-{numero}">
  <thead><tr>
    <th scope="col">{cabecalho_chamado}</th>
    <th scope="col"><span class="serie serie-a" aria-hidden="true"></span>{escape(comparacao.rotulo_a)}</th>
    <th scope="col"><span class="serie serie-b" aria-hidden="true"></span>{escape(comparacao.rotulo_b)}</th>
    <th scope="col">{cabecalho_diferenca}</th>
  </tr></thead>
  <tbody>{corpo}</tbody>
</table>"""


def desenhar_matriz(execucoes: Iterable[Resultado]) -> str:
    execucoes = [resultado for resultado in execucoes if not resultado.configuracao.triagem]
    if not execucoes:
        return ""

    chamados = sorted({linha.chamado for resultado in execucoes for linha in resultado.linhas})
    nomes_cenarios = {"dados_simulados": "Original", "cenario_simultaneo": "Chegadas simultâneas"}
    cabecalhos = "".join(f'<th scope="col" class="numero">{escape(chamado)}</th>' for chamado in chamados)
    linhas = []
    for resultado in execucoes:
        configuracao = resultado.configuracao
        cenario = nomes_cenarios.get(configuracao.cenario.stem, configuracao.cenario.stem)
        fila = "Ordem de chegada" if configuracao.fifo else "Por prioridade"
        equipe = "Somente livres" if configuracao.somente_livres else "Pode aguardar"
        tempos = {linha.chamado: linha.resposta for linha in resultado.linhas}
        medidas = "".join(f'<td class="numero">{tempos.get(chamado, "—")}</td>' for chamado in chamados)
        linhas.append(f'<tr><th scope="row">{escape(cenario)}</th><td>{fila}</td><td>{equipe}</td>{medidas}</tr>')

    corpo = "\n".join(linhas)
    fila = termo("Fila", "Ordem em que os chamados pendentes são considerados pelo despachante.", "matriz-fila")
    equipe = termo(
        "Equipe", "O despachante pode aguardar uma equipe ocupada com melhor previsão de chegada, conforme a urgência do chamado.",
        "matriz-equipe",
    )
    return f"""<section class="comparacao" id="avaliacao" aria-labelledby="titulo-avaliacao">
  <h2 id="titulo-avaliacao">Avaliação do despacho · {len(execucoes)} execuções</h2>
  <p>Em cada cenário foram testadas duas ordens de fila e duas regras de escolha da equipe. Cada linha é uma execução completa. Os valores mostram o tempo de resposta por chamado, em rodadas.</p>
  <div class="quadro-tabela" role="region" aria-label="Tempos de resposta de cada execução" tabindex="0">
    <table class="matriz" aria-labelledby="titulo-avaliacao">
      <thead><tr><th scope="col">Cenário</th><th scope="col">{fila}</th><th scope="col">{equipe}</th>{cabecalhos}</tr></thead>
      <tbody>{corpo}</tbody>
    </table>
  </div>
</section>"""


def desenhar_base(perfil_base: PerfilBase | None) -> str:
    contexto = (
        "A análise do arquivo permite usar categorias observadas de tipo e local em um cenário fictício separado. "
        "Como a prioridade atribuída e os tempos de despacho e chegada estão ausentes do CSV, a prioridade inicial "
        "vem do cadastro fictício ou da regra de triagem. O simulador calcula os tempos."
    )
    if perfil_base is None:
        return f"""<section class="comparacao base" aria-labelledby="titulo-base">
  <h2 id="titulo-base">Como a base de ocorrências entra no trabalho</h2>
  <p>Os cenários deste relatório usam cadastros fictícios. Use <strong>Base de ocorrências</strong> no aplicativo para carregar o CSV.</p>
  <p class="legenda">{contexto}</p>
</section>"""

    arquivo = escape(perfil_base.arquivo.name)
    registros = f"{perfil_base.registros:,}".replace(",", ".")
    linhas = []
    for categoria in perfil_base.categorias[:4]:
        local = escape(categoria.local or "Desconhecido")
        total = f"{categoria.registros:,}".replace(",", ".")
        linhas.append(f"<tr><th scope=\"row\">{escape(categoria.crime)}</th><td>{total}</td><td>{local}</td></tr>")
    corpo = "\n".join(linhas)
    return f"""<section class="comparacao base" aria-labelledby="titulo-base">
  <h2 id="titulo-base">Como a base de ocorrências entra no trabalho</h2>
  <p>Foram lidos <strong>{registros} registros</strong> em {arquivo}. Os campos <code>crime</code> e <code>local</code> fornecem as categorias do cenário baseado no CSV.</p>
  <table aria-labelledby="titulo-base">
    <thead><tr><th scope="col">Tipo</th><th scope="col">Registros</th><th scope="col">Local mais comum no tipo</th></tr></thead>
    <tbody>{corpo}</tbody>
  </table>
  <p class="legenda">{contexto}</p>
</section>"""


def gerar_dashboard(
    caminho: Path,
    comparacoes: Iterable[ComparacaoDashboard],
    *,
    execucoes: Iterable[Resultado] = (),
    perfil_base: PerfilBase | None = None,
) -> Path:
    """Grava um relatório HTML autônomo e devolve seu caminho absoluto."""
    resumos = []
    graficos = []
    triagem = []
    for numero, comparacao in enumerate(comparacoes, start=1):
        titulo = escape(comparacao.titulo)
        resumos.append(f"""<article class="resumo">
  <h2>{titulo}</h2>
  <p class="destaque">{escape(comparacao.destaque)}</p>
  <p class="explicacao">{escape(comparacao.explicacao)}</p>
  <a href="#comparacao-{numero}">Ver tempos por chamado<span class="somente-leitor"> de {titulo}</span></a>
</article>""")
        grupo = triagem if comparacao.a.configuracao.triagem or comparacao.b.configuracao.triagem else graficos
        grupo.append(f"""<section class="comparacao" id="comparacao-{numero}" aria-labelledby="titulo-{numero}">
  <h2 id="titulo-{numero}">{titulo}</h2>
  <p>{escape(comparacao.contexto)}</p>
  {desenhar_tabela(comparacao, numero)}
</section>""")

    unidade = termo("rodadas", "Uma rodada é uma etapa do relógio da simulação.", "unidade")
    resumo_html = "\n".join(resumos) or '<p class="vazio">Execute uma comparação para gerar resultados.</p>'
    matriz_html = desenhar_matriz(execucoes)
    base_html = desenhar_base(perfil_base)
    graficos_html = "\n".join(graficos)
    triagem_html = ""
    if triagem:
        exemplos = "\n".join(triagem)
        triagem_html = f"""<section class="grupo-resultados" aria-labelledby="titulo-triagem">
  <h2 id="titulo-triagem">Demonstração de triagem</h2>
  <p>Este exemplo mostra como uma sugestão de prioridade altera a fila e os tempos de chegada no cenário fictício.</p>
  {exemplos}
</section>"""
    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Dashboard de despacho</title>
  <style>{ESTILO}</style>
</head>
<body>
<main>
  <header>
    <h1>Dashboard de despacho</h1>
    <p>O simulador testa como a ordem da fila e a escolha da equipe afetam o tempo de resposta. A medida vai do registro do chamado à chegada da equipe e é expressa em {unidade}.</p>
  </header>
  {matriz_html}
  {base_html}
  <div class="resumos">{resumo_html}</div>
  {graficos_html}
  {triagem_html}
  <footer>Resultados de cenários fictícios de simulação multiagente.</footer>
</main>
</body>
</html>
"""
    return gravar_html(caminho, html)


def gravar_html(caminho: Path, html: str) -> Path:
    caminho = Path(caminho).resolve()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=caminho.parent, delete=False) as arquivo:
            temporario = Path(arquivo.name)
            arquivo.write(html)
        temporario.replace(caminho)
    finally:
        if temporario is not None:
            temporario.unlink(missing_ok=True)
    return caminho


MARCADOR_DASHBOARD_EXECUCAO = 'id="resultados-com-linha-do-tempo"'

ESTILO_EXECUCAO = """
.execucao { max-width: 66rem; }
.execucao header { margin-bottom: 1.25rem; }
.execucao header > p { margin: .45rem 0 0; }
.execucao .comparacao { margin-top: 1rem; }
.execucao .comparacao p { color: var(--secundaria); }
.detalhes > summary { cursor: pointer; font-size: 1.08rem; font-weight: 650; }
.detalhes[open] > summary { margin-bottom: .85rem; }
.detalhes > p { margin-bottom: .8rem; }
.medias th, .medias td { text-align: center; }
.medias th:first-child { width: 20%; text-align: left; }
.medias th:nth-child(2) { width: 14%; }
.medias th:last-child { width: 15%; }
.medias .geral { background: #f7fafc; }
.medidas-gerais {
    display: flex; flex-wrap: wrap; gap: .55rem 2rem; padding: .8rem 0 0;
    margin: .5rem 0 0; border-top: 1px solid var(--linha);
}
.medidas-gerais > div { display: flex; flex-wrap: wrap; gap: 0 .7rem; }
.medidas-gerais dt { color: var(--secundaria); font-weight: 600; }
.medidas-gerais dd { margin: 0; }
.detalhe-chamados { min-width: 39rem; }
.detalhe-chamados th, .detalhe-chamados td { text-align: center; }
.detalhe-chamados thead th { width: auto; }
.detalhe-chamados th[scope="row"], .detalhe-chamados th:first-child[rowspan] { text-align: left; }
.detalhe-chamados thead tr:last-child th { font-size: .78rem; font-weight: 500; }
.detalhe-chamados tbody tr:nth-child(even) { background: #f8fafc; }
.numero { font-variant-numeric: tabular-nums; }
.propostas-equipes { margin: .85rem 0 .65rem; padding: .85rem 1rem; border: 1px solid var(--linha);
    border-radius: .65rem; background: #f7fafc; }
.propostas-equipes figcaption { margin-bottom: .65rem; }
.previsao-eixo, .previsao-opcao { display: flex; justify-content: space-between; gap: .25rem .8rem; flex-wrap: wrap; }
.previsao-eixo { font-size: .8rem; color: var(--secundaria); margin-bottom: .5rem; }
.previsao-linha + .previsao-linha { margin-top: .75rem; }
.previsao-escolhida { color: #155c42; font-size: .8rem; font-weight: 600; margin-left: .4rem; }
.previsao-trilho { display: flex; height: .8rem; margin: .32rem 0; background: #e3ebf2;
    border-radius: .25rem; overflow: hidden; }
.previsao-espera { background: #d7a043; }
.previsao-trajeto { background: var(--b); }
.previsao-total { background: var(--a); }
.previsao-conta { display: flex; flex-wrap: wrap; gap: .15rem .8rem; color: var(--secundaria); font-size: .88rem; }
.decisao p + p { margin-top: .45rem; }
.decisao-urgente { margin-top: .8rem; padding-top: .6rem; border-top: 1px solid var(--linha); }
.decisao-urgente summary { cursor: pointer; font-weight: 600; }
@media print {
    .detalhe-chamados { min-width: 0; }
    .execucao .comparacao { break-inside: auto; }
    .execucao tr { break-inside: avoid; }
}
"""


def formatar_numero(valor: float) -> str:
    return f"{valor:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def diferenca_execucao(delta: float) -> str:
    if not delta:
        return '<span class="igual">0</span>'
    classe, sinal = ("reduziu", "−") if delta < 0 else ("aumentou", "+")
    return f'<span class="{classe}">{sinal}{formatar_numero(abs(delta))}</span>'


def assinatura_chamados(resultado: Resultado) -> dict:
    if not resultado.quadros:
        return {}
    return {
        chamado.id: (chamado.destino, chamado.entrada, chamado.prioridade, chamado.crime, chamado.local)
        for chamado in resultado.quadros[-1].chamados
    }


def parear_resultados(resultado: Resultado, resultado_fifo: Resultado) -> list[tuple[Linha, Linha]]:
    prioridade, fifo = resultado.configuracao, resultado_fifo.configuracao
    if (
        prioridade.fifo or not fifo.fifo
        or prioridade.cenario != fifo.cenario
        or prioridade.triagem != fifo.triagem
        or prioridade.somente_livres != fifo.somente_livres
        or resultado.mapa != resultado_fifo.mapa
        or resultado.equipes != resultado_fifo.equipes
    ):
        raise ValueError("A comparação precisa das duas filas no mesmo cenário, com a mesma regra de despacho.")

    por_prioridade = {linha.chamado: linha for linha in resultado.linhas}
    por_fila = {linha.chamado: linha for linha in resultado_fifo.linhas}
    chamados = assinatura_chamados(resultado)
    if (
        not chamados or chamados != assinatura_chamados(resultado_fifo)
        or chamados.keys() != por_fila.keys() or chamados.keys() != por_prioridade.keys()
        or len(por_fila) != len(resultado_fifo.linhas) or len(por_prioridade) != len(resultado.linhas)
    ):
        raise ValueError("A comparação precisa dos mesmos chamados completos nas duas simulações.")

    pares = [(por_fila[chamado], por_prioridade[chamado]) for chamado in sorted(chamados)]
    for na_fila, com_prioridade in pares:
        _, entrada, nota, _, _ = chamados[na_fila.chamado]
        if (
            (na_fila.entrada, na_fila.prioridade) != (entrada, nota)
            or (com_prioridade.entrada, com_prioridade.prioridade) != (entrada, nota)
            or na_fila.nivel != com_prioridade.nivel
        ):
            raise ValueError(f"Confira a prioridade e a entrada de {na_fila.chamado} nas duas simulações.")
    return pares


def desenhar_medias(pares: list[tuple[Linha, Linha]]) -> str:
    grupos = [("Geral", pares)]
    niveis = dict.fromkeys(p[0].nivel for p in sorted(pares, key=lambda par: -par[0].prioridade))
    for nivel in niveis:
        grupos.append((nivel, [par for par in pares if par[0].nivel == nivel]))

    medias = [
        (
            nivel, len(grupo), mean(f.resposta for f, _ in grupo), mean(p.resposta for _, p in grupo),
            mean(p.resposta - f.resposta for f, p in grupo),
        )
        for nivel, grupo in grupos
    ]
    escala = max(1, max(max(fifo, prioridade) for _, _, fifo, prioridade, _ in medias))
    linhas = []
    for i, (nivel, n, fifo, prioridade, delta) in enumerate(medias):
        classe = ' class="geral"' if i == 0 else ""
        linhas.append(f"""<tr{classe}>
    <th scope="row">{escape(nivel)}</th><td class="numero">{n}</td>
    <td>{desenhar_barra(fifo, escala, 'a')}</td>
    <td>{desenhar_barra(prioridade, escala, 'b')}</td>
    <td class="numero">{diferenca_execucao(delta)}</td>
  </tr>""")

    corpo = "\n".join(linhas)
    return f"""<section class="comparacao" aria-labelledby="titulo-medias">
  <h2 id="titulo-medias">Como a ordenação por prioridade, em comparação com a ordem de chegada,
    influencia o tempo de resposta às ocorrências de diferentes níveis de prioridade?</h2>
  <p>Resposta média em rodadas, da entrada à chegada. Na coluna Diferença, um valor abaixo de zero indica que a
    prioridade reduziu o tempo em relação ao FIFO.</p>
  <table class="medias" aria-labelledby="titulo-medias">
    <thead><tr>
      <th scope="col">Nível</th><th scope="col">Chamados</th>
      <th scope="col"><span class="serie serie-a" aria-hidden="true"></span>FIFO</th>
      <th scope="col"><span class="serie serie-b" aria-hidden="true"></span>Prioridade</th>
      <th scope="col">Diferença</th>
    </tr></thead>
    <tbody>{corpo}</tbody>
  </table>
</section>"""


def desenhar_chamados_pareados(pares: list[tuple[Linha, Linha]]) -> str:
    linhas = []
    for fifo, prioridade in pares:
        linhas.append(f"""<tr>
    <th scope="row">{escape(fifo.chamado)}</th><td>{escape(fifo.nivel)}</td>
    <td class="numero">{fifo.resposta}</td><td class="numero">{prioridade.resposta}</td>
    <td class="numero">{diferenca_execucao(prioridade.resposta - fifo.resposta)}</td>
    <td class="numero">{fifo.espera}</td><td class="numero">{prioridade.espera}</td>
    <td class="numero">{fifo.passos}</td><td class="numero">{prioridade.passos}</td>
  </tr>""")
    corpo = "\n".join(linhas)
    espera_fifo = formatar_numero(mean(f.espera for f, _ in pares))
    espera_prioridade = formatar_numero(mean(p.espera for _, p in pares))
    passos_fifo = formatar_numero(mean(f.passos for f, _ in pares))
    passos_prioridade = formatar_numero(mean(p.passos for _, p in pares))
    return f"""<details class="comparacao detalhes">
  <summary id="titulo-chamados">Chamados e demais métricas</summary>
  <p>A espera vai do registro ao despacho, em rodadas. Os passos contam as células percorridas pela equipe.</p>
  <div class="quadro-tabela" role="region" aria-label="Comparação por chamado" tabindex="0">
    <table class="detalhe-chamados" aria-labelledby="titulo-chamados">
      <colgroup span="1"></colgroup><colgroup span="1"></colgroup>
      <colgroup span="3"></colgroup><colgroup span="2"></colgroup><colgroup span="2"></colgroup>
      <thead>
        <tr><th rowspan="2" scope="col">Chamado</th><th rowspan="2" scope="col">Nível</th>
          <th colspan="3" scope="colgroup">Resposta</th><th colspan="2" scope="colgroup">Espera</th>
          <th colspan="2" scope="colgroup">Passos</th></tr>
        <tr><th scope="col">FIFO</th><th scope="col">Prioridade</th><th scope="col">Diferença</th>
          <th scope="col">FIFO</th><th scope="col">Prioridade</th>
          <th scope="col">FIFO</th><th scope="col">Prioridade</th></tr>
      </thead>
      <tbody>{corpo}</tbody>
    </table>
  </div>
  <dl class="medidas-gerais">
    <div><dt>Espera média</dt><dd>FIFO <strong>{espera_fifo}</strong> · Prioridade <strong>{espera_prioridade}</strong> rodadas</dd></div>
    <div><dt>Passos por chamado</dt><dd>FIFO <strong>{passos_fifo}</strong> · Prioridade <strong>{passos_prioridade}</strong> em média</dd></div>
  </dl>
</details>"""


def formatar_rodadas(quantidade: int) -> str:
    return f"{quantidade} {'rodada' if quantidade == 1 else 'rodadas'}"


def desenhar_exemplo_decisao(rodada: int, decisao: DecisaoAuditada, linha: Linha, equipes: set[str]) -> str:
    maior_previsao = max(p.total for p in decisao.propostas)
    escala = max(1, maior_previsao)
    propostas = []
    for proposta in decisao.propostas:
        equipe = escape(proposta.equipe)
        escolhida = proposta.equipe == decisao.equipe
        escolha = '<span class="previsao-escolhida">Escolha do despachante</span>' if escolhida else ""
        rotulo = equipe
        if proposta.espera is not None and proposta.trajeto is not None:
            rotulo = f"Esperar {equipe}" if proposta.espera else f"Enviar {equipe} agora"
            faixa = (
                f'<span class="previsao-espera" style="width:{100 * proposta.espera / escala:.2f}%"></span>'
                f'<span class="previsao-trajeto" style="width:{100 * proposta.trajeto / escala:.2f}%"></span>'
            )
            disponibilidade = "Livre agora"
            if proposta.espera:
                disponibilidade = (
                    '<span class="serie previsao-espera" aria-hidden="true"></span>'
                    f"{formatar_rodadas(proposta.espera)} até ficar livre"
                )
            conta = (
                f"<span>{disponibilidade}</span>"
                '<span><span class="serie previsao-trajeto" aria-hidden="true"></span>'
                f"{formatar_rodadas(proposta.trajeto)} de trajeto</span>"
            )
        else:
            faixa = f'<span class="previsao-total" style="width:{100 * proposta.total / escala:.2f}%"></span>'
            conta = "O histórico registrou apenas o tempo total previsto."

        propostas.append(f"""<div class="previsao-linha">
    <div class="previsao-opcao"><strong>{rotulo}{escolha}</strong><span>Previsão de {formatar_rodadas(proposta.total)}</span></div>
    <div class="previsao-trilho" aria-hidden="true">{faixa}</div>
    <div class="previsao-conta">{conta}</div>
  </div>""")

    equipe = escape(decisao.equipe)
    if decisao.acao == "aguardar":
        escolhida = next(proposta for proposta in decisao.propostas if proposta.equipe == decisao.equipe)
        livre = next(
            proposta for proposta in decisao.propostas if proposta.equipe != decisao.equipe and proposta.espera == 0
        )
        diferenca = formatar_rodadas(livre.total - escolhida.total)
        motivo = f"O despachante manteve o chamado na fila. {equipe} previa chegar {diferenca} antes da equipe livre."
    else:
        motivo = f"Enviar {equipe}. {escape(decisao.motivo)}"

    equipe_chegada = escape(nome_equipe(linha.equipe, equipes))
    tempo = formatar_rodadas(linha.chegada - rodada)
    return f"""<figure class="propostas-equipes">
  <figcaption><strong>{escape(decisao.chamado)} · Prioridade {escape(linha.nivel.lower())}</strong> · Consulta na rodada {rodada}</figcaption>
  <div class="previsao-eixo" aria-hidden="true"><span>Agora</span><span>+{formatar_rodadas(maior_previsao)}</span></div>
  {''.join(propostas)}
</figure>
<p>{motivo}</p>
<p><strong>Chegada registrada.</strong> {equipe_chegada} chegou na rodada {linha.chegada}, {tempo} a partir da decisão.</p>"""


def desenhar_decisao_execucao(resultado: Resultado) -> str:
    regra = "O despachante escolhe a equipe livre com o menor trajeto."
    if not resultado.configuracao.somente_livres:
        regra = (
            "Cada proposta soma o tempo até a equipe ficar livre e o tempo de trajeto. "
            "Nos chamados de prioridade baixa ou moderada, o despachante pode esperar se a equipe ocupada prever chegar antes. "
            "Nos de prioridade alta ou crítica, sai a equipe livre com o menor trajeto assim que houver uma disponível."
        )

    linhas = {linha.chamado: linha for linha in resultado.linhas}
    resumo = resumir_despacho(resultado)
    detalhes = ""
    if resumo.exemplo:
        rodada, decisao = resumo.exemplo
        equipes = {equipe.id for equipe in resultado.equipes}
        detalhes = f"""{desenhar_exemplo_decisao(rodada, decisao, linhas[decisao.chamado], equipes)}
  <p>Na fila por prioridade, o despachante escolheu esperar mesmo com outra equipe livre em
    <strong>{resumo.chamados_com_espera} de {len(linhas)} chamados</strong>.</p>
  <p>No aplicativo, <strong>Opções → Ver decisão no mapa</strong> abre a rodada do exemplo acima.</p>"""
        if resumo.exemplo_urgente and resumo.exemplo_urgente != resumo.exemplo:
            rodada_urgente, decisao_urgente = resumo.exemplo_urgente
            detalhes += f"""
<details class="decisao-urgente">
  <summary>Ver um chamado urgente em que a equipe livre saiu na hora</summary>
  {desenhar_exemplo_decisao(rodada_urgente, decisao_urgente, linhas[decisao_urgente.chamado], equipes)}
</details>"""

    return f"""<section class="comparacao decisao" aria-labelledby="titulo-decisao">
  <h2 id="titulo-decisao">Como a troca de propostas sobre disponibilidade e custos de deslocamento orienta a escolha
    da equipe responsável e a decisão de manter uma ocorrência na fila?</h2>
  <p>{regra}</p>
  {detalhes}
</section>"""


def gerar_dashboard_execucao(caminho: Path, resultado: Resultado, resultado_fifo: Resultado) -> Path:
    """Grava as duas políticas de fila comparadas no mesmo cenário sorteado."""
    pares = parear_resultados(resultado, resultado_fifo)
    mapa = resultado.mapa
    unidade_chamados = "chamado" if len(pares) == 1 else "chamados"
    unidade_equipes = "equipe" if len(resultado.equipes) == 1 else "equipes"
    unidade_paredes = "parede" if len(mapa.paredes) == 1 else "paredes"
    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Resultados da simulação</title>
  <style>{ESTILO}{ESTILO_EXECUCAO}</style>
</head>
<body>
<main class="execucao" {MARCADOR_DASHBOARD_EXECUCAO}>
  <header>
    <h1>Resultados da simulação</h1>
    <p>1 sorteio · {len(pares)} {unidade_chamados} · {len(resultado.equipes)} {unidade_equipes}
      · grade {mapa.largura} × {mapa.altura} · {len(mapa.paredes)} {unidade_paredes}</p>
    <p>Mapa, equipes, chamados e regra de despacho são iguais nas duas execuções. A fila muda de ordem de chegada
      (FIFO) para maior prioridade primeiro.</p>
  </header>
  {desenhar_decisao_execucao(resultado)}
  {desenhar_medias(pares)}
  {desenhar_chamados_pareados(pares)}
</main>
</body>
</html>
"""
    return gravar_html(caminho, html)
