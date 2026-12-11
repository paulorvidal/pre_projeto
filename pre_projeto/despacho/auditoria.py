from __future__ import annotations

from html import escape
from pathlib import Path
from typing import TYPE_CHECKING

from .dados_auditoria import montar_auditoria, nome_equipe
from .dashboard import gravar_html

if TYPE_CHECKING:
    from .cenario import Chamado
    from .dados_auditoria import RodadaAuditada
    from .experimentos import Resultado
    from .visualizacao import Quadro


MARCADOR_AUDITORIA = 'id="execucao-por-rodada"'

ESTILO = """
:root { color-scheme: light; font: 1rem/1.55 system-ui, sans-serif; color: #22313f; background: #fff; }
body { max-width: 48rem; margin: 0 auto; padding: 1.5rem 1rem 3rem; }
h1 { margin: 0 0 1rem; font-size: 1.65rem; }
h2 { margin: 0 0 .35rem; font-size: 1.15rem; }
section { padding: .7rem 0; border-top: 1px solid #d6dfe7; scroll-margin-top: 4rem; }
section:target h2 { color: #075985; }
ol { margin: 0; padding-left: 1.6rem; }
li + li { margin-top: .18rem; }
p { margin: 0; }
#salto-rodada { position: sticky; top: 0; padding: .6rem 0; background: #fff; }
select { font: inherit; color: inherit; margin-left: .3rem; padding: .12rem .3rem; }
@media print { #salto-rodada { display: none; } section { break-inside: avoid; } }
"""

SCRIPT = """
const atalhos = document.querySelector("#salto-rodada");
const rodada = document.querySelector("#ir-para-rodada");
function atualizarSelecao() {
    rodada.value = location.hash.slice(1);
    if (rodada.selectedIndex === -1) rodada.selectedIndex = 0;
}
rodada.addEventListener("change", () => {
    if (rodada.value) location.hash = rodada.value;
});
window.addEventListener("hashchange", atualizarSelecao);
atualizarSelecao();
atalhos.hidden = false;
"""


def evento_chegada(chamado: Chamado, equipes: set[str]) -> str:
    if chamado.equipe is None:
        return f"Chegada registrada para {chamado.id}."
    equipe = nome_equipe(chamado.equipe, equipes)
    return f"{equipe} chegou a {chamado.id}."


def eventos_da_rodada(rodada: RodadaAuditada, quadro: Quadro, equipes: set[str]) -> list[str]:
    chegadas = {chamado.id: chamado for chamado in quadro.chamados if chamado.id in rodada.chegadas}
    eventos = []
    for passo in rodada.passos:
        chamado = f" a caminho de {passo.chamado}" if passo.chamado else ""
        eventos.append(f"{passo.equipe} avançou de {passo.origem} para {passo.destino}{chamado}.")
        chegada = chegadas.pop(passo.chamado, None) if passo.chamado else None
        if chegada is not None:
            eventos.append(evento_chegada(chegada, equipes))

    # Em históricos incompletos, uma chegada pode aparecer sem o passo anterior.
    despachos = {decisao.chamado for decisao in rodada.decisoes if decisao.acao == "despachar"}
    for chamado in tuple(chegadas.values()):
        if chamado.id not in despachos and chamado.despacho != rodada.numero:
            eventos.append(evento_chegada(chegadas.pop(chamado.id), equipes))

    eventos.extend(f"{chamado} entrou na fila." for chamado in rodada.entradas)
    for decisao in rodada.decisoes:
        if decisao.acao == "despachar":
            eventos.append(f"Despachante enviou {decisao.equipe} para {decisao.chamado}.")
            chegada = chegadas.pop(decisao.chamado, None)
            if chegada is not None:
                eventos.append(evento_chegada(chegada, equipes))
        elif decisao.acao == "aguardar":
            eventos.append(f"{decisao.chamado} ficou na fila, aguardando {decisao.equipe}.")
        elif decisao.motivo:
            eventos.append(decisao.motivo)

    eventos.extend(evento_chegada(chamado, equipes) for chamado in chegadas.values())
    return eventos


def gerar_auditoria(caminho: Path, resultado: Resultado) -> Path:
    rodadas = montar_auditoria(resultado)
    equipes = {equipe.id for equipe in resultado.equipes}
    opcoes = []
    secoes = []
    fila_anterior = ()
    for rodada, quadro in zip(rodadas, resultado.quadros):
        identificador = f"rodada-{rodada.numero}"
        opcoes.append(f'<option value="{identificador}">{rodada.numero}</option>')
        eventos = eventos_da_rodada(rodada, quadro, equipes)
        if rodada.fila != fila_anterior:
            ordem = " → ".join(rodada.fila)
            eventos.append(f"Fila ao fim da rodada — {ordem}." if ordem else "A fila ficou vazia.")
        fila_anterior = rodada.fila
        conteudo = "<p>Sem eventos registrados.</p>"
        if eventos:
            itens = "\n".join(f"<li>{escape(evento)}</li>" for evento in eventos)
            conteudo = f"<ol>\n{itens}\n</ol>"
        secoes.append(f'<section id="{identificador}">\n<h2>Rodada {rodada.numero}</h2>\n{conteudo}\n</section>')

    navegacao = ""
    script = ""
    if opcoes:
        navegacao = f"""<div id="salto-rodada" hidden>
<label for="ir-para-rodada">Ir para a rodada</label>
<select id="ir-para-rodada"><option value="">Escolher</option>{''.join(opcoes)}</select>
</div>"""
        script = f"<script>{SCRIPT}</script>"

    registro = "\n".join(secoes) if secoes else "<p>Nenhuma rodada registrada.</p>"
    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Execução da simulação</title>
<style>{ESTILO}</style>
</head>
<body>
<main {MARCADOR_AUDITORIA}>
<h1>Execução da simulação</h1>
{navegacao}
{registro}
</main>
{script}
</body>
</html>
"""
    return gravar_html(caminho, html)
