"""Dicas exibidas ao manter o mouse sobre um elemento da interface."""

import pygame


class AjudaMouse:
    def __init__(self):
        fonte = pygame.font.match_font(("segoeui", "arial", "dejavusans"))
        self.fonte = pygame.font.Font(fonte, 16)
        self.texto = None
        self.desde = 0

    def desenhar(self, tela, posicao, alvos):
        texto = next((texto for area, texto in reversed(alvos) if area.collidepoint(posicao)), None)
        agora = pygame.time.get_ticks()
        if texto != self.texto:
            self.texto = texto
            self.desde = agora
        if not texto or agora - self.desde < 400:
            return

        linhas = []
        linha = ""
        for palavra in texto.split():
            candidata = f"{linha} {palavra}".strip()
            if linha and self.fonte.size(candidata)[0] > 310:
                linhas.append(linha)
                linha = palavra
            else:
                linha = candidata
        linhas.append(linha)

        x, y = posicao
        espacamento = self.fonte.get_linesize()
        largura = max(self.fonte.size(linha)[0] for linha in linhas) + 24
        altura = len(linhas) * espacamento + 18
        topo = y + 20 if y + altura + 28 <= tela.get_height() else y - altura - 9
        caixa = pygame.Rect(x + 14, topo, largura, altura)
        caixa.clamp_ip(tela.get_rect().inflate(-12, -12))

        pygame.draw.rect(tela, "#e7f0ff", caixa, border_radius=8)
        pygame.draw.rect(tela, "#6b91b9", caixa, width=1, border_radius=8)
        for indice, linha in enumerate(linhas):
            imagem = self.fonte.render(linha, True, "#122137")
            tela.blit(imagem, (caixa.x + 12, caixa.y + 9 + indice * espacamento))
