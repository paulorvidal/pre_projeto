"""Compara as duas filas no mesmo cenário e reproduz a fila por prioridade."""

import argparse
import json
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from sys import platform
from tempfile import NamedTemporaryFile, TemporaryDirectory, mkdtemp
from threading import Event

import pygame

from despacho.ajuda import AjudaMouse
from despacho.auditoria import MARCADOR_AUDITORIA, gerar_auditoria
from despacho.base_ocorrencias import ler_base
from despacho.cenario import carregar_cenario
from despacho.cenario_apresentacao import ALTURA, LARGURA, TOTAL_CHAMADOS, TOTAL_PAREDES, gerar_cenario_apresentacao
from despacho.dashboard import MARCADOR_DASHBOARD_EXECUCAO, gerar_dashboard_execucao, parear_resultados
from despacho.dados_auditoria import resumir_despacho
from despacho.experimentos import Configuracao, Resultado, carregar_historico, carregar_linhas, executar
from despacho.tela_base import EstadoBase, TelaBase
from despacho.tela_configuracao import CAMPOS_CENARIO, TelaConfiguracao, ler_parametros
from despacho.tela_experimentos import TAMANHO_TELA, TelaExperimentos
from despacho.visualizacao import ALTURA_JANELA, LARGURA_JANELA, Quadro, Reproducao


TITULO = "Simulação de despacho"
PASTA_RESULTADOS = Path(__file__).resolve().parents[1] / "resultados" / "visual" / "simulacao"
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


def configuracao_fifo(configuracao):
    return replace(configuracao, chave="fifo", titulo="Fila por ordem de chegada", fifo=True)


def carregar_resultado(configuracao):
    csv = configuracao.cenario.with_name(f"{configuracao.chave}.csv")
    linhas = carregar_linhas(csv)
    quadros, equipes, mapa = carregar_historico(csv.with_suffix(".json"), incluir_mapa=True)
    if not linhas or not quadros:
        raise ValueError("Resultados incompletos.")
    return Resultado(configuracao, csv, linhas, quadros, equipes, mapa=mapa)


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
        self.resultado_fifo = None
        self.parametros = dict(quantidade_chamados=TOTAL_CHAMADOS, largura=LARGURA,
                               altura=ALTURA, quantidade_paredes=TOTAL_PAREDES)
        self.reproducao = None
        self.indice_destaque = None
        self.pagina = "simulacao"
        self.executor = ThreadPoolExecutor(max_workers=2)
        self.cancelar = Event()
        self.cancelar_execucoes = Event()
        self.leitura = None
        self.execucoes = {}
        self.relatorio = None
        self.abrir_dashboard_ao_terminar = False
        self.dashboard_precisa_atualizar = False
        self.progresso = {}
        self.erro_base = ""
        self.erro_execucao = ""
        self.erro_dashboard = ""
        self.erro_auditoria = ""

        arquivo_base = Path(arquivo_base) if arquivo_base is not None else None
        self.carregar_ultima_execucao(arquivo_base)
        if arquivo_base:
            self.importar_base(arquivo_base, preservar_resultado=True)
        if self.dashboard_precisa_atualizar:
            self.gerar_dashboard()
        if self.reproducao is None:
            self.preparar_mapa()

    @property
    def caminho_dashboard(self):
        return self.resultado.csv.with_name("dashboard.html") if self.resultado else None

    @property
    def caminho_auditoria(self):
        return self.resultado.csv.with_name("auditoria.html") if self.resultado else None

    def carregar_ultima_execucao(self, arquivo_base):
        try:
            dados = json.loads(self.referencia.read_text(encoding="utf-8"))
            nome = dados["pasta"]
            if not isinstance(nome, str) or not nome.startswith("execucao_") or Path(nome).name != nome:
                return
            if dados["base"] != identificar_base(arquivo_base):
                return
            configuracao = configuracao_da_execucao(self.pasta_saida / nome)
            resultado = carregar_resultado(configuracao)
        except (OSError, KeyError, TypeError, ValueError):
            return
        self.mostrar_resultado(resultado, reproduzindo=False)
        mapa = resultado.mapa
        self.parametros = dict(quantidade_chamados=len(resultado.linhas), largura=mapa.largura,
                               altura=mapa.altura, quantidade_paredes=len(mapa.paredes))
        try:
            resultado_fifo = carregar_resultado(configuracao_fifo(configuracao))
            parear_resultados(resultado, resultado_fifo)
        except (OSError, KeyError, TypeError, ValueError):
            return
        self.resultado_fifo = resultado_fifo
        try:
            html = self.caminho_dashboard.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            html = ""
        self.dashboard_precisa_atualizar = MARCADOR_DASHBOARD_EXECUCAO not in html

    def preparar_mapa(self):
        with TemporaryDirectory(prefix="previa_simulacao_") as pasta:
            arquivo = gerar_cenario_apresentacao(Path(pasta) / "previa.json", self.perfil_base, **self.parametros)
            self.reproducao = self.previa(arquivo)

    def previa(self, arquivo):
        equipes, chamados, mapa = carregar_cenario(arquivo, usar_triagem=True, incluir_mapa=True)
        quadro = Quadro(0, {equipe.id: equipe.base for equipe in equipes}, (), chamados, ())
        contexto = f"Prévia · {len(chamados)} chamados · {mapa.largura} × {mapa.altura}"
        return Reproducao((quadro,), equipes=equipes, mapa=mapa, contexto=contexto, demonstracao=True,
                          controles_simples=True)

    def mostrar_resultado(self, resultado, *, reproduzindo):
        self.resultado = resultado
        exemplo = resumir_despacho(resultado).exemplo
        self.indice_destaque = next(
            (indice for indice, quadro in enumerate(resultado.quadros) if quadro.rodada == exemplo[0]), None,
        ) if exemplo else None
        self.reproducao = Reproducao(
            resultado.quadros, equipes=resultado.equipes, mapa=resultado.mapa,
            contexto=f"Fila por prioridade · {len(resultado.linhas)} chamados · {len(resultado.equipes)} equipes",
            reproduzindo=reproduzindo, controles_simples=True,
        )

    def importar_base(self, arquivo, *, preservar_resultado=False):
        if self.leitura or self.execucoes or self.relatorio:
            return
        self.arquivo_base = Path(arquivo)
        self.perfil_base = None
        self.erro_base = ""
        if not preservar_resultado:
            self.resultado = None
            self.resultado_fifo = None
            self.indice_destaque = None
            self.dashboard_precisa_atualizar = False
            self.erro_execucao = self.erro_dashboard = ""
            self.erro_auditoria = ""
            self.preparar_mapa()
        self.leitura = self.executor.submit(ler_base, self.arquivo_base, cancelar=self.cancelar)

    def escolher_base(self):
        if self.leitura or self.execucoes or self.relatorio:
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
            ocupado=self.leitura is not None, simulando=bool(self.execucoes or self.relatorio),
            erro=self.erro_base, quantidade_chamados=self.parametros["quantidade_chamados"],
        )

    def rodar(self, campos):
        if self.leitura or self.execucoes or self.relatorio:
            return

        self.erro_execucao = self.erro_dashboard = ""
        self.erro_auditoria = ""
        try:
            parametros = ler_parametros(campos)
            self.pasta_saida.mkdir(parents=True, exist_ok=True)
            pasta = Path(mkdtemp(prefix="execucao_", dir=self.pasta_saida))
            configuracao = configuracao_da_execucao(pasta)
            gerar_cenario_apresentacao(configuracao.cenario, self.perfil_base, **parametros)
            previa = self.previa(configuracao.cenario)
        except (OSError, ValueError) as erro:
            self.erro_execucao = str(erro)
            return
        self.parametros = parametros
        self.reproducao = previa
        self.pagina = "simulacao"
        self.cancelar_execucoes.clear()
        self.iniciar_execucao(configuracao)
        self.iniciar_execucao(configuracao_fifo(configuracao))

    def iniciar_execucao(self, configuracao):
        pasta = configuracao.cenario.parent
        progresso = pasta / f".{configuracao.chave}.progresso"
        self.progresso[configuracao.chave] = progresso
        self.execucoes[configuracao.chave] = self.executor.submit(
            executar, configuracao, pasta, cancelar=self.cancelar_execucoes, tempo_limite=180, progresso=progresso,
        )

    def ler_atendidos(self, chave):
        progresso = self.progresso.get(chave)
        if progresso is None:
            return len(self.resultado.linhas) if chave == "simulacao" and self.resultado else 0
        try:
            return int(progresso.read_text(encoding="ascii").splitlines()[-1].split()[1])
        except (OSError, IndexError, ValueError):
            return 0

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

        if self.execucoes:
            self.atualizar_execucoes()

        if self.relatorio and self.relatorio.done():
            abrir = self.abrir_dashboard_ao_terminar
            self.abrir_dashboard_ao_terminar = False
            relatorio, self.relatorio = self.relatorio, None
            try:
                relatorio.result()
            except (OSError, ValueError) as erro:
                self.erro_dashboard = str(erro)
            else:
                self.dashboard_precisa_atualizar = False
                if abrir:
                    self.abrir_dashboard()

    def atualizar_execucoes(self):
        if not self.cancelar_execucoes.is_set():
            for futuro in self.execucoes.values():
                if futuro.done() and (erro := futuro.exception()) is not None:
                    self.erro_execucao = str(erro)
                    self.cancelar_execucoes.set()
                    break
        if not all(futuro.done() for futuro in self.execucoes.values()):
            return

        execucoes = self.execucoes
        self.execucoes = {}
        self.limpar_progresso()
        nova_simulacao = "simulacao" in execucoes
        if self.cancelar_execucoes.is_set():
            self.abrir_dashboard_ao_terminar = False
            if nova_simulacao and self.resultado:
                self.mostrar_resultado(self.resultado, reproduzindo=False)
            return

        self.resultado_fifo = execucoes["fifo"].result()
        if nova_simulacao:
            resultado = execucoes["simulacao"].result()
            self.mostrar_resultado(resultado, reproduzindo=True)
            try:
                fonte = self.perfil_base.arquivo if self.perfil_base else None
                gravar_referencia(self.referencia, resultado.csv.parent, identificar_base(fonte))
            except OSError:
                self.erro_execucao = "Os arquivos foram salvos nesta execução. O atalho para reabri-la ficou indisponível."
        self.dashboard_precisa_atualizar = True
        self.gerar_dashboard()

    def gerar_dashboard(self):
        if self.resultado and self.resultado_fifo and not self.relatorio:
            self.erro_dashboard = ""
            self.relatorio = self.executor.submit(
                gerar_dashboard_execucao, self.caminho_dashboard, self.resultado, self.resultado_fifo,
            )

    def abrir_dashboard(self):
        caminho = self.caminho_dashboard
        if not caminho or self.leitura or self.execucoes:
            return
        if self.resultado_fifo is None:
            configuracao = self.resultado.configuracao
            if not configuracao.cenario.is_file():
                self.erro_dashboard = "Use Rodar comparação para comparar as filas com o mesmo cenário."
                return
            self.erro_execucao = self.erro_dashboard = ""
            self.abrir_dashboard_ao_terminar = True
            self.cancelar_execucoes.clear()
            self.iniciar_execucao(configuracao_fifo(configuracao))
            return
        if not caminho.is_file() or self.dashboard_precisa_atualizar:
            self.abrir_dashboard_ao_terminar = True
            self.gerar_dashboard()
            return
        if not self.abrir_html(caminho):
            self.erro_dashboard = f"Abra o arquivo {caminho} no navegador."

    def abrir_auditoria(self):
        caminho = self.caminho_auditoria
        if caminho is None:
            return
        self.erro_auditoria = ""
        try:
            try:
                conteudo = caminho.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                conteudo = ""
            if MARCADOR_AUDITORIA not in conteudo:
                gerar_auditoria(caminho, self.resultado)
        except (OSError, ValueError) as erro:
            self.erro_auditoria = f"Falha ao criar a auditoria. {erro}"
            return
        rodada = self.reproducao.quadro.rodada
        if not self.abrir_html(caminho, f"#rodada-{rodada}"):
            self.erro_auditoria = f"Abra o arquivo {caminho} no navegador."

    def abrir_html(self, caminho, ancora=""):
        self.pausar_reproducao()
        try:
            return webbrowser.open(caminho.as_uri() + ancora)
        except (OSError, webbrowser.Error):
            return False

    def acionar(self, botao):
        if botao in ("simulacao", "base", "configuracao"):
            self.pagina = botao
            if botao != "simulacao":
                self.pausar_reproducao()
        elif botao == "decisao" and self.indice_destaque is not None:
            self.pagina = "simulacao"
            self.reproducao.selecionar(self.indice_destaque)
        elif botao == "dashboard":
            self.abrir_dashboard()
        elif botao == "auditoria":
            self.abrir_auditoria()
        elif botao == "escolher_base":
            self.escolher_base()

    def pausar_reproducao(self):
        if self.reproducao.reproduzindo:
            self.reproducao.tecla(pygame.K_SPACE)

    def concluir(self):
        self.cancelar.set()
        self.cancelar_execucoes.set()
        self.executor.shutdown(cancel_futures=True)
        self.limpar_progresso()

    def limpar_progresso(self):
        for progresso in self.progresso.values():
            try:
                progresso.unlink(missing_ok=True)
            except OSError:
                pass
        self.progresso.clear()


def coordenadas(posicao, area):
    x, y = posicao
    return (x - area.x) * TAMANHO_JANELA[0] // area.width, (y - area.y) * TAMANHO_JANELA[1] // area.height


def desenhar_cabecalho(tela, desenho, painel, mouse):
    botoes = {}
    desenho.alvos_ajuda.clear()
    pygame.draw.line(tela, "#344760", (0, CABECALHO - 1), (TAMANHO_JANELA[0], CABECALHO - 1))

    def botao(chave, rotulo, x, largura, ajuda, **opcoes):
        desenho.botao(tela, botoes, mouse, chave, rotulo, (x, 13, largura, 38), ajuda=ajuda, **opcoes)

    if painel.pagina == "base":
        botao("configuracao", "Voltar às opções", 28, 154, "Volta às opções da simulação.")
        return botoes, list(desenho.alvos_ajuda)
    if painel.pagina == "configuracao":
        botao("simulacao", "Voltar ao mapa", 28, 154, "Volta à simulação no mapa.")
        return botoes, list(desenho.alvos_ajuda)

    ocupado = bool(painel.execucoes or painel.leitura or painel.relatorio)
    botao("rodar_direto", "Rodar comparação", 28, 178,
          "Roda FIFO e prioridade com o mesmo mapa e os mesmos chamados.",
          primario=True, habilitado=not ocupado)
    botao("dashboard", "Ver resultados", 217, 148,
          "Mostra as respostas às duas perguntas do trabalho.", habilitado=bool(painel.resultado) and not ocupado)
    botao("configuracao", "Opções", 376, 91,
          "Ajuste o cenário, veja a base de ocorrências ou consulte a auditoria.")

    if painel.execucoes:
        prioridade = painel.ler_atendidos("simulacao")
        fifo = painel.ler_atendidos("fifo")
        total = (painel.parametros["quantidade_chamados"] if "simulacao" in painel.execucoes
                 else len(painel.resultado.linhas))
        status = f"Prioridade {prioridade}/{total} · FIFO {fifo}/{total}"
    elif painel.leitura:
        status = "Lendo os tipos e locais da base…"
    elif painel.relatorio:
        status = "Preparando resultados…"
    else:
        status = ""
    desenho.texto(tela, status, 484, 24, "botao", "#aabbd2", largura=608)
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
        desenho, tela_base, tela_configuracao, ajuda = TelaExperimentos(), TelaBase(), TelaConfiguracao(), AjudaMouse()
        tela_configuracao.abrir(painel.parametros)
        superficie = pygame.Surface(TAMANHO_JANELA)
        conteudo = superficie.subsurface((0, CABECALHO, *TAMANHO_TELA))
        mapa = superficie.subsurface(AREA_MAPA)
        relogio = pygame.time.Clock()

        def acionar(botao):
            if botao == "configuracao" and painel.pagina != "configuracao":
                if painel.pagina == "simulacao":
                    tela_configuracao.abrir(painel.parametros)
                pygame.key.start_text_input()
            if botao in CAMPOS_CENARIO:
                tela_configuracao.focar(botao)
            elif botao == "rodar":
                painel.rodar(tela_configuracao.valores)
            elif botao == "rodar_direto":
                painel.rodar(painel.parametros)
            else:
                painel.acionar(botao)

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
            elif painel.pagina == "configuracao":
                locais = tela_configuracao.desenhar(
                    conteudo, (mouse[0], mouse[1] - CABECALHO),
                    erro=painel.erro_execucao or painel.erro_auditoria or painel.erro_dashboard,
                    ocupado=bool(painel.leitura or painel.execucoes or painel.relatorio),
                    tem_resultado=painel.resultado is not None and not painel.execucoes,
                    tem_decisao=painel.indice_destaque is not None,
                )
                botoes.update((nome, rect.move(0, CABECALHO)) for nome, rect in locais.items())
                alvos.extend((rect.move(0, CABECALHO), texto) for rect, texto in tela_configuracao.alvos_ajuda)
            else:
                alvos.extend((rect.move(AREA_MAPA.x, AREA_MAPA.y), texto)
                             for rect, texto in painel.reproducao.desenhar(mapa))

            erro = painel.erro_execucao or painel.erro_dashboard or painel.erro_auditoria
            if erro and painel.pagina != "configuracao":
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
                if evento.type == pygame.QUIT:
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
                        acionar(botao)
                    elif reproducao and AREA_MAPA.collidepoint(posicao):
                        reproducao.clicar((posicao[0] - AREA_MAPA.x, posicao[1] - AREA_MAPA.y))
                elif evento.type == pygame.TEXTINPUT and painel.pagina == "configuracao":
                    tela_configuracao.digitar(evento.text)
                elif evento.type == pygame.KEYDOWN:
                    if evento.key == pygame.K_ESCAPE:
                        if painel.pagina == "configuracao":
                            painel.acionar("simulacao")
                        elif painel.pagina == "base":
                            acionar("configuracao")
                        else:
                            return
                    elif painel.pagina == "configuracao":
                        if evento.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                            acionar("rodar")
                        else:
                            tela_configuracao.teclar(evento.key, evento.mod)
                    elif reproducao and evento.key == pygame.K_RETURN and "rodar_direto" in botoes:
                        acionar("rodar_direto")
                    elif reproducao:
                        reproducao.tecla(evento.key)
                elif evento.type == pygame.MOUSEWHEEL and reproducao and AREA_MAPA.collidepoint(mouse):
                    reproducao.rolar(evento.y)
    finally:
        painel.concluir()
        pygame.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulação de despacho com cenário configurável e dashboard")
    parser.add_argument("--base", type=Path, help="caminho do CSV ou CSV.GZ da base de ocorrências")
    main(base=parser.parse_args().base)
