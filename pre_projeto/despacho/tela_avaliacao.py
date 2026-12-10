"""Matriz dos oito experimentos de despacho."""

from dataclasses import dataclass

import pygame

from .tela_experimentos import AZUL, DESTAQUE, FUNDO, SECUNDARIO, VERMELHO, TelaExperimentos


@dataclass(frozen=True)
class LinhaAvaliacao:
    chave: str
    cenario: str
    fila: str
    regra: str
    tempos: tuple[int | None, ...]
    estado: str
    erro: str = ""


class TelaAvaliacao(TelaExperimentos):
    def desenhar(self, tela, linhas, mouse):
        tela.fill(FUNDO)
        self.alvos_ajuda = []
        botoes = {}
        prontas = sum(linha.estado == "Concluído" for linha in linhas)
        self.texto(tela, "Avaliação do despacho", 32, 25, "titulo")
        self.texto(tela, f"{prontas} de 8 concluídos", 1000, 37, "destaque", AZUL, central=True)
        self.texto(tela, "O que muda o tempo entre registrar um chamado e a equipe chegar?", 33, 74, "normal", SECUNDARIO)
        self.texto(tela, "8 testes = 2 cenários × 2 ordens da fila × 2 regras de escolha da equipe", 33, 101, "normal")

        self.cartao(tela, (32, 141, 1056, 427))
        colunas = (
            (52, "Cenário", "Original: o crítico entra na rodada 1. Simultâneo: todos entram na rodada 0."),
            (235, "Ordem da fila", "Ordem de chegada atende primeiro os mais antigos. Prioridade começa pelo nível mais alto."),
            (403, "Escolha da equipe", "Somente livres: escolhe entre equipes disponíveis. Pode aguardar: pode esperar uma ocupada que chegue antes."),
            (565, "OC001", "Tempo desde o registro do chamado OC001 até a chegada da equipe, em rodadas."),
            (653, "OC002", "Tempo de resposta do chamado OC002, em rodadas."),
            (741, "OC003", "Tempo de resposta do chamado OC003, em rodadas."),
            (829, "OC004", "Tempo de resposta do chamado crítico OC004, em rodadas."),
            (934, "Situação", "Uma linha representa uma execução do simulador. Clique em uma execução concluída para ver o mapa."),
        )
        for indice, (x, rotulo, ajuda) in enumerate(colunas):
            largura = colunas[indice + 1][0] - x if indice < len(colunas) - 1 else 142
            self.texto(tela, rotulo, x, 161, "botao", AZUL if rotulo == "OC004" else SECUNDARIO)
            self.alvos_ajuda.append((pygame.Rect(x - 6, 151, largura, 35), ajuda))

        for indice, linha in enumerate(linhas):
            self.linha(tela, botoes, mouse, indice, linha)

        self.botao(tela, botoes, mouse, "comparacao", "Detalhar comparações", (32, 594, 198, 40),
                   ajuda="Abra o detalhamento por pergunta e compare dois modos lado a lado.")
        self.texto(tela, "Tempos em rodadas. Clique em uma execução concluída para ver o mapa.", 250, 605,
                   "pequena", SECUNDARIO)
        return botoes

    def linha(self, tela, botoes, mouse, indice, linha):
        y = 192 + indice * 45
        area = pygame.Rect(44, y, 1032, 40)
        concluida = linha.estado == "Concluído"
        fundo = "#19263b" if indice % 2 else "#141f32"
        if concluida and area.collidepoint(mouse):
            fundo = DESTAQUE
        pygame.draw.rect(tela, fundo, area, border_radius=6)
        if concluida:
            botoes[f"execucao_{linha.chave}"] = area
            ajuda = f"Abra a execução {linha.cenario}, fila {linha.fila.lower()} e regra {linha.regra.lower()}."
        else:
            ajuda = linha.erro or "Os tempos aparecem depois que esta execução termina."
        self.alvos_ajuda.append((area, ajuda))
        self.texto(tela, linha.cenario, 52, y + 11, "botao" if indice % 4 == 0 else "normal")
        self.texto(tela, linha.fila, 235, y + 11, "normal")
        self.texto(tela, linha.regra, 403, y + 11, "normal")
        for i, tempo in enumerate(linha.tempos):
            x = 565 + 88 * i
            valor = "—" if tempo is None else str(tempo)
            self.texto(tela, valor, x + 22, y + 11, "botao", AZUL if i == 3 else SECUNDARIO, central=True)
            if tempo is not None:
                self.alvos_ajuda.append((pygame.Rect(x - 6, y, 80, 40), f"OC00{i + 1} levou {tempo} rodadas até a chegada."))
        cor = VERMELHO if linha.erro else AZUL if concluida else SECUNDARIO
        self.texto(tela, linha.estado, 934, y + 11, "pequena", cor)
