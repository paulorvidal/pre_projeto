"""Interface do painel de comparação de despachos."""

from dataclasses import dataclass

import pygame


TAMANHO_TELA = (1120, 690)
FUNDO = "#101929"
SUPERFICIE = "#162237"
DESTAQUE = "#192e44"
CONTORNO = "#2c405c"
TEXTO = "#f3f7fd"
SECUNDARIO = "#aabbd2"
AZUL = "#9cceff"
VERDE = "#9ce5bd"
VERMELHO = "#ffb6bd"
PRIMARIO = "#2764a4"

MODOS = (
    ("fila", "Quem vai primeiro?", "Compara tratar os chamados por ordem de chegada ou por prioridade."),
    ("equipe", "Qual equipe vai?", "Compara enviar uma equipe livre ou aguardar outra que pode chegar antes."),
    ("triagem", "Como a prioridade muda?", "Compara a prioridade do cadastro com a sugestão de uma regra da simulação."),
)
CENARIOS = (
    ("original", "Original", "O chamado crítico entra na rodada 1. Os demais chamados entram na rodada 0."),
    ("simultaneo", "Simultâneo", "Os quatro chamados entram juntos na rodada 0."),
)
REGRAS_FIXAS = {
    "fila": ("Mesma regra de equipe", (
        ("Pode aguardar", "O despachante pode esperar se a equipe ocupada puder chegar antes e a prioridade permitir."),
        ("Somente livres", "A equipe é escolhida entre as que podem sair naquele momento."),
    )),
    "equipe": ("Mesma ordem de fila", (
        ("Por prioridade", "Os chamados de maior prioridade passam à frente."),
        ("Por chegada", "Os chamados entram na fila pela ordem em que são registrados."),
    )),
}
AJUDA_RODADAS = "Rodada é uma unidade de tempo da simulação. Uma equipe pode avançar uma casa por rodada."
AJUDA_TEMPO = "Tempo de resposta é o total de rodadas entre o registro do chamado e a chegada da equipe."
AJUDA_DIFERENCA = "A diferença compara a segunda coluna com a primeira. Antes significa menor tempo de resposta."


@dataclass(frozen=True)
class LinhaResultado:
    chamado: str
    tipo: str
    a: int | None
    b: int | None


@dataclass(frozen=True)
class EstadoTela:
    modo: str = "fila"
    cenario: str = "original"
    opcao: int = 0
    rotulos: tuple[str, str] = ("Em ordem de chegada", "Por prioridade")
    linhas: tuple[LinhaResultado, ...] = ()
    destaque: str = ""
    resumo: str = ""
    status: str = ""
    ocupado: bool = False
    progresso: tuple[int, int] | None = None
    replays: tuple[bool, bool] = (False, False)
    todos_prontos: bool = False
    erro: str = ""
    ajustes: bool = False


class TelaExperimentos:
    def __init__(self):
        fonte = pygame.font.match_font(("segoeui", "arial", "dejavusans"))
        self.fontes = {}
        self.alvos_ajuda: list[tuple[pygame.Rect, str]] = []
        for nome, tamanho, negrito in (
            ("titulo", 34, True), ("secao", 21, True), ("destaque", 19, True),
            ("normal", 16, False), ("botao", 15, True), ("pequena", 14, False),
        ):
            self.fontes[nome] = pygame.font.Font(fonte, tamanho)
            self.fontes[nome].set_bold(negrito)

    def texto(self, tela, conteudo, x, y, estilo="normal", cor=TEXTO, *, largura=None, central=False):
        fonte = self.fontes[estilo]
        if largura is not None and fonte.size(conteudo)[0] > largura:
            while conteudo and fonte.size(conteudo + "…")[0] > largura:
                conteudo = conteudo[:-1]
            conteudo = conteudo.rstrip() + "…"
        imagem = fonte.render(conteudo, True, cor)
        tela.blit(imagem, (x - imagem.get_width() // 2 if central else x, y))

    def linhas_texto(self, tela, texto, x, y, largura, estilo="normal", limite=2):
        fonte = self.fontes[estilo]
        paragrafo = texto.split()
        linha = ""
        for palavra in paragrafo:
            nova = f"{linha} {palavra}".strip()
            if linha and fonte.size(nova)[0] > largura and limite > 1:
                self.texto(tela, linha, x, y, estilo, SECUNDARIO, largura=largura)
                y += fonte.get_linesize() + 1
                limite -= 1
                linha = palavra
            else:
                linha = nova
        if linha:
            self.texto(tela, linha, x, y, estilo, SECUNDARIO, largura=largura)

    def ajuda(self, caixa, descricao):
        self.alvos_ajuda.append((pygame.Rect(caixa), descricao))

    def botao(self, tela, alvos, mouse, id_botao, rotulo, caixa, *,
              ativo=False, habilitado=True, primario=False, ajuda=None):
        caixa = pygame.Rect(caixa)
        if habilitado:
            alvos[id_botao] = caixa
        if ajuda:
            self.ajuda(caixa, ajuda)
        hover = habilitado and caixa.collidepoint(mouse)
        if not habilitado:
            fundo, borda, texto = "#18263a", "#344760", SECUNDARIO
        elif primario:
            fundo, borda, texto = ("#3475ba" if hover else PRIMARIO), "#528bc6", TEXTO
        elif ativo:
            fundo, borda, texto = ("#244a71" if hover else "#213e60"), "#638fc0", TEXTO
        else:
            fundo, borda, texto = ("#233953" if hover else "#19283d"), CONTORNO, TEXTO
        pygame.draw.rect(tela, fundo, caixa, border_radius=8)
        pygame.draw.rect(tela, borda, caixa, width=1, border_radius=8)
        altura = self.fontes["botao"].get_height()
        self.texto(tela, rotulo, caixa.centerx, caixa.centery - altura // 2, "botao", texto,
                   largura=caixa.width - 16, central=True)

    def cartao(self, tela, caixa):
        pygame.draw.rect(tela, SUPERFICIE, caixa, border_radius=14)
        pygame.draw.rect(tela, CONTORNO, caixa, width=1, border_radius=14)

    def configuracao(self, tela, estado, alvos, mouse):
        self.cartao(tela, (32, 150, 300, 462))
        self.texto(tela, "O que muda", 52, 173, "secao")
        mudanca = {
            "fila": "Quem passa à frente na fila de chamados.",
            "equipe": "A escolha entre enviar uma equipe agora ou esperar.",
            "triagem": "A prioridade usada para ordenar os chamados.",
        }[estado.modo]
        self.linhas_texto(tela, mudanca, 52, 207, 250)

        if estado.modo == "triagem":
            self.texto(tela, "Cenário de triagem", 52, 271, "botao")
            self.linhas_texto(tela, "O chamado OC003 relata uma situação em andamento.", 52, 299, 250)
            self.ajuda((52, 267, 250, 69),
                       "Cenário fictício que usa o mesmo relato para comparar a prioridade cadastrada e a sugerida.")
        else:
            self.ajustes_comparacao(tela, estado, alvos, mouse)

        executar = "Refazer comparação" if all(estado.replays) else "Comparar tempos"
        dica = "Roda as duas versões da simulação com os mesmos chamados."
        if estado.ocupado:
            executar = "Comparando…"
            dica = "Aguarde as simulações em andamento para iniciar uma nova comparação."
        self.botao(tela, alvos, mouse, "comparar", executar, (52, 530, 260, 44),
                   primario=True, habilitado=not estado.ocupado, ajuda=dica)

    def ajustes_comparacao(self, tela, estado, alvos, mouse):
        titulo, opcoes = REGRAS_FIXAS[estado.modo]
        self.texto(tela, "Cenário das duas simulações", 52, 269, "botao")
        self.texto(tela, titulo, 52, 353, "botao")

        if estado.ajustes:
            self.ajuda((52, 266, 250, 26), "O cenário mantém os mesmos chamados e o mesmo mapa nas duas simulações.")
            self.ajuda((52, 350, 250, 26), "A mesma regra é aplicada às duas condições para testar uma mudança de cada vez.")
            for i, (chave, nome, ajuda) in enumerate(CENARIOS):
                self.botao(tela, alvos, mouse, f"cenario_{chave}", nome,
                           (52 + i * 131, 295, 129, 38), ativo=chave == estado.cenario, ajuda=ajuda)
            for i, (nome, ajuda) in enumerate(opcoes):
                self.botao(tela, alvos, mouse, f"opcao_{i}", nome, (52 + i * 131, 378, 129, 38),
                           ativo=i == estado.opcao, ajuda=ajuda)
        else:
            _, nome, ajuda = next(cenario for cenario in CENARIOS if cenario[0] == estado.cenario)
            self.texto(tela, nome, 52, 305, "normal", SECUNDARIO)
            self.ajuda((52, 266, 250, 64), ajuda)

            nome, ajuda = opcoes[estado.opcao]
            self.texto(tela, nome, 52, 388, "normal", SECUNDARIO)
            self.ajuda((52, 350, 250, 58), ajuda)

        rotulo = "Fechar ajustes" if estado.ajustes else "Ajustar cenário e regra"
        self.botao(tela, alvos, mouse, "ajustes", rotulo, (52, 441, 260, 38),
                   ajuda="Mostra ou esconde o cenário escolhido e a regra que permanece igual nas duas simulações.")

    def resultados(self, tela, estado, alvos, mouse):
        self.cartao(tela, (352, 150, 736, 462))
        self.texto(tela, "Tempo para a equipe chegar", 374, 173, "secao")
        self.texto(tela, "Em rodadas, desde o registro do chamado", 374, 202, "pequena", SECUNDARIO)
        self.ajuda((374, 172, 692, 26), AJUDA_TEMPO)
        self.ajuda((374, 201, 692, 23), AJUDA_RODADAS)

        colunas = (663, 824)
        self.texto(tela, "Chamado", 384, 231, "botao", SECUNDARIO)
        self.ajuda((374, 228, 178, 26), "Identificador e tipo de cada ocorrência fictícia.")
        dicas = {
            "fila": ("Os chamados passam pela fila por ordem de registro.",
                     "Os chamados de maior prioridade passam à frente."),
            "equipe": ("O despachante escolhe uma equipe que pode sair no momento.",
                       "O despachante pode aguardar uma equipe ocupada com melhor previsão de chegada."),
            "triagem": ("Usa a prioridade cadastrada no cenário.",
                        "A sugestão, quando disponível, afeta a posição na fila e a decisão de aguardar."),
        }[estado.modo]
        for x, rotulo, dica in zip(colunas, estado.rotulos, dicas):
            self.texto(tela, rotulo, x, 231, "botao", SECUNDARIO, largura=160, central=True)
            self.ajuda((x - 80, 228, 160, 26), dica)
        self.texto(tela, "Quanto mudou", 985, 231, "botao", SECUNDARIO, central=True)
        self.ajuda((905, 228, 161, 26), AJUDA_DIFERENCA)

        if estado.linhas:
            self.tempo_por_chamado(tela, estado, colunas)
        else:
            pygame.draw.rect(tela, "#141f32", (374, 255, 692, 172), border_radius=8)
            mensagem = "Calculando os tempos de chegada…" if estado.ocupado else "Clique em Comparar tempos para ver os resultados."
            self.texto(tela, mensagem, 720, 330, "normal", SECUNDARIO, central=True)

        if estado.destaque or estado.resumo:
            pygame.draw.rect(tela, DESTAQUE, (374, 437, 692, 87), border_radius=8)
            pygame.draw.rect(tela, AZUL, (374, 444, 3, 72), border_radius=2)
            self.texto(tela, estado.destaque, 388, 447, "destaque", largura=660)
            self.linhas_texto(tela, estado.resumo, 388, 473, 660, "pequena")
            self.ajuda((374, 437, 692, 87), "O destaque explica um efeito observado neste cenário simulado.")

        for i, (letra, rotulo) in enumerate(zip("ab", estado.rotulos)):
            disponivel = estado.replays[i]
            dica = (f"Abre o mapa da condição {rotulo.lower()}, perto da rodada da decisão."
                    if disponivel else "Faça a comparação para habilitar o mapa desta simulação.")
            self.botao(tela, alvos, mouse, f"replay_{letra}", f"Ver simulação · {rotulo}",
                       (374 + i * 352, 551, 340, 40), habilitado=disponivel, ajuda=dica)

    def tempo_por_chamado(self, tela, estado, colunas):
        maximo = max((valor for linha in estado.linhas for valor in (linha.a, linha.b) if valor is not None), default=1)
        padrao = "OC004" if estado.modo == "fila" else "OC003"
        foco = next((linha.chamado for linha in estado.linhas if estado.destaque.startswith(linha.chamado)), padrao)
        for i, linha in enumerate(estado.linhas[:4]):
            y = 255 + 43 * i
            if linha.chamado == foco:
                fundo = DESTAQUE
            else:
                fundo = "#18263b" if i % 2 else "#141f32"
            pygame.draw.rect(tela, fundo, (374, y, 692, 40), border_radius=6)
            self.texto(tela, linha.chamado, 384, y + 10, "botao",
                       AZUL if linha.chamado == foco else TEXTO, largura=65)
            self.texto(tela, linha.tipo, 444, y + 11, "pequena", SECUNDARIO, largura=136)
            self.ajuda((374, y, 207, 40), f"{linha.chamado} identifica o chamado fictício do tipo {linha.tipo.lower()}.")

            for x, tempo, cor, rotulo in zip(colunas, (linha.a, linha.b), ("#7591b4", "#77b6fb"), estado.rotulos):
                self.texto(tela, "—" if tempo is None else str(tempo), x, y + 4, "botao", central=True)
                pygame.draw.rect(tela, "#293b54", (x - 45, y + 30, 90, 3), border_radius=1)
                if tempo:
                    pygame.draw.rect(tela, cor, (x - 45, y + 30, max(2, round(tempo * 90 / maximo)), 3), border_radius=1)
                dica = "Aguardando o resultado desta simulação."
                if tempo is not None:
                    unidade = "rodada" if tempo == 1 else "rodadas"
                    dica = f"{rotulo}. {tempo} {unidade} do registro de {linha.chamado} até a chegada da equipe."
                self.ajuda((x - 80, y, 160, 40), dica)

            if linha.a is not None and linha.b is not None:
                delta = linha.b - linha.a
                cor = VERDE if delta < 0 else VERMELHO if delta > 0 else SECUNDARIO
                diferenca = "Mesmo tempo"
                if delta:
                    unidade = "rodada" if abs(delta) == 1 else "rodadas"
                    direcao = "antes" if delta < 0 else "depois"
                    diferenca = f"{abs(delta)} {unidade} {direcao}"
                self.texto(tela, diferenca, 985, y + 10, "pequena", cor, central=True, largura=154)
                self.ajuda((905, y, 161, 40), f"{linha.chamado}. {diferenca} na segunda coluna em relação à primeira.")

    def rodape(self, tela, estado):
        if estado.progresso is not None:
            concluidas, total = estado.progresso
            progresso = max(0, min(1, concluidas / total)) if total else 0
            pygame.draw.rect(tela, CONTORNO, (32, 651, 205, 5), border_radius=3)
            if progresso:
                pygame.draw.rect(tela, AZUL, (32, 651, round(205 * progresso), 5), border_radius=3)
            self.texto(tela, f"{concluidas}/{total} simulações", 251, 643, "pequena", SECUNDARIO)
            x = 372
        else:
            x = 32
        if estado.erro or estado.status:
            self.texto(tela, estado.erro or estado.status, x, 643, "pequena",
                       VERMELHO if estado.erro else SECUNDARIO, largura=1088 - x)

    def desenhar(self, tela, estado, mouse):
        """Desenha a tela e devolve as regiões clicáveis dos controles habilitados."""
        tela.fill(FUNDO)
        self.alvos_ajuda.clear()
        self.texto(tela, "Comparar resultados", 32, 24, "titulo")
        self.texto(tela, "Escolha uma pergunta para ver o efeito no tempo de chegada.", 33, 67, "normal", SECUNDARIO)

        alvos = {}
        for i, (chave, rotulo, ajuda) in enumerate(MODOS):
            self.botao(tela, alvos, mouse, f"modo_{chave}", rotulo, (32 + i * 356, 97, 344, 38),
                       ativo=chave == estado.modo, ajuda=ajuda)

        self.configuracao(tela, estado, alvos, mouse)
        self.resultados(tela, estado, alvos, mouse)
        self.rodape(tela, estado)
        return alvos
