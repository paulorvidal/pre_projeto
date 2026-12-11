import pygame

from .cenario_apresentacao import MAX_ALTURA, MAX_CHAMADOS, MAX_LARGURA, MIN_ALTURA, MIN_LARGURA, validar_parametros
from .tela_experimentos import AZUL, CONTORNO, FUNDO, SECUNDARIO, VERMELHO, TelaExperimentos


CAMPOS_CENARIO = {
    "quantidade_chamados": "Chamados",
    "largura": "Colunas",
    "altura": "Linhas",
    "quantidade_paredes": "Paredes",
}
AJUDA_CAMPOS = (
    "Total de ocorrências fictícias que vão entrar na fila.",
    "Quantidade de células da esquerda para a direita.",
    "Quantidade de células de cima para baixo.",
    "Células bloqueadas. O sorteio mantém todas as células livres conectadas.",
)


def ler_parametros(campos):
    numeros = {}
    for chave, nome in CAMPOS_CENARIO.items():
        try:
            numeros[chave] = int(campos[chave])
        except (KeyError, TypeError, ValueError) as erro:
            raise ValueError(f"Preencha o campo {nome.lower()} com um número inteiro.") from erro
    validar_parametros(**numeros)
    return numeros


class TelaConfiguracao(TelaExperimentos):
    def abrir(self, parametros):
        self.valores = {chave: str(parametros[chave]) for chave in CAMPOS_CENARIO}
        self.focar("quantidade_chamados")

    def focar(self, chave):
        self.foco = chave
        self.selecionado = True

    def digitar(self, texto):
        if texto.isascii() and texto.isdecimal():
            atual = "" if self.selecionado else self.valores[self.foco]
            self.valores[self.foco] = (atual + texto)[:6]
            self.selecionado = False

    def teclar(self, tecla, modificadores):
        if tecla == pygame.K_TAB:
            campos = tuple(CAMPOS_CENARIO)
            passo = -1 if modificadores & pygame.KMOD_SHIFT else 1
            self.focar(campos[(campos.index(self.foco) + passo) % len(campos)])
        elif tecla in (pygame.K_BACKSPACE, pygame.K_DELETE):
            self.valores[self.foco] = "" if self.selecionado else self.valores[self.foco][:-1]
            self.selecionado = False
        elif tecla == pygame.K_a and modificadores & pygame.KMOD_CTRL:
            self.selecionado = True

    def desenhar(self, tela, mouse, *, erro="", ocupado=False, tem_resultado=False, tem_decisao=False):
        tela.fill(FUNDO)
        self.alvos_ajuda.clear()
        alvos = {}
        self.texto(tela, "Opções da simulação", 32, 24, "titulo")
        self.texto(tela, "Os ajustes valem para as duas filas.",
                   32, 72, "normal", SECUNDARIO)
        self.cartao(tela, (32, 116, 1056, 247))

        colunas = int(self.valores["largura"] or 0)
        linhas = int(self.valores["altura"] or 0)
        grades_validas = MIN_LARGURA <= colunas <= MAX_LARGURA and MIN_ALTURA <= linhas <= MAX_ALTURA
        limite_paredes = f"0 a {colunas * linhas - 2}" if grades_validas else "Depende de colunas e linhas"
        limites = (f"1 a {MAX_CHAMADOS}", f"{MIN_LARGURA} a {MAX_LARGURA}",
                   f"{MIN_ALTURA} a {MAX_ALTURA}", limite_paredes)
        for indice, (chave, nome) in enumerate(CAMPOS_CENARIO.items()):
            x = 56 + 253 * indice
            caixa = pygame.Rect(x, 176, 225, 50)
            tem_foco = chave == self.foco
            self.texto(tela, nome, x, 148, "botao")
            pygame.draw.rect(tela, FUNDO, caixa, border_radius=6)
            pygame.draw.rect(tela, AZUL if tem_foco else CONTORNO, caixa, width=1, border_radius=6)
            valor = self.valores[chave]
            largura_valor = self.fontes["destaque"].size(valor)[0]
            if tem_foco and self.selecionado and valor:
                pygame.draw.rect(tela, "#27527c", (x + 11, 188, largura_valor + 6, 26), border_radius=3)
            self.texto(tela, valor, x + 14, 190, "destaque")
            if tem_foco and (not self.selecionado or not valor):
                cursor = x + 14 + largura_valor
                pygame.draw.line(tela, AZUL, (cursor, 190), (cursor, 212))
            self.texto(tela, limites[indice], x, 235, "pequena", SECUNDARIO)
            self.ajuda((x, 144, 225, 23), AJUDA_CAMPOS[indice])
            alvos[chave] = caixa

        if erro:
            self.texto(tela, erro, 56, 305, "normal", VERMELHO, largura=770)
        else:
            self.texto(tela, "Cenários maiores podem levar alguns minutos.", 56, 305, "normal", SECUNDARIO)
        self.botao(tela, alvos, mouse, "rodar", "Rodar com estes ajustes", (855, 292, 209, 44),
                   primario=True, habilitado=not ocupado)
        self.botao(tela, alvos, mouse, "base", "Dados da base", (32, 391, 142, 38),
                   ajuda="Veja os tipos e locais usados e escolha o arquivo CSV.")
        self.botao(tela, alvos, mouse, "auditoria", "Auditoria", (185, 391, 112, 38),
                   habilitado=tem_resultado, ajuda="Consulte os passos registrados por rodada.")
        self.botao(tela, alvos, mouse, "decisao", "Ver decisão no mapa", (308, 391, 173, 38),
                   habilitado=tem_resultado and tem_decisao,
                   ajuda="Mostra uma rodada em que o despachante enviou ou aguardou uma equipe.")
        return alvos
