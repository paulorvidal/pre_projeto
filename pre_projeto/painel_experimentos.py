"""Roda um cenário e usa a mesma execução no mapa e no dashboard."""

import argparse
import json
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sys import platform
from tempfile import NamedTemporaryFile, TemporaryDirectory, mkdtemp
from threading import Event

import pygame

from despacho.ajuda import AjudaMouse
from despacho.base_ocorrencias import ler_base
from despacho.cenario import carregar_cenario
from despacho.cenario_apresentacao import TOTAL_CHAMADOS, gerar_cenario_apresentacao
from despacho.dashboard import gerar_dashboard_execucao
from despacho.experimentos import Configuracao, Resultado, carregar_historico, carregar_linhas, executar
from despacho.tela_base import EstadoBase, TelaBase
from despacho.tela_experimentos import TAMANHO_TELA, TelaExperimentos
from despacho.visualizacao import ALTURA_JANELA, LARGURA_JANELA, Quadro, Reproducao


TITULO = "Simulação de despacho"
RESULTADOS_AVALIACAO = Path(__file__).resolve().parents[1] / "resultados"
PASTA_RESULTADOS = RESULTADOS_AVALIACAO / "visual" / "simulacao"
CABECALHO = 64
TAMANHO_JANELA = (TAMANHO_TELA[0], CABECALHO + TAMANHO_TELA[1])
AREA_MAPA = pygame.Rect((TAMANHO_JANELA[0] - LARGURA_JANELA) // 2, CABECALHO + 8,
                       LARGURA_JANELA, ALTURA_JANELA)


def localizar_base():
    downloads = Path.home() / "Downloads"
    candidatos = (
        downloads / "ocorrencias (1).csv.gz",
        downloads / "ocorrencias (1).csv" / "ocorrencias.csv",
        downloads / "ocorrencias.csv",
    )
    return next((arquivo for arquivo in candidatos if arquivo.is_file()), None)


def identificar_base(arquivo):
    if arquivo is None:
        return None
    dados = arquivo.stat()
    return [arquivo.name, dados.st_size, dados.st_mtime_ns]


def configuracao_da_execucao(pasta):
    return Configuracao("simulacao", "Fila por prioridade · triagem experimental", pasta / "cenario.json", triagem=True)


def gravar_referencia(destino, pasta, base):
    temporario = NamedTemporaryFile(mode="w", encoding="utf-8", dir=destino.parent, delete=False)
    caminho = Path(temporario.name)
    try:
        with temporario:
            json.dump({"pasta": pasta.name, "base": base}, temporario, ensure_ascii=False)
        caminho.replace(destino)
    finally:
        caminho.unlink(missing_ok=True)


class PainelSimulacao:
    def __init__(self, pasta_saida, arquivo_base):
        self.pasta_saida = Path(pasta_saida).resolve()
        self.referencia = self.pasta_saida / "ultima_execucao.json"
        self.arquivo_base = None
        self.perfil_base = None
        self.resultado = None
        self.reproducao = None
        self.indice_destaque = None
        self.pagina = "simulacao"
        self.executor = ThreadPoolExecutor(max_workers=2)
        self.cancelar = Event()
        self.leitura = None
        self.execucao = None
        self.relatorio = None
        self.dashboard_precisa_atualizar = False
        self.progresso = None
        self.erro_base = ""
        self.erro_execucao = ""
        self.erro_dashboard = ""

        arquivo_base = Path(arquivo_base) if arquivo_base is not None else None
        self.carregar_ultima_execucao(arquivo_base)
        if arquivo_base:
            self.importar_base(arquivo_base, preservar_resultado=True)
        elif self.dashboard_precisa_atualizar:
            self.gerar_dashboard()
        if self.reproducao is None:
            self.preparar_mapa()

    @property
    def caminho_dashboard(self):
        return self.resultado.csv.with_name("dashboard.html") if self.resultado else None

    def carregar_ultima_execucao(self, arquivo_base):
        try:
            dados = json.loads(self.referencia.read_text(encoding="utf-8"))
            nome = dados["pasta"]
            if not isinstance(nome, str) or not nome.startswith("execucao_") or Path(nome).name != nome:
                return
            if dados["base"] != identificar_base(arquivo_base):
                return
            pasta = self.pasta_saida / nome
            csv = pasta / "simulacao.csv"
            linhas = carregar_linhas(csv)
            quadros, equipes = carregar_historico(csv.with_suffix(".json"))
            if len(linhas) != TOTAL_CHAMADOS or not quadros:
                return
            resultado = Resultado(configuracao_da_execucao(pasta), csv, linhas, quadros, equipes)
        except (OSError, KeyError, TypeError, ValueError):
            return
        self.mostrar_resultado(resultado, reproduzindo=False)
        try:
            html = self.caminho_dashboard.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            html = ""
        self.dashboard_precisa_atualizar = 'id="como-ler-o-projeto"' not in html

    def preparar_mapa(self):
        with TemporaryDirectory(prefix="previa_simulacao_") as pasta:
            arquivo = gerar_cenario_apresentacao(Path(pasta) / "previa.json", self.perfil_base)
            equipes, chamados = carregar_cenario(arquivo, usar_triagem=True)
        quadro = Quadro(0, {equipe.id: equipe.base for equipe in equipes}, (), chamados, ())
        fonte = "Categorias da base de ocorrências" if self.perfil_base else "Categorias do exemplo fictício"
        self.reproducao = Reproducao((quadro,), equipes=equipes, contexto=fonte, demonstracao=True)

    def mostrar_resultado(self, resultado, *, reproduzindo):
        self.resultado = resultado
        decisoes = [(indice, quadro.decisoes) for indice, quadro in enumerate(resultado.quadros) if quadro.decisoes]
        primeira = decisoes[0][0] if decisoes else None
        self.indice_destaque = next(
            (indice for indice, opcoes in decisoes if any(" aguarda " in opcao for opcao in opcoes)), primeira,
        )
        self.reproducao = Reproducao(
            resultado.quadros, equipes=resultado.equipes,
            contexto=f"{len(resultado.linhas)} chamados · {len(resultado.equipes)} equipes",
            reproduzindo=reproduzindo,
        )

    def importar_base(self, arquivo, *, preservar_resultado=False):
        if self.leitura or self.execucao or self.relatorio:
            return
        self.arquivo_base = Path(arquivo)
        self.perfil_base = None
        self.erro_base = ""
        if not preservar_resultado:
            self.resultado = None
            self.indice_destaque = None
            self.dashboard_precisa_atualizar = False
            self.erro_execucao = self.erro_dashboard = ""
            self.preparar_mapa()
        self.leitura = self.executor.submit(ler_base, self.arquivo_base, cancelar=self.cancelar)

    def escolher_base(self):
        if self.leitura or self.execucao or self.relatorio:
            return
        pasta = self.arquivo_base.parent if self.arquivo_base else Path.home() / "Downloads"
        try:
            if platform == "win32":
                from despacho.seletor_arquivo import selecionar_csv

                arquivo = selecionar_csv(pasta, pygame.display.get_wm_info().get("window"))
            else:
                from tkinter import Tk, filedialog

                janela = Tk()
                try:
                    janela.withdraw()
                    arquivo = filedialog.askopenfilename(parent=janela, initialdir=str(pasta),
                                                         filetypes=[("CSV", "*.csv *.csv.gz")])
                finally:
                    janela.destroy()
        except Exception:
            self.erro_base = "Seletor indisponível. Arraste o CSV sobre o painel ou abra com --base."
            return
        if arquivo:
            self.importar_base(arquivo)

    def estado_base(self):
        perfil = self.perfil_base
        categorias = perfil.categorias[:4] if perfil else ()
        return EstadoBase(
            arquivo=self.arquivo_base.name if self.arquivo_base else "",
            total=perfil.registros if perfil else None,
            categorias=tuple((categoria.crime, categoria.registros, categoria.local) for categoria in categorias),
            ocupado=self.leitura is not None, simulando=bool(self.execucao or self.relatorio),
            erro=self.erro_base, quantidade_chamados=TOTAL_CHAMADOS,
        )

    def rodar(self):
        self.pagina = "simulacao"
        if self.resultado:
            self.reproducao.selecionar(0)
            self.reproducao.tecla(pygame.K_SPACE)
            return
        if self.leitura or self.execucao:
            return

        self.erro_execucao = self.erro_dashboard = ""
        try:
            self.pasta_saida.mkdir(parents=True, exist_ok=True)
            pasta = Path(mkdtemp(prefix="execucao_", dir=self.pasta_saida))
            configuracao = configuracao_da_execucao(pasta)
            gerar_cenario_apresentacao(configuracao.cenario, self.perfil_base)
            self.progresso = pasta / ".progresso"
            self.execucao = self.executor.submit(
                executar, configuracao, pasta, cancelar=self.cancelar, tempo_limite=180, progresso=self.progresso,
            )
        except (OSError, ValueError) as erro:
            self.erro_execucao = str(erro)

    def ler_progresso(self):
        if self.progresso:
            try:
                rodada, chegadas = self.progresso.read_text(encoding="ascii").splitlines()[-1].split()
                return int(rodada), int(chegadas)
            except (OSError, IndexError, ValueError):
                pass
        return 0, 0

    def atualizar(self):
        if self.leitura and self.leitura.done():
            try:
                self.perfil_base = self.leitura.result()
            except (OSError, ValueError, RuntimeError) as erro:
                self.erro_base = str(erro)
            finally:
                self.leitura = None
            if self.resultado is None:
                self.preparar_mapa()
            elif self.dashboard_precisa_atualizar:
                self.gerar_dashboard()

        if self.execucao and self.execucao.done():
            try:
                resultado = self.execucao.result()
            except (OSError, ValueError, RuntimeError) as erro:
                self.erro_execucao = str(erro)
            else:
                self.mostrar_resultado(resultado, reproduzindo=True)
                self.gerar_dashboard()
                try:
                    fonte = self.perfil_base.arquivo if self.perfil_base else None
                    gravar_referencia(self.referencia, resultado.csv.parent, identificar_base(fonte))
                except OSError:
                    self.erro_execucao = "Os arquivos foram salvos nesta execução. O atalho para reabri-la ficou indisponível."
            finally:
                self.execucao = None
                self.limpar_progresso()

        if self.relatorio and self.relatorio.done():
            try:
                self.relatorio.result()
            except (OSError, ValueError) as erro:
                self.erro_dashboard = str(erro)
            else:
                self.dashboard_precisa_atualizar = False
            finally:
                self.relatorio = None

    def gerar_dashboard(self):
        if self.resultado and not self.relatorio:
            self.erro_dashboard = ""
            self.relatorio = self.executor.submit(
                gerar_dashboard_execucao, self.caminho_dashboard, self.resultado, perfil_base=self.perfil_base,
                resultados_avaliacao=RESULTADOS_AVALIACAO,
            )

    def abrir_dashboard(self):
        caminho = self.caminho_dashboard
        if not caminho:
            return
        if not caminho.is_file() or self.dashboard_precisa_atualizar:
            self.gerar_dashboard()
            return
        self.pausar_reproducao()
        try:
            if webbrowser.open(caminho.as_uri()):
                return
        except (OSError, webbrowser.Error):
            pass
        self.erro_dashboard = f"Abra o arquivo {caminho} no navegador."

    def acionar(self, botao):
        if botao in ("simulacao", "base"):
            self.pagina = botao
            if botao == "base":
                self.pausar_reproducao()
        elif botao == "rodar":
            self.rodar()
        elif botao == "decisao" and self.indice_destaque is not None:
            self.pagina = "simulacao"
            self.reproducao.selecionar(self.indice_destaque)
        elif botao == "dashboard":
            self.abrir_dashboard()
        elif botao == "escolher_base":
            self.escolher_base()

    def pausar_reproducao(self):
        if self.reproducao.reproduzindo:
            self.reproducao.tecla(pygame.K_SPACE)

    def concluir(self):
        self.cancelar.set()
        self.executor.shutdown(cancel_futures=True)
        self.limpar_progresso()

    def limpar_progresso(self):
        if self.progresso:
            try:
                self.progresso.unlink(missing_ok=True)
            except OSError:
                pass
            self.progresso = None


def coordenadas(posicao, area):
    x, y = posicao
    return (x - area.x) * TAMANHO_JANELA[0] // area.width, (y - area.y) * TAMANHO_JANELA[1] // area.height


def desenhar_cabecalho(tela, desenho, painel, mouse):
    botoes = {}
    desenho.alvos_ajuda.clear()
    pygame.draw.line(tela, "#344760", (0, CABECALHO - 1), (TAMANHO_JANELA[0], CABECALHO - 1))

    def botao(chave, rotulo, x, largura, ajuda, **opcoes):
        desenho.botao(tela, botoes, mouse, chave, rotulo, (x, 13, largura, 38), ajuda=ajuda, **opcoes)

    botao("simulacao", "Mapa", 28, 88, "Veja a fila, o mapa e os movimentos das equipes.", ativo=painel.pagina == "simulacao")
    botao("base", "Dados da base", 128, 144, "Veja de onde vêm os tipos e locais dos chamados.", ativo=painel.pagina == "base")
    dashboard = painel.caminho_dashboard
    preparando_dashboard = bool(painel.relatorio or painel.dashboard_precisa_atualizar and painel.leitura)
    texto_dashboard = "Ver resultados" if dashboard and dashboard.is_file() else "Resultados"
    if preparando_dashboard:
        texto_dashboard = "Preparando resultados…"
    botao("dashboard", texto_dashboard, 284, 174,
          "Abre os gráficos desta execução e a comparação com FIFO dos testes anteriores.",
          habilitado=bool(dashboard) and not preparando_dashboard)

    status = f"{TOTAL_CHAMADOS} chamados · 2 equipes"
    texto_acao = "Rodar simulação"
    if painel.leitura:
        status = "Lendo os tipos e locais da base…"
    if painel.execucao:
        rodada, chegadas = painel.ler_progresso()
        status = f"Rodada {rodada} · {chegadas}/{TOTAL_CHAMADOS} chamados atendidos"
        texto_acao = "Simulação em andamento"
    elif painel.resultado:
        replay = painel.reproducao
        if replay.quadro.rodada == painel.resultado.quadros[-1].rodada:
            estado = "Concluída"
        else:
            estado = "Em reprodução" if replay.reproduzindo else "Pausada"
        status = f"{estado} · por prioridade"
        texto_acao = "Rever do início"
    tem_destaque = painel.pagina == "simulacao" and painel.indice_destaque is not None
    desenho.texto(tela, status, 475, 24, "botao", "#aabbd2", largura=224 if tem_destaque else 368)
    if tem_destaque:
        botao("decisao", "Ver decisão", 710, 137,
              "Vai até uma rodada em que o despachante decidiu esperar ou enviar uma equipe e pausa o mapa.")
    botao("rodar", texto_acao, 860, 232,
          "Roda o cenário uma vez. Para rever, volta à primeira rodada da execução salva.",
          primario=True, habilitado=not (painel.execucao or painel.leitura and not painel.resultado))
    return botoes, list(desenho.alvos_ajuda)


def main(pasta_saida=PASTA_RESULTADOS, *, base=None):
    pygame.display.init()
    pygame.font.init()
    painel = PainelSimulacao(pasta_saida, base if base is not None else localizar_base())
    try:
        largura, altura = pygame.display.get_desktop_sizes()[0]
        escala = min(1, (largura - 40) / TAMANHO_JANELA[0], (altura - 72) / TAMANHO_JANELA[1])
        pygame.display.set_mode(tuple(round(dimensao * escala) for dimensao in TAMANHO_JANELA), pygame.RESIZABLE)
        pygame.display.set_caption(TITULO)
        desenho, tela_base, ajuda = TelaExperimentos(), TelaBase(), AjudaMouse()
        superficie = pygame.Surface(TAMANHO_JANELA)
        conteudo = superficie.subsurface((0, CABECALHO, *TAMANHO_TELA))
        mapa = superficie.subsurface(AREA_MAPA)
        relogio = pygame.time.Clock()
        while True:
            intervalo = relogio.tick(30)
            painel.atualizar()
            if painel.pagina == "simulacao":
                painel.reproducao.atualizar(intervalo)
            tela = pygame.display.get_surface()
            area = superficie.get_rect().fit(tela.get_rect())
            mouse = coordenadas(pygame.mouse.get_pos(), area)
            superficie.fill("#101929")
            botoes, alvos = desenhar_cabecalho(superficie, desenho, painel, mouse)
            if painel.pagina == "base":
                locais = tela_base.desenhar(conteudo, painel.estado_base(), (mouse[0], mouse[1] - CABECALHO))
                botoes.update((nome, rect.move(0, CABECALHO)) for nome, rect in locais.items())
                alvos.extend((rect.move(0, CABECALHO), texto) for rect, texto in tela_base.alvos_ajuda)
            else:
                alvos.extend((rect.move(AREA_MAPA.x, AREA_MAPA.y), texto)
                             for rect, texto in painel.reproducao.desenhar(mapa))

            erro = painel.erro_execucao or painel.erro_dashboard
            if erro:
                aviso = pygame.Rect(28, TAMANHO_JANELA[1] - 32, TAMANHO_JANELA[0] - 56, 29)
                pygame.draw.rect(superficie, "#3e2633", aviso, border_radius=6)
                desenho.texto(superficie, erro, aviso.x + 12, aviso.y + 5, "pequena", "#ffb6bd", largura=aviso.width - 24)
                alvos.append((aviso, erro))
            ajuda.desenhar(superficie, mouse, alvos)
            tela.fill("#101929")
            imagem = superficie if area.size == TAMANHO_JANELA else pygame.transform.smoothscale(superficie, area.size)
            tela.blit(imagem, area)
            pygame.display.flip()

            for evento in pygame.event.get():
                if evento.type == pygame.QUIT or (evento.type == pygame.KEYDOWN and evento.key == pygame.K_ESCAPE):
                    return
                if evento.type == pygame.DROPFILE:
                    painel.importar_base(evento.file)
                    painel.pagina = "base"
                    continue
                reproducao = painel.reproducao if painel.pagina == "simulacao" else None
                if evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
                    posicao = coordenadas(evento.pos, area)
                    botao = next((nome for nome, caixa in botoes.items() if caixa.collidepoint(posicao)), None)
                    if botao:
                        painel.acionar(botao)
                    elif reproducao and AREA_MAPA.collidepoint(posicao):
                        reproducao.clicar((posicao[0] - AREA_MAPA.x, posicao[1] - AREA_MAPA.y))
                elif evento.type == pygame.KEYDOWN and reproducao:
                    if evento.key == pygame.K_RETURN and "rodar" in botoes:
                        painel.rodar()
                    else:
                        reproducao.tecla(evento.key)
                elif evento.type == pygame.MOUSEWHEEL and reproducao and AREA_MAPA.collidepoint(mouse):
                    reproducao.rolar(evento.y)
    finally:
        painel.concluir()
        pygame.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Uma simulação de despacho com 20 chamados e dashboard")
    parser.add_argument("--base", type=Path, help="caminho do CSV ou CSV.GZ da base de ocorrências")
    main(base=parser.parse_args().base)
