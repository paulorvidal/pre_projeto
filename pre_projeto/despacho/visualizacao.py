from dataclasses import dataclass, replace

import pygame

from .ajuda import AjudaMouse
from .cenario import ALTURA, LARGURA, MAPA_PADRAO, Chamado


@dataclass
class Quadro:
    rodada: int
    equipes: dict[str, tuple[int, int]]
    fila: tuple[str, ...]
    chamados: list[Chamado]
    decisoes: tuple[str, ...]


class Historico:
    """Registra o estado que o MASPY produziu ao fim de cada rodada."""

    def __init__(self, grade):
        self.grade = grade
        self.quadros = []
        self.decisoes = []

    def registrar_decisao(self, texto):
        for nome in self.grade.posicoes:
            texto = texto.replace(nome, nome_curto(nome))
        self.decisoes.append(texto)

    def capturar(self, rodada, fila, chamados):
        equipes = {
            nome_curto(nome): percepto.values[1:]
            for nome, percepto in self.grade.posicoes.items()
        }
        self.quadros.append(Quadro(
            rodada,
            equipes,
            tuple(chamado.id for chamado in fila),
            [replace(chamado) for chamado in chamados if chamado.entrada <= rodada],
            tuple(self.decisoes),
        ))
        self.decisoes.clear()


CELULA = 40
MARGEM = 30
TOPO = 118
FIM_MAPA = TOPO + ALTURA * CELULA
PAINEL = MARGEM + LARGURA * CELULA + 24
LARGURA_JANELA = PAINEL + 390
ALTURA_JANELA = 670
LARGURA_PAINEL = LARGURA_JANELA - PAINEL - MARGEM
RITMOS = (("Lento", 1_200), ("Normal", 600))
CHAMADOS_VISIVEIS = 4
RODADAS_DE_RASTRO = 10
LINHA_TEMPO = pygame.Rect(MARGEM, 552, LARGURA * CELULA, 22)
MAPA_VISUAL = pygame.Rect(MARGEM, TOPO, LARGURA * CELULA, ALTURA * CELULA)
CORES_EQUIPES = ("#275ad3", "#0b7461", "#b05727", "#a12b43")
CORES_LEGENDA = ("#8fb2ff", "#61d9bd", "#ffb284", "#ff9fa9")
FUNDO = "#111b2d"
SUPERFICIE = "#1c2a40"
BOTAO = "#253954"
TEXTO = "#f1f5ff"
SECUNDARIO = "#b8c7dc"
PAREDE = "#42536e"
CORES_PRIORIDADE = {
    "Baixa": "#b7cbd9",
    "Moderada": "#f9db91",
    "Alta": "#fcb876",
    "Crítica": "#ffb4a6",
}
CHEGADA = "#83e5b0"
EM_TRANSITO = "#8fb2ff"
PROGRAMADO = "#6c7c92"
AJUDA_PAREDE = "Parede. As equipes precisam contornar as células escuras."
AJUDA_BOTOES = {
    pygame.K_HOME: "Ir para a primeira rodada.",
    pygame.K_LEFT: "Voltar uma rodada. Atalho: seta para a esquerda.",
    pygame.K_SPACE: "Reproduzir ou pausar. Atalho: espaço.",
    pygame.K_RIGHT: "Avançar uma rodada. Atalho: seta para a direita.",
    pygame.K_END: "Ir para a última rodada.",
    pygame.K_v: "Mudar o ritmo da reprodução. Lento: 1,2 s por rodada. Normal: 0,6 s. Atalho: V.",
    pygame.K_ESCAPE: "Fechar a reprodução. Atalho: Esc.",
}


def nome_curto(nome):
    return nome.rsplit("_", 1)[0]


def centro(posicao, area, celula):
    x, y = posicao
    return area.left + x * celula + celula // 2, area.top + y * celula + celula // 2


def estado_chamado(chamado, rodada, cores_equipes=None):
    if chamado.chegada is not None:
        espera = chamado.despacho - chamado.entrada
        resposta = chamado.chegada - chamado.entrada
        return CHEGADA, f"{nome_curto(chamado.equipe)} chegou · espera {espera} · resposta {resposta} rod."
    cor = CORES_PRIORIDADE[chamado.nivel]
    if chamado.equipe is not None:
        equipe = nome_curto(chamado.equipe)
        cor = (cores_equipes or {}).get(equipe, EM_TRANSITO)
        return cor, f"{equipe} a caminho · saiu na rodada {chamado.despacho}"
    return cor, f"Na fila há {rodada - chamado.entrada} rod."


def explicar_prioridade(chamado):
    if chamado.prioridade_sugerida is not None:
        return f"Prioridade {chamado.nivel.lower()}, {chamado.prioridade}/10. {chamado.motivo_prioridade}."
    if chamado.origem_prioridade == "informada_revisao":
        return f"A triagem manteve a nota {chamado.prioridade}/10 do cenário."
    return f"Prioridade {chamado.nivel.lower()}, {chamado.prioridade}/10. Na fila por prioridade, a nota maior vem primeiro."


def explicar_estado(chamado):
    if chamado.chegada is not None:
        return "Espera conta da entrada até o despacho. Resposta conta da entrada até a chegada."
    if chamado.equipe is not None:
        return "A equipe já saiu para atender este chamado."
    return "O chamado está na fila, à espera de uma equipe."


def desenhar_texto(tela, conteudo, posicao, fonte, cor=TEXTO, largura=None):
    if largura is not None and fonte.size(conteudo)[0] > largura:
        while conteudo and fonte.size(f"{conteudo}…")[0] > largura:
            conteudo = conteudo[:-1]
        conteudo = f"{conteudo.rstrip()}…"
    tela.blit(fonte.render(conteudo, True, cor), posicao)


def desenhar_destinos(tela, fonte, quadro, cores_equipes, ajuda, demonstracao, area, celula):
    destinos = {}
    for chamado in quadro.chamados:
        if chamado.chegada is None:
            destinos.setdefault(chamado.destino, []).append(chamado)

    for posicao, chamados in destinos.items():
        x, y = centro(posicao, area, celula)
        ativos = [chamado for chamado in chamados if chamado.entrada <= quadro.rodada]
        if demonstracao and not ativos:
            chamado = min(chamados, key=lambda item: item.entrada)
            pygame.draw.circle(tela, PROGRAMADO, (x, y), 4)
            ajuda.append((pygame.Rect(x - 7, y - 7, 14, 14),
                          f"{chamado.id} · {chamado.crime}. Chamado programado para a rodada {chamado.entrada}."))
            continue
        if not ativos:
            continue

        chamado = min(ativos, key=lambda item: (item.equipe is None, -item.prioridade, item.id))
        equipe = nome_curto(chamado.equipe) if chamado.equipe else None
        cor = cores_equipes.get(equipe, CORES_PRIORIDADE[chamado.nivel])
        cor_texto = TEXTO if equipe else FUNDO
        rotulo = chamado.id if len(ativos) == 1 else f"×{len(ativos)}"
        if fonte.size(rotulo)[0] > celula - 5:
            rotulo = rotulo.removeprefix("OC")
        largura_id = min(celula - 5, fonte.size(rotulo)[0])
        largura_marcador = largura_id + 4
        altura_marcador = min(18, celula // 2 + 1)
        marcador = pygame.Rect(x - largura_marcador // 2, y - altura_marcador, largura_marcador, altura_marcador)
        pygame.draw.rect(tela, cor, marcador, border_radius=5)
        desenhar_texto(tela, rotulo, (x - largura_id // 2, marcador.y + 1), fonte, cor_texto, largura_id)
        estado = f"{equipe} a caminho deste local." if equipe else "Chamado na fila de espera."
        if len(ativos) > 1:
            estado = f"{len(ativos)} chamados neste local. {estado}"
        ajuda.append((marcador, f"{chamado.id} · {chamado.crime}. {estado}"))


def desenhar_mapa(tela, pequena, fonte_marcador, quadros, indice, equipes, ajuda, demonstracao, mapa):
    quadro = quadros[indice]
    celula = max(1, min(MAPA_VISUAL.width // mapa.largura, MAPA_VISUAL.height // mapa.altura))
    area = pygame.Rect(0, 0, mapa.largura * celula, mapa.altura * celula)
    area.center = MAPA_VISUAL.center
    ajuda.append((area, "Visão geral da simulação. As equipes podem andar uma célula por rodada."))
    for x in range(mapa.largura):
        largura_texto = pequena.size(str(x))[0]
        desenhar_texto(tela, str(x), (centro((x, 0), area, celula)[0] - largura_texto // 2, area.top - 18),
                       pequena, SECUNDARIO)
    for y in range(mapa.altura):
        desenhar_texto(tela, str(y), (area.left - 23, centro((0, y), area, celula)[1] - 6), pequena, SECUNDARIO)
        for x in range(mapa.largura):
            caixa = pygame.Rect(area.left + x * celula, area.top + y * celula, celula - 1, celula - 1)
            parede = (x, y) in mapa.paredes
            pygame.draw.rect(tela, PAREDE if parede else "#dce6f3", caixa)
            if parede:
                ajuda.append((caixa, AJUDA_PAREDE))

    nomes = sorted(quadro.equipes)
    cores_equipes = {nome: CORES_EQUIPES[i % len(CORES_EQUIPES)] for i, nome in enumerate(nomes)}
    recentes = quadros[max(0, indice - RODADAS_DE_RASTRO):indice + 1]
    for nome, cor in cores_equipes.items():
        trilha = [centro(passo.equipes[nome], area, celula) for passo in recentes]
        for inicio, fim in zip(trilha, trilha[1:]):
            if inicio != fim:
                pygame.draw.line(tela, cor, inicio, fim, 3)
                xs, ys = zip(inicio, fim)
                trecho = pygame.Rect(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
                ajuda.append((trecho.inflate(10, 10), f"Trecho recente do caminho percorrido por {nome}."))

    desenhar_destinos(tela, fonte_marcador, quadro, cores_equipes, ajuda, demonstracao, area, celula)

    equipes_por_nome = {
        equipe.id: "Equipe" if equipe.nome in ("Patrulha Leste", "Patrulha Oeste") else equipe.nome
        for equipe in equipes
    }
    equipes_em_rota = {
        nome_curto(chamado.equipe): chamado.id for chamado in quadro.chamados
        if chamado.equipe is not None and chamado.chegada is None
    }
    dicas_equipes = {}
    for i, nome in enumerate(nomes):
        cor = cores_equipes[nome]
        x, y = centro(quadro.equipes[nome], area, celula)
        deslocamento = min(7, celula // 6)
        x += -deslocamento if i == 0 else deslocamento
        y += min(8, celula // 5)
        raio = max(4, min(11, celula // 4 + 1))
        pygame.draw.circle(tela, cor, (x, y), raio)
        fonte_equipe = fonte_marcador if celula < 32 else pequena
        nome_renderizado = fonte_equipe.render(nome, True, TEXTO)
        tela.blit(nome_renderizado, nome_renderizado.get_rect(center=(x, y)))
        equipe = equipes_por_nome.get(nome, "Equipe de atendimento")
        estado = "Posição inicial da equipe."
        if not demonstracao:
            chamado = equipes_em_rota.get(nome)
            estado = f"A caminho de {chamado}." if chamado else "Equipe livre nesta rodada."
        dicas_equipes[nome] = f"{nome} · {equipe}. {estado}"
        ajuda.append((pygame.Rect(x - raio, y - raio, 2 * raio, 2 * raio), dicas_equipes[nome]))

    y_legenda = FIM_MAPA + 10
    pygame.draw.rect(tela, PAREDE, (MARGEM, y_legenda + 1, 14, 14), border_radius=3)
    desenhar_texto(tela, "Parede", (MARGEM + 20, y_legenda), pequena, SECUNDARIO)
    ajuda.append((pygame.Rect(MARGEM, y_legenda, 76, 17), AJUDA_PAREDE))
    x = MARGEM + 85
    for i, nome in enumerate(nomes[:3]):
        legenda = f"{nome} · {equipes_por_nome[nome]}" if nome in equipes_por_nome else nome
        cor = CORES_LEGENDA[i % len(CORES_LEGENDA)]
        desenhar_texto(tela, legenda, (x, y_legenda), pequena, cor, 155)
        ajuda.append((pygame.Rect(x, y_legenda, min(155, pequena.size(legenda)[0]), 17), dicas_equipes[nome]))
        x += 155
    if len(nomes) > 2:
        return
    pygame.draw.rect(tela, CORES_PRIORIDADE["Moderada"], (x, y_legenda + 2, 14, 12), border_radius=4)
    desenhar_texto(tela, "Na fila", (x + 20, y_legenda), pequena, SECUNDARIO)
    ajuda.append((pygame.Rect(x, y_legenda, 74, 17), "Chamados na fila. A cor mostra a prioridade."))
    x += 82
    if demonstracao:
        pygame.draw.circle(tela, PROGRAMADO, (x + 7, y_legenda + 8), 4)
        legenda = "Programado"
        dica = "Chamado que vai entrar em uma rodada futura."
    else:
        pygame.draw.rect(tela, CORES_EQUIPES[0], (x, y_legenda + 2, 14, 12), border_radius=4)
        legenda = "A caminho"
        dica = "A cor do marcador indica a equipe a caminho do destino. O marcador sai do mapa após a chegada."
    desenhar_texto(tela, legenda, (x + 20, y_legenda), pequena, SECUNDARIO)
    ajuda.append((pygame.Rect(x, y_legenda, 110, 17), dica))


def formatar_fila(fila, fonte, largura):
    if not fila:
        return "Vazia"

    texto = f"{len(fila)} em espera"
    entradas = []
    for chamado in fila:
        entradas.append(chamado)
        faltam = len(fila) - len(entradas)
        trecho = "  →  ".join(entradas) + (f"  +{faltam}" if faltam else "")
        if fonte.size(trecho)[0] > largura:
            break
        texto = trecho
    return texto


def ordenar_chamados(quadro, demonstracao):
    if demonstracao:
        return sorted(quadro.chamados, key=lambda chamado: (chamado.entrada, chamado.id))

    ordem_fila = {chamado: indice for indice, chamado in enumerate(quadro.fila)}

    def ordem(chamado):
        if chamado.chegada is not None:
            return 2, -chamado.chegada, chamado.id
        if chamado.equipe is not None:
            return 0, chamado.despacho, chamado.id
        return 1, ordem_fila.get(chamado.id, len(ordem_fila)), chamado.id

    return sorted(quadro.chamados, key=ordem)


def descrever_decisao(texto, chamados):
    cabecalho, *detalhes = texto.split(" · ")
    chamado, separador, equipe = cabecalho.partition(" aguarda ")
    if separador and chamado and equipe:
        previsao = next((parte.removeprefix("previsão ") for parte in detalhes if parte.startswith("previsão ")), "")
        melhor, _, livre = previsao.partition(" contra ")
        motivo = f"{equipe} prevê chegar em {melhor} rodadas." if melhor.isdecimal() else ""
        if livre.isdecimal() and melhor.isdecimal():
            motivo += f"\nEquipe livre em {livre}."
        return f"{chamado} espera {equipe}.", motivo

    chamado, separador, equipe = cabecalho.partition(" para ")
    if separador and chamado and equipe:
        motivo = ""
        if chamado in chamados and chamados[chamado].urgente:
            motivo = f"{chamado}: a urgência exige uma equipe livre."
        return f"{equipe} saiu para {chamado}.", motivo

    return cabecalho, " · ".join(detalhes)


def narrar_rodada(quadro, ultimo, demonstracao):
    if demonstracao:
        return ("O chamado entra na fila.",
                "O despachante consulta as equipes e decide se despacha agora ou aguarda.", "")

    chamados = {chamado.id: chamado for chamado in quadro.chamados}
    entradas = [chamado.id for chamado in quadro.chamados if chamado.entrada == quadro.rodada]
    chegadas = [chamado.id for chamado in quadro.chamados if chamado.chegada == quadro.rodada]
    eventos = []
    if entradas:
        ocorrencias = ', '.join(entradas) if len(entradas) <= 3 else f"{len(entradas)} chamados"
        eventos.append(f"Entradas: {ocorrencias}.")
    if chegadas:
        ocorrencias = ', '.join(chegadas) if len(chegadas) <= 3 else f"{len(chegadas)} chamados"
        eventos.append(f"Chegadas: {ocorrencias}.")

    if quadro.decisoes:
        destaques = quadro.decisoes[:2]
        resumos = [descrever_decisao(texto, chamados) for texto in destaques]
        titulo = "\n".join(texto for texto, _ in resumos)
        motivo = next((texto for _, texto in resumos if texto), "")
        if len(quadro.decisoes) > len(destaques):
            eventos.append(f"Total de decisões na rodada: {len(quadro.decisoes)}.")
        return titulo, motivo, "\n".join(eventos)

    outros = "\n".join(eventos)
    deslocamentos = [f"{nome_curto(chamado.equipe)} segue para {chamado.id}." for chamado in quadro.chamados
                     if chamado.equipe is not None and chamado.chegada is None]
    if quadro.rodada == ultimo.rodada and quadro.chamados and all(c.chegada is not None for c in quadro.chamados):
        return "Atendimento concluído.", "As equipes chegaram a todos os chamados.", outros
    if chegadas:
        titulo = "A equipe chegou ao destino." if len(chegadas) == 1 else "Equipes chegaram aos destinos."
        return titulo, "A chegada encerra a contagem do tempo de resposta.", outros
    if quadro.fila and deslocamentos and len(deslocamentos) == len(quadro.equipes):
        return "Todas as equipes estão a caminho.", "Os chamados da fila aguardam uma equipe livre.", outros
    if deslocamentos:
        return "Deslocamento em andamento.", " ".join(deslocamentos), outros
    if quadro.fila:
        return "Há chamados na fila.", "Eles aguardam a escolha de uma equipe.", outros
    return "Aguardando chamados.", "O despacho começa quando um chamado entra no cenário.", outros


def desenhar_linhas(tela, texto, x, y, fonte, cor, largura, limite):
    linhas = []
    for paragrafo in texto.splitlines():
        atual = ""
        for palavra in paragrafo.split():
            candidata = f"{atual} {palavra}".strip()
            if atual and fonte.size(candidata)[0] > largura and len(linhas) + 1 < limite:
                linhas.append(atual)
                atual = palavra
            else:
                atual = candidata
        if atual:
            linhas.append(atual)
        if len(linhas) >= limite:
            break
    for linha in linhas:
        desenhar_texto(tela, linha, (x, y), fonte, cor, largura)
        y += fonte.get_linesize() + 2
    return y


def desenhar_momento(tela, fontes, quadro, ultimo, ajuda, demonstracao):
    _, titulo, normal, pequena, _ = fontes
    caixa = pygame.Rect(PAINEL, 90, LARGURA_PAINEL, 140)
    pygame.draw.rect(tela, SUPERFICIE, caixa, border_radius=9)
    x = caixa.x + 12
    largura = caixa.width - 24
    desenhar_texto(tela, "O que aconteceu nesta rodada" if not demonstracao else "Como funciona", (x, 101), titulo)

    evento, motivo, outros = narrar_rodada(quadro, ultimo, demonstracao)
    y = desenhar_linhas(tela, evento, x, 130, normal, TEXTO, largura, 2)
    y = desenhar_linhas(tela, motivo, x, y + 2, pequena, SECUNDARIO, largura, 2)
    limite_eventos = (caixa.bottom - y - 8) // (pequena.get_linesize() + 2)
    if outros and limite_eventos > 0:
        desenhar_linhas(tela, outros, x, y + 2, pequena, SECUNDARIO, largura, limite_eventos)

    dica = "Inicie a simulação para acompanhar as decisões por rodada." if demonstracao else (
        "Em Opções, abra Auditoria para ver os passos desta rodada em ordem."
    )
    ajuda.append((caixa, dica))


def desenhar_painel(tela, fontes, quadro, ultimo, primeiro_chamado, ajuda, demonstracao):
    grande, titulo, normal, pequena, _ = fontes
    x = PAINEL + 12
    largura = LARGURA_PAINEL - 24
    if demonstracao:
        titulo_rodada = "Antes da simulação"
        situacao = f"{len(quadro.chamados)} chamados configurados"
        dica_tempo = "Esta é a configuração do cenário. As equipes ainda estão nas posições iniciais."
    else:
        titulo_rodada = f"Rodada {quadro.rodada} de {ultimo.rodada}"
        concluidos = sum(chamado.chegada is not None for chamado in quadro.chamados)
        situacao = f"{concluidos} de {len(ultimo.chamados)} chamados atendidos"
        dica_tempo = "Cada rodada é um passo do relógio da simulação. As equipes podem andar uma célula por rodada."
    desenhar_texto(tela, titulo_rodada, (PAINEL, 22), grande)
    desenhar_texto(tela, situacao, (PAINEL, 61), pequena, SECUNDARIO, LARGURA_PAINEL)
    ajuda.append((pygame.Rect(PAINEL, 22, LARGURA_PAINEL, 57), dica_tempo))

    desenhar_momento(tela, fontes, quadro, ultimo, ajuda, demonstracao)

    caixa_fila = pygame.Rect(PAINEL, 242, LARGURA_PAINEL, 64)
    pygame.draw.rect(tela, SUPERFICIE, caixa_fila, border_radius=9)
    titulo_fila = "Fila de espera" if demonstracao else f"Fila de espera · {len(quadro.fila)}"
    desenhar_texto(tela, titulo_fila, (x, 253), titulo)
    fila = formatar_fila(quadro.fila, normal, largura)
    if demonstracao:
        fila = "Cada chamado entra na rodada indicada"
    desenhar_texto(tela, fila, (x, 279), normal, SECUNDARIO, largura)
    ajuda.append((caixa_fila, "Chamados que aguardam equipe, da esquerda para a direita. O número após + indica outros chamados na fila."))
    desenhar_texto(tela, "Chamados", (PAINEL, 321), titulo)
    if len(quadro.chamados) > CHAMADOS_VISIVEIS:
        contador = f"{primeiro_chamado + 1}–{primeiro_chamado + CHAMADOS_VISIVEIS} de {len(quadro.chamados)} · role"
        desenhar_texto(tela, contador, (PAINEL + 127, 325), pequena, SECUNDARIO)
    ajuda.append((pygame.Rect(PAINEL, 317, LARGURA_PAINEL, 30),
                  "A lista mostra primeiro os chamados com equipe a caminho, depois a fila e os atendidos mais recentes. Role para ver os demais."))

    cores_equipes = {nome: CORES_LEGENDA[i % len(CORES_LEGENDA)] for i, nome in enumerate(sorted(quadro.equipes))}
    chamados = ordenar_chamados(quadro, demonstracao)[primeiro_chamado:primeiro_chamado + CHAMADOS_VISIVEIS]
    for i, chamado in enumerate(chamados):
        cor, estado = estado_chamado(chamado, quadro.rodada, cores_equipes)
        dica_estado = explicar_estado(chamado)
        if demonstracao:
            estado = f"Entra na rodada {chamado.entrada}"
            dica_estado = "Rodada em que o chamado entra no cenário e pode passar para a fila de espera."
        y = 349 + i * 65
        caixa = pygame.Rect(PAINEL, y, LARGURA_PAINEL, 60)
        pygame.draw.rect(tela, SUPERFICIE, caixa, border_radius=8)
        pygame.draw.rect(tela, cor, (PAINEL, y + 9, 3, 42), border_radius=2)
        prioridade = f"{chamado.prioridade}/10"
        largura_nota = normal.size(prioridade)[0]
        desenhar_texto(tela, f"{chamado.id} · {chamado.crime}", (x, y + 5), normal,
                       largura=largura - largura_nota - 12)
        desenhar_texto(tela, prioridade, (x + largura - largura_nota, y + 5), normal,
                       CORES_PRIORIDADE[chamado.nivel])
        detalhe = f"{chamado.local} · {chamado.nivel}"
        if chamado.prioridade_sugerida is not None:
            detalhe = f"Triagem · {chamado.motivo_prioridade.removesuffix(' no cenário')}"
        desenhar_texto(tela, detalhe, (x, y + 25), pequena, SECUNDARIO, largura)
        desenhar_texto(tela, estado, (x, y + 42), pequena, cor, largura)
        ajuda.append((caixa, f"{chamado.id} · {chamado.crime}. Local: {chamado.local}. Entrada na rodada {chamado.entrada}."))
        dica_prioridade = explicar_prioridade(chamado)
        ajuda.append((pygame.Rect(x + largura - largura_nota - 5, y + 3, largura_nota + 10, 22), dica_prioridade))
        if chamado.prioridade_sugerida is not None:
            ajuda.append((pygame.Rect(x, y + 25, min(largura, pequena.size(detalhe)[0]), 16), dica_prioridade))
        ajuda.append((pygame.Rect(x, y + 42, min(largura, pequena.size(estado)[0]), 18), dica_estado))

def desenhar(tela, fontes, quadros, indice, politica, reproduzindo, botoes, equipes,
             *, contexto=None, primeiro_chamado=0, demonstracao=False, ritmo=0, mapa=MAPA_PADRAO):
    grande, _, normal, pequena, fonte_marcador = fontes
    ajuda = []
    tela.fill(FUNDO)
    desenhar_texto(tela, "Despacho no mapa", (MARGEM, 22), grande)
    desenhar_texto(tela, contexto or politica, (MARGEM, 62), normal, SECUNDARIO, LARGURA * CELULA)
    desenhar_mapa(tela, pequena, fonte_marcador, quadros, indice, equipes, ajuda, demonstracao, mapa)
    desenhar_painel(tela, fontes, quadros[indice], quadros[-1], primeiro_chamado, ajuda, demonstracao)
    desenhar_texto(tela, "Passe o mouse sobre o mapa e os chamados para ver detalhes.",
                   (MARGEM, 638), pequena, SECUNDARIO)

    if demonstracao:
        desenhar_texto(tela, "Use Rodar comparação para acompanhar as equipes no mapa.",
                       (MARGEM, 572), normal, SECUNDARIO)
        return ajuda

    pygame.draw.line(tela, PAREDE, LINHA_TEMPO.midleft, LINHA_TEMPO.midright, 4)
    x = LINHA_TEMPO.left + round(indice / max(1, len(quadros) - 1) * (LINHA_TEMPO.width - 1))
    pygame.draw.line(tela, CHEGADA, LINHA_TEMPO.midleft, (x, LINHA_TEMPO.centery), 4)
    pygame.draw.circle(tela, CHEGADA, (x, LINHA_TEMPO.centery), 7)
    ajuda.append((LINHA_TEMPO, "Linha do tempo. Clique em um ponto para abrir a rodada correspondente."))
    for rect, tecla, rotulo in botoes:
        if tecla == pygame.K_SPACE and reproduzindo:
            rotulo = "Pausar"
        elif tecla == pygame.K_v:
            rotulo = f"Ritmo: {RITMOS[ritmo][0].lower()}"
        cor = CHEGADA if tecla == pygame.K_SPACE else BOTAO
        cor_texto = FUNDO if tecla == pygame.K_SPACE else TEXTO
        pygame.draw.rect(tela, cor, rect, border_radius=7)
        rotulo_renderizado = normal.render(rotulo, True, cor_texto)
        tela.blit(rotulo_renderizado, rotulo_renderizado.get_rect(center=rect.center))
        ajuda.append((rect, AJUDA_BOTOES[tecla]))
    return ajuda


def coordenadas_replay(posicao, area):
    x, y = posicao
    return ((x - area.left) * LARGURA_JANELA / area.width,
            (y - area.top) * ALTURA_JANELA / area.height)


class Reproducao:
    """Controla as rodadas em uma superfície fornecida pela interface."""

    def __init__(self, quadros, fifo=False, equipes=(), *, contexto=None, rodada_inicial=0,
                 reproduzindo=False, demonstracao=False, mapa=MAPA_PADRAO, controles_simples=False):
        if not quadros:
            raise ValueError("Informe pelo menos um quadro para a reprodução.")
        self.quadros = quadros
        self.equipes = equipes
        self.mapa = mapa
        self.contexto = contexto
        self.politica = "Ordem de chegada (FIFO)" if fifo else "Prioridade da ocorrência"
        self.demonstracao = demonstracao
        self.ultimo = len(quadros) - 1
        self.ritmo = 0
        self.intervalo_ms = RITMOS[self.ritmo][1]
        self.indice = next((i for i, quadro in enumerate(quadros) if quadro.rodada >= rodada_inicial), self.ultimo)
        self.reproduzindo = reproduzindo and not demonstracao and self.indice < self.ultimo
        self.decorrido = 0
        self.primeiro_chamado = 0
        pygame.font.init()
        fonte = pygame.font.match_font("dejavusans,segoeui,arial")
        self.fontes = tuple(pygame.font.Font(fonte, tamanho) for tamanho in (28, 18, 15, 13, 10))
        controles = (
            (0, 70, pygame.K_HOME, "Início"),
            (80, 94, pygame.K_LEFT, "Anterior"),
            (184, 120, pygame.K_SPACE, "Reproduzir"),
            (314, 92, pygame.K_RIGHT, "Próxima"),
            (416, 66, pygame.K_END, "Fim"),
            (492, 148, pygame.K_v, "Ritmo"),
        )
        if controles_simples:
            controles = (
                (0, 94, pygame.K_LEFT, "Anterior"),
                (104, 120, pygame.K_SPACE, "Reproduzir"),
                (234, 92, pygame.K_RIGHT, "Próxima"),
            )
        self.botoes = [
            (pygame.Rect(MARGEM + deslocamento, 585, largura, 38), tecla, rotulo)
            for deslocamento, largura, tecla, rotulo in controles
        ]

    @property
    def quadro(self):
        return self.quadros[self.indice]

    def desenhar(self, superficie):
        """Desenha no tamanho lógico do replay e devolve os alvos de ajuda."""
        return desenhar(superficie, self.fontes, self.quadros, self.indice, self.politica, self.reproduzindo,
                        self.botoes, self.equipes, contexto=self.contexto, primeiro_chamado=self.primeiro_chamado,
                        demonstracao=self.demonstracao, ritmo=self.ritmo, mapa=self.mapa)

    def rolar(self, delta):
        limite = max(0, len(self.quadro.chamados) - CHAMADOS_VISIVEIS)
        self.primeiro_chamado = max(0, min(limite, self.primeiro_chamado - delta))
        if delta and limite:
            self.reproduzindo = False

    def selecionar(self, indice):
        self.indice = max(0, min(self.ultimo, indice))
        self.reproduzindo = False
        self.decorrido = 0
        self.rolar(0)

    def atualizar(self, intervalo_ms):
        if self.reproduzindo:
            self.decorrido += intervalo_ms
            if self.decorrido >= self.intervalo_ms:
                self.indice = min(self.ultimo, self.indice + 1)
                self.decorrido = 0
                self.reproduzindo = self.indice < self.ultimo
                self.rolar(0)

    def tecla(self, tecla):
        if self.demonstracao:
            return False
        if tecla in (pygame.K_LEFT, pygame.K_RIGHT):
            passo = 1 if tecla == pygame.K_RIGHT else -1
            self.selecionar(self.indice + passo)
        elif tecla in (pygame.K_HOME, pygame.K_END):
            self.selecionar(0 if tecla == pygame.K_HOME else self.ultimo)
        elif tecla == pygame.K_v:
            self.ritmo = (self.ritmo + 1) % len(RITMOS)
            self.intervalo_ms = RITMOS[self.ritmo][1]
            self.decorrido = 0
        elif tecla == pygame.K_SPACE:
            if self.indice == self.ultimo and not self.reproduzindo:
                self.selecionar(0)
            self.reproduzindo = not self.reproduzindo and self.ultimo > 0
            if self.reproduzindo:
                self.primeiro_chamado = 0
            self.decorrido = 0
        else:
            return False
        return True

    def clicar(self, ponto):
        if self.demonstracao:
            return False
        if LINHA_TEMPO.collidepoint(ponto):
            fracao = (ponto[0] - LINHA_TEMPO.left) / (LINHA_TEMPO.width - 1)
            self.selecionar(round(fracao * self.ultimo))
            return True
        tecla = next((atalho for rect, atalho, _ in self.botoes if rect.collidepoint(ponto)), None)
        return self.tecla(tecla)


def exibir(quadros, fifo=False, equipes=(), *, contexto=None, rodada_inicial=0, voltar_ao_painel=False,
           mapa=MAPA_PADRAO):
    """Reproduz o histórico. Retorna True ao voltar e False ao fechar a janela."""
    if not quadros:
        return True

    pygame.display.init()
    pygame.font.init()
    titulos = pygame.display.get_caption()
    titulo_anterior = titulos[0] if titulos else ""
    try:
        if not voltar_ao_painel or pygame.display.get_surface() is None:
            pygame.display.set_mode((LARGURA_JANELA, ALTURA_JANELA))
        pintura = pygame.Surface((LARGURA_JANELA, ALTURA_JANELA))
        pygame.display.set_caption("Reprodução do despacho")
        relogio = pygame.time.Clock()
        replay = Reproducao(quadros, fifo, equipes, contexto=contexto, rodada_inicial=rodada_inicial, mapa=mapa)
        ajuda = AjudaMouse()
        rotulo_saida = "Voltar à comparação" if voltar_ao_painel else "Fechar replay"
        botao_saida = pygame.Rect(LARGURA_JANELA - MARGEM - 185, 638, 185, 29)
        replay.botoes.append((botao_saida, pygame.K_ESCAPE, rotulo_saida))

        while True:
            intervalo = relogio.tick(30)
            tela = pygame.display.get_surface()
            area = pintura.get_rect().fit(tela.get_rect())
            for evento in pygame.event.get():
                if evento.type == pygame.QUIT:
                    return False
                if evento.type == pygame.KEYDOWN:
                    if evento.key == pygame.K_ESCAPE:
                        return True
                    replay.tecla(evento.key)
                elif evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
                    ponto = coordenadas_replay(evento.pos, area)
                    if botao_saida.collidepoint(ponto):
                        return True
                    replay.clicar(ponto)
                elif evento.type == pygame.MOUSEWHEEL:
                    replay.rolar(evento.y)

            replay.atualizar(intervalo)
            alvos = replay.desenhar(pintura)
            ajuda.desenhar(pintura, coordenadas_replay(pygame.mouse.get_pos(), area), alvos)
            tela.fill(FUNDO)
            imagem = pintura if area.size == pintura.get_size() else pygame.transform.smoothscale(pintura, area.size)
            tela.blit(imagem, area)
            pygame.display.flip()
    finally:
        if voltar_ao_painel:
            pygame.display.set_caption(titulo_anterior)
        else:
            pygame.quit()
