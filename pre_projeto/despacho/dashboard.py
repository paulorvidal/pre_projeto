"""Gera o dashboard offline com os resultados da simulação."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from html import escape
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .base_ocorrencias import PerfilBase
    from .experimentos import Resultado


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


def desenhar_barra(tempo: int | None, maior: int, serie: str) -> str:
    if tempo is None:
        return "—"
    largura = tempo * 100 / maior
    unidade = "rodada" if tempo == 1 else "rodadas"
    return (
        f'<div class="medida"><strong>{tempo}<span class="somente-leitor"> {unidade}</span></strong>'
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


ESTILO_EXECUCAO = """
.execucao {
    --espera: #834bab;
    --trajeto: #167b94;
    --chegadas: #176e67;
    max-width: 74rem;
}
.execucao header { margin-bottom: 1.55rem; }
.execucao header > p { margin-bottom: 0; }
.leitura { margin: 0 0 1.25rem; color: var(--secundaria); }
.leitura details { margin-top: .4rem; }
.leitura summary { cursor: pointer; color: var(--foco); font-weight: 600; }
.leitura dt { color: var(--tinta); font-weight: 700; }
.leitura dd { margin: 0 0 .7rem; }
.leitura dd p + p { margin-top: .3rem; }
.metricas, .graficos { display: grid; gap: 1rem; }
.metricas { grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 0 0 1.25rem; }
.metrica, .grafico {
    background: var(--superficie); border: 1px solid var(--linha); border-radius: .9rem;
}
.metrica { padding: .95rem 1.05rem; }
.metrica dt { color: var(--secundaria); font-size: .88rem; }
.metrica dd { margin: .2rem 0 0; font-weight: 700; font-size: clamp(1.2rem, 3vw, 1.8rem); }
.metrica dd small { color: var(--secundaria); font-weight: 500; font-size: .85rem; }
.graficos { grid-template-columns: minmax(0, 2.15fr) minmax(16rem, 1fr); align-items: start; }
.grafico { padding: clamp(.75rem, 2vw, 1.25rem); }
.legenda-execucao, .grafico p { color: var(--secundaria); font-size: .88rem; }
.opcoes-grafico { display: flex; align-items: center; flex-wrap: wrap; gap: .6rem 1rem; margin: .6rem 0 .8rem; }
.opcoes-grafico select { font: inherit; color: var(--tinta); background: white; padding: .25rem; border: 1px solid var(--linha); border-radius: .35rem; }
.espera { background: var(--espera); }
.trajeto { background: var(--trajeto); }
.chegadas { background: var(--chegadas); }
.respostas { margin: 0; padding: 0; list-style: none; }
.resposta {
    display: grid; grid-template-columns: minmax(7rem, 1fr) minmax(4rem, 2fr) 2rem;
    gap: .5rem; align-items: center; padding: .46rem 0; border-top: 1px solid var(--linha);
}
.resposta[hidden] { display: none; }
.chamado-nome { min-width: 0; }
.chamado-nome > span { display: block; color: var(--secundaria); font-size: .78rem; overflow-wrap: anywhere; }
.nivel { display: inline-block; margin-left: .3rem; padding: 0 .35rem; border-radius: .3rem; font: 650 .72rem/1.55 system-ui; }
.nivel-baixa { background: #e7edf4; color: #364e60; }
.nivel-moderada { background: #e5f2fb; color: #24546d; }
.nivel-alta { background: #fff0d6; color: #714418; }
.nivel-critica { background: #fde3df; color: #89322c; }
.barra-tempo { display: flex; height: .76rem; align-items: stretch; background: #edf1f5; border-radius: .25rem; overflow: hidden; }
.barra-tempo > span { flex: 0 0 auto; }
.tempo-total { text-align: right; font-variant-numeric: tabular-nums; }
.eixo { display: flex; justify-content: space-between; color: var(--secundaria); font-size: .75rem; }
.histograma {
    height: 5.5rem; display: flex; gap: .17rem; align-items: end;
    margin: 1.1rem 0 .15rem; padding: 0; border-bottom: 1px solid var(--linha); list-style: none;
}
.intervalo { flex: 1; display: flex; align-items: end; height: 100%; min-width: 0; }
.intervalo .termo { width: 100%; min-height: .4rem; background: #e2eceb; overflow: visible; }
.intervalo .termo.chegadas { background: var(--chegadas); }
.intervalo .termo.chegadas::before {
    content: attr(data-chegadas); position: absolute; bottom: calc(100% + .12rem); left: 50%;
    transform: translateX(-50%); color: var(--secundaria); font-size: .7rem; text-decoration: none;
}
.intervalo:nth-child(n+5) .dica { left: auto; right: 0; }
.equipe-grafico { margin-top: 1.25rem; padding-top: .9rem; border-top: 1px solid var(--linha); }
.equipe-grafico h3 { font-size: 1rem; margin: 0 0 .5rem; }
.equipe-quantidade { display: grid; grid-template-columns: 2rem 1fr 2rem; align-items: center; gap: .4rem; margin: .42rem 0; font-size: .88rem; }
@media (max-width: 50rem) { .graficos { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 30rem) {
    .metricas, .graficos { gap: .5rem; }
    .metrica { padding: .65rem .5rem; }
    .metrica dd small { display: block; }
    .nivel { margin-left: 0; }
}
@media print { .opcoes-grafico { display: none; } .resposta { break-inside: avoid; } }
"""


def desenhar_respostas_execucao(resultado: Resultado) -> str:
    tipos = {c.id: c.crime for c in resultado.quadros[-1].chamados} if resultado.quadros else {}
    niveis = {"Baixa": "baixa", "Moderada": "moderada", "Alta": "alta", "Crítica": "critica"}
    linhas = sorted(resultado.linhas, key=lambda linha: (-linha.resposta, linha.chamado))
    escala = max(1, max((linha.resposta for linha in linhas), default=0))
    itens = []
    niveis_presentes = set()
    for linha in linhas:
        tempo_trajeto = linha.chegada - linha.despacho
        espera, trajeto = linha.espera * 100 / escala, tempo_trajeto * 100 / escala
        nivel = niveis.get(linha.nivel, "baixa")
        niveis_presentes.add(nivel)
        chamado = escape(linha.chamado)
        tipo = escape(tipos.get(linha.chamado, ""))
        rotulo = escape(linha.nivel)
        descricao = f"Espera de {linha.espera} e trajeto de {tempo_trajeto}, em rodadas."
        itens.append(f"""<li class="resposta" data-nivel="{nivel}">
  <div class="chamado-nome"><strong>{chamado}</strong> <small class="nivel nivel-{nivel}">{rotulo}</small><span>{tipo}</span></div>
  <div class="barra-tempo" role="img" aria-label="{descricao}" title="{descricao}">
    <span class="espera" style="width:{espera:.2f}%"></span><span class="trajeto" style="width:{trajeto:.2f}%"></span>
  </div>
  <strong class="tempo-total">{linha.resposta}<span class="somente-leitor"> rodadas no total</span></strong>
</li>""")

    opcoes = "".join(
        f'<option value="{valor}">{nome}</option>' for nome, valor in niveis.items() if valor in niveis_presentes
    )
    filtro = f"""<label>Prioridade <select id="filtro"><option value="">Todas</option>{opcoes}</select></label>""" if len(niveis_presentes) > 1 else ""
    itens_html = "\n".join(itens) or '<li class="vazio">Nenhuma chegada registrada.</li>'
    espera = termo("Espera", "Do registro do chamado até o despacho de uma equipe.", "espera-info")
    trajeto = termo("Trajeto", "Do despacho até a equipe chegar ao local.", "trajeto-info")
    return f"""<section class="grafico" aria-labelledby="resposta-titulo">
  <h2 id="resposta-titulo">Tempo de resposta por chamado</h2>
  <p>Do registro à chegada da equipe · em rodadas · maior tempo primeiro</p>
  <div class="opcoes-grafico legenda-execucao">
    <span><span class="serie espera" aria-hidden="true"></span>{espera}</span>
    <span><span class="serie trajeto" aria-hidden="true"></span>{trajeto}</span>
    {filtro}
    <span id="contagem-visivel" role="status">{len(linhas)} de {len(linhas)} chamados</span>
  </div>
  <ul class="respostas" id="respostas">{itens_html}</ul>
</section>"""


def desenhar_chegadas_execucao(resultado: Resultado) -> str:
    chegadas = [linha.chegada for linha in resultado.linhas]
    histograma = '<p class="vazio">Nenhuma chegada registrada.</p>'
    if chegadas:
        ultima = max(chegadas)
        passo = max(1, (ultima + 12) // 12)
        contagens = [0] * (ultima // passo + 1)
        for rodada in chegadas:
            contagens[rodada // passo] += 1
        maximo = max(contagens)
        colunas = []
        for i, quantidade in enumerate(contagens):
            inicio, fim = i * passo, min((i + 1) * passo - 1, ultima)
            intervalo = f"Rodada {inicio}" if inicio == fim else f"Rodadas {inicio} a {fim}"
            dica = f"{intervalo} · {quantidade} {'chegada' if quantidade == 1 else 'chegadas'}"
            classe = "chegadas" if quantidade else ""
            colunas.append(f"""<li class="intervalo">
  <span class="termo {classe}" style="height:{quantidade * 100 / maximo:.2f}%" data-chegadas="{quantidade}"
        tabindex="0" aria-label="{dica}" aria-describedby="intervalo-{i}">
    <span class="dica" id="intervalo-{i}" role="tooltip">{dica}</span>
  </span>
</li>""")
        barras = "\n".join(colunas)
        histograma = f"""<ul class="histograma" aria-label="Chegadas ao longo da simulação">{barras}</ul>
<div class="eixo"><span>Rodada 0</span><span>Rodada {ultima}</span></div>"""

    equipes = {equipe.id: 0 for equipe in resultado.equipes}
    for linha in resultado.linhas:
        equipe = linha.equipe.rsplit("_", 1)[0]
        equipes[equipe] = equipes.get(equipe, 0) + 1
    total = max(1, len(resultado.linhas))
    nomes = {equipe.id: equipe.nome for equipe in resultado.equipes}
    distribuicao = []
    for i, (equipe, quantidade) in enumerate(equipes.items()):
        nome = nomes.get(equipe, equipe)
        legenda = termo(equipe, nome, f"equipe-{i}")
        distribuicao.append(f"""<div class="equipe-quantidade">
  <span>{legenda}</span>
  <span class="trilho" aria-hidden="true"><span class="barra chegadas" style="width:{quantidade * 100 / total:.2f}%"></span></span>
  <strong>{quantidade}<span class="somente-leitor"> chamados</span></strong>
</div>""")
    conteudo_equipes = "\n".join(distribuicao)
    por_equipe = f'<div class="equipe-grafico"><h3>Chegadas por equipe</h3>{conteudo_equipes}</div>' if distribuicao else ""
    return f"""<section class="grafico" aria-labelledby="chegadas-titulo">
  <h2 id="chegadas-titulo">Chegadas ao longo da simulação</h2>
  <p>Cada barra agrupa chegadas em um intervalo de rodadas.</p>
  {histograma}
  {por_equipe}
</section>"""


@dataclass(frozen=True)
class CasoDaAvaliacao:
    entrada: int
    prioridade: int
    nivel: str
    equipe: str
    despacho: int
    resposta: int


def ler_avaliacao_anterior(pasta: Path, fila: str, regra: str) -> dict[str, CasoDaAvaliacao]:
    sufixo = "aguarda" if regra == "pode_aguardar" else "livres"
    try:
        with (pasta / f"{fila}_{sufixo}.csv").open(encoding="utf-8-sig", newline="") as arquivo:
            casos = {}
            for linha in csv.DictReader(arquivo, delimiter=";", strict=True):
                if (linha["cenario"], linha["fila"], linha["regra_equipe"]) != ("dados_simulados.json", fila, regra):
                    return {}
                chamado, equipe = linha["chamado"], linha["equipe"]
                if not chamado or not equipe or chamado in casos:
                    return {}
                casos[chamado] = CasoDaAvaliacao(
                    int(linha["entrada"]), int(linha["prioridade"]), linha["nivel"],
                    equipe.rsplit("_", 1)[0], int(linha["despacho"]), int(linha["resposta"]),
                )
            return casos
    except (OSError, csv.Error, KeyError, ValueError, TypeError):
        return {}


def exemplos_da_avaliacao(pasta: Path | None) -> tuple[str, str]:
    if pasta is None:
        return "", ""

    prioridade = ler_avaliacao_anterior(pasta, "prioridade", "pode_aguardar")
    if not prioridade:
        return "", ""

    def mesmos_chamados(outro):
        return prioridade.keys() == outro.keys() and all(
            (caso.entrada, caso.prioridade) == (outro[chamado].entrada, outro[chamado].prioridade)
            for chamado, caso in prioridade.items()
        )

    livres = ler_avaliacao_anterior(pasta, "prioridade", "somente_livres")
    exemplo_equipe = ""
    if mesmos_chamados(livres):
        for chamado, quando_aguarda in prioridade.items():
            quando_sai = livres[chamado]
            if (
                quando_aguarda.equipe != quando_sai.equipe
                and quando_aguarda.despacho > quando_sai.despacho
                and quando_aguarda.resposta < quando_sai.resposta
            ):
                exemplo_equipe = (
                    f"Enviar {escape(quando_sai.equipe)}, que estava livre, deu {quando_sai.resposta} rodadas "
                    f"de resposta para {escape(chamado)}. Aguardar {escape(quando_aguarda.equipe)} deu "
                    f"{quando_aguarda.resposta} rodadas."
                )
                break

    fifo = ler_avaliacao_anterior(pasta, "fifo", "pode_aguardar")
    exemplo_fila = ""
    if mesmos_chamados(fifo):
        mudancas = []
        for nivel in ("Crítica", "Baixa"):
            for chamado, caso in prioridade.items():
                antes = fifo[chamado].resposta
                if caso.nivel == nivel and caso.resposta != antes:
                    mudancas.append(
                        f"{escape(chamado)} ({caso.nivel.lower()}) passou de {antes} para {caso.resposta} rodadas."
                    )
                    break
        if mudancas:
            exemplo_fila = "Ao mudar de FIFO para prioridade, "
            exemplo_fila += " ".join(mudancas)

    return exemplo_equipe, exemplo_fila


def desenhar_leitura_da_execucao(resultado: Resultado, resultados_avaliacao: Path | None) -> str:
    fila = "por ordem de chegada (FIFO)" if resultado.configuracao.fifo else "por prioridade"
    equipe, comparacao = exemplos_da_avaliacao(resultados_avaliacao)
    exemplo_equipe = f"<p>{equipe}</p>" if equipe else ""
    exemplo_fila = f"<p>{comparacao}</p>" if comparacao else ""
    contexto = "<p>Os exemplos vêm da avaliação anterior, no cenário original.</p>" if equipe or comparacao else ""
    return f"""<section class="leitura" aria-label="Como ler o dashboard">
  <p><strong>Como ler.</strong> Esta execução usa fila {fila}. O tempo de resposta soma a espera pelo despacho e o trajeto até a chegada.</p>
  <details id="como-ler-o-projeto">
    <summary>Como isso se liga à proposta?</summary>
    {contexto}
    <dl>
      <dt>Qual equipe chega antes?</dt>
      <dd><p>Cada equipe informa o tempo até ficar livre e o tempo de trajeto. O despachante usa essas propostas para decidir se envia uma equipe agora ou espera.</p>{exemplo_equipe}</dd>
      <dt>O que muda quando a fila usa prioridade?</dt>
      <dd><p>A avaliação roda os mesmos chamados com as mesmas regras de equipe e muda só a fila. Um teste usa ordem de chegada (FIFO) e o outro usa prioridade.</p>{exemplo_fila}</dd>
    </dl>
  </details>
</section>"""


def gerar_dashboard_execucao(
    caminho: Path, resultado: Resultado, *, perfil_base: PerfilBase | None = None,
    resultados_avaliacao: Path | None = None,
) -> Path:
    """Grava um dashboard offline dos resultados de uma única execução."""
    chamados = resultado.linhas
    tempos = [linha.resposta for linha in chamados]
    quadro_final = resultado.quadros[-1].chamados if resultado.quadros else ()
    total = len({linha.chamado for linha in chamados} | {chamado.id for chamado in quadro_final})
    media = f"{mean(tempos):.1f}".replace(".", ",") if tempos else "—"
    maior = max(tempos) if tempos else "—"
    numero_equipes = len(resultado.equipes)
    equipes = "equipe" if numero_equipes == 1 else "equipes"
    rodada = termo("rodadas", "Uma rodada é uma etapa do relógio da simulação.", "unidade-execucao")
    fonte = "O cenário usa categorias fictícias de tipo e local."
    if perfil_base is not None:
        nome = escape(perfil_base.arquivo.name)
        registros = f"{perfil_base.registros:,}".replace(",", ".")
        fonte = f"Os tipos de ocorrência e os locais usam categorias de {registros} registros de {nome}."

    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Resultados da simulação</title>
  <style>{ESTILO}{ESTILO_EXECUCAO}</style>
</head>
<body>
<main class="execucao">
  <header>
    <h1>Resultados da simulação</h1>
    <p>1 execução · {numero_equipes} {equipes} · cenário fictício</p>
  </header>
  {desenhar_leitura_da_execucao(resultado, resultados_avaliacao)}
  <dl class="metricas">
    <div class="metrica"><dt>Chamados atendidos</dt><dd>{len(chamados)} <small>de {total}</small></dd></div>
    <div class="metrica"><dt>Tempo médio de resposta</dt><dd>{media} <small>{rodada}</small></dd></div>
    <div class="metrica"><dt>Maior tempo de resposta</dt><dd>{maior} <small>rodadas</small></dd></div>
  </dl>
  <div class="graficos">
    {desenhar_respostas_execucao(resultado)}
    {desenhar_chegadas_execucao(resultado)}
  </div>
  <footer>{fonte} Posições no mapa, rodadas de entrada e sinais de triagem são simulados.</footer>
</main>
<script>
const filtro = document.getElementById("filtro");
filtro?.addEventListener("change", () => {{
  const linhas = Array.from(document.querySelectorAll(".resposta"));
  let visiveis = 0;
  for (const linha of linhas) {{
    linha.hidden = Boolean(filtro.value) && linha.dataset.nivel !== filtro.value;
    if (!linha.hidden) visiveis++;
  }}
  document.getElementById("contagem-visivel").textContent = `${{visiveis}} de ${{linhas.length}} chamados`;
}});
</script>
</body>
</html>
"""
    return gravar_html(caminho, html)
