"""Mostra o que a base de ocorrências fornece ao cenário simulado."""

from dataclasses import dataclass
from pathlib import Path

import pygame

from .tela_experimentos import AZUL, CONTORNO, DESTAQUE, FUNDO, SECUNDARIO, VERMELHO, TelaExperimentos


@dataclass(frozen=True)
class EstadoBase:
    arquivo: str = ""
    total: int | None = None
    categorias: tuple[tuple[str, int, str | None], ...] = ()
    ocupado: bool = False
    simulando: bool = False
    erro: str = ""
    status: str = ""
    quantidade_chamados: int = 20


class TelaBase(TelaExperimentos):
    def desenhar(self, tela, estado, mouse):
        tela.fill(FUNDO)
        self.alvos_ajuda.clear()
        alvos = {}
        self.texto(tela, "Base de ocorrências", 32, 24, "titulo")
        self.texto(tela, "O CSV é lido neste computador.",
                   33, 67, "normal", SECUNDARIO)
        self.arquivo(tela, estado, alvos, mouse)
        self.categorias(tela, estado)
        self.uso_no_cenario(tela, estado)
        if estado.erro or estado.status:
            self.texto(tela, estado.erro or estado.status, 32, 648, "pequena",
                       VERMELHO if estado.erro else SECUNDARIO, largura=1056)
        return alvos

    def arquivo(self, tela, estado, alvos, mouse):
        self.cartao(tela, (32, 106, 1056, 80))
        self.texto(tela, "Arquivo selecionado", 52, 122, "botao", SECUNDARIO)
        nome = Path(estado.arquivo).name if estado.arquivo else "Selecione um CSV ou CSV compactado"
        self.texto(tela, nome, 52, 147, "normal", largura=475)
        self.ajuda((51, 118, 479, 54), "Arquivo escolhido para contar tipos e locais de ocorrências.")

        if estado.total is not None and not estado.ocupado:
            total = f"{estado.total:,}".replace(",", ".")
            self.texto(tela, total, 563, 119, "destaque", AZUL)
            self.texto(tela, "registros lidos", 563, 148, "pequena", SECUNDARIO)
            self.ajuda((553, 117, 218, 57), "Quantidade de linhas de dados lidas no CSV, sem contar o cabeçalho.")

        rotulo = "Lendo arquivo…" if estado.ocupado else "Escolher arquivo"
        self.botao(tela, alvos, mouse, "escolher_base", rotulo, (856, 124, 212, 42),
                   primario=not estado.categorias, habilitado=not (estado.ocupado or estado.simulando),
                   ajuda="Seleciona a base local no formato CSV ou CSV.GZ.")

    def categorias(self, tela, estado):
        self.cartao(tela, (32, 202, 1056, 286))
        self.texto(tela, "Tipos mais frequentes", 52, 224, "secao")
        self.texto(tela, "Tipo de ocorrência (crime)", 52, 265, "botao", SECUNDARIO)
        self.texto(tela, "Registros", 601, 265, "botao", SECUNDARIO)
        self.texto(tela, "Categoria de local mais comum (local)", 742, 265, "botao", SECUNDARIO)
        self.ajuda((52, 261, 520, 29), "O campo crime do CSV fornece os tipos usados no cenário.")
        self.ajuda((584, 261, 145, 29), "Número de linhas do CSV com esse tipo de ocorrência.")
        self.ajuda((730, 261, 338, 29), "Categoria de local mais frequente entre os locais informados nesse tipo.")

        if estado.ocupado or not estado.categorias:
            mensagem = ("Contando os tipos e os locais…" if estado.ocupado
                        else "Escolha o arquivo para preencher a tabela.")
            self.texto(tela, mensagem, 560, 365, "normal", SECUNDARIO, central=True)
            return

        for indice, (crime, registros, local) in enumerate(estado.categorias[:4]):
            y = 295 + 43 * indice
            caixa = pygame.Rect(48, y, 1024, 38)
            pygame.draw.rect(tela, "#18263b" if indice % 2 else "#141f32", caixa, border_radius=6)
            quantidade = f"{registros:,}".replace(",", ".")
            lugar = local or "Sem local informado"
            self.texto(tela, crime, 60, y + 9, "normal", largura=511)
            self.texto(tela, quantidade, 601, y + 9, "normal", AZUL)
            self.texto(tela, lugar, 742, y + 9, "normal", largura=314)
            dica_local = f"O cadastro simulado usa {local.lower()} como local." if local else "A base não informa um local para esse tipo."
            self.ajuda(caixa, f"{crime}. {quantidade} registros. {dica_local}")

    def uso_no_cenario(self, tela, estado):
        caixa = pygame.Rect(32, 506, 1056, 122)
        pygame.draw.rect(tela, DESTAQUE, caixa, border_radius=14)
        pygame.draw.rect(tela, CONTORNO, caixa, width=1, border_radius=14)
        self.texto(tela, "O que entra na simulação", 52, 524, "secao")
        self.texto(tela, f"As contagens orientam os tipos e locais dos {estado.quantidade_chamados} chamados fictícios.",
                   52, 555, "normal", SECUNDARIO, largura=986)
        self.texto(tela, "Posições no mapa, rodadas de entrada e prioridades são simuladas.",
                   52, 577, "normal", SECUNDARIO, largura=986)
        self.texto(tela, "Os demais campos do CSV ficam fora do cenário e dos relatórios.",
                   52, 603, "pequena", AZUL, largura=986)
        self.ajuda((51, 522, 1000, 99), "O programa conta os tipos da coluna crime e usa categorias de local, como casa, "
                   "para montar os chamados da simulação.")
