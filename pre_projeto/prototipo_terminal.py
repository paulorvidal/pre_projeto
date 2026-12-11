import argparse
import csv
from functools import partial
from pathlib import Path

from maspy import Admin, Channel

from despacho.agentes.despachante import Despachante
from despacho.agentes.equipe import Equipe
from despacho.ambiente import Grade
from despacho.cenario import CANAL, MAPA, carregar_cenario
from despacho.terminal import Terminal


def exportar_resultados(saida, cenario, fifo, somente_livres, chamados):
    fila = "fifo" if fifo else "prioridade"
    regra = "somente_livres" if somente_livres else "pode_aguardar"
    saida.parent.mkdir(parents=True, exist_ok=True)

    with saida.open("w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow([
            "cenario", "fila", "regra_equipe", "chamado", "prioridade",
            "nivel", "equipe", "entrada", "despacho", "chegada", "espera",
            "resposta", "passos", "prioridade_informada", "prioridade_sugerida",
            "origem_prioridade", "motivo_prioridade",
        ])
        for chamado in chamados:
            escritor.writerow([
                cenario, fila, regra, chamado.id, chamado.prioridade,
                chamado.nivel, chamado.equipe, chamado.entrada, chamado.despacho,
                chamado.chegada, chamado.despacho - chamado.entrada,
                chamado.chegada - chamado.entrada, chamado.passos,
                chamado.prioridade_informada, chamado.prioridade_sugerida,
                chamado.origem_prioridade, chamado.motivo_prioridade,
            ])


def registrar_progresso(arquivo, rodada, chegadas):
    try:
        with arquivo.open("a", encoding="ascii") as saida:
            saida.write(f"{rodada} {chegadas}\n")
    except OSError:
        pass


def main():
    parser = argparse.ArgumentParser(description="Simulação de despacho em uma grade")
    parser.add_argument("--fifo", action="store_true", help="Atende por ordem de entrada")
    parser.add_argument("--visual", action="store_true", help="Abre a reprodução no Pygame")
    parser.add_argument("--historico", type=Path, help="Caminho do histórico de rodadas em JSON")
    parser.add_argument("--progresso", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--cenario", type=Path, help="Caminho do JSON de cenário")
    parser.add_argument("--somente-livres", action="store_true",
                        help="Escolhe a melhor equipe livre quando disponível")
    parser.add_argument("--triagem", action="store_true", help="Aplica as regras experimentais de prioridade")
    parser.add_argument("--saida", type=Path, help="Caminho do CSV de resultados")
    args = parser.parse_args()

    try:
        cadastro, chamados, mapa = carregar_cenario(args.cenario, usar_triagem=args.triagem, incluir_mapa=True)
    except (OSError, ValueError, KeyError, TypeError) as erro:
        parser.error(f"Dados simulados inválidos: {erro}")

    admin = Admin()
    grade = Grade(MAPA, {equipe.id: equipe.base for equipe in cadastro}, mapa=mapa)
    canal = Channel(CANAL)
    equipes = [Equipe(dados) for dados in cadastro]
    nomes = [e.my_name for e in equipes]
    progresso = partial(registrar_progresso, args.progresso) if args.progresso else None
    terminal = Terminal(nomes, progresso=progresso)

    historico = None
    if args.visual or args.historico:
        from despacho.visualizacao import Historico

        historico = Historico(grade)

    despachante = Despachante(
        chamados, nomes, args.fifo, terminal, historico, somente_livres=args.somente_livres,
    )

    admin.connect_to(equipes, [grade, canal])
    admin.connect_to(despachante, canal)
    admin.block_prints()

    politica = "Ordem de chegada (FIFO)" if args.fifo else "Prioridade da ocorrência"
    print(f"Simulação de despacho | {politica} | Registros fictícios")
    for equipe in equipes:
        dados = equipe.dados
        print(f"{dados.id} · {dados.nome} | {dados.especialidade} | {dados.integrantes} integrantes | Base {dados.base}")
    print(f"Mapa conhecido pelas equipes: {mapa.largura} x {mapa.altura}, {len(mapa.paredes)} paredes")

    admin.start_system()
    if despachante.erro:
        raise SystemExit(1)
    if args.saida:
        nome_cenario = args.cenario.name if args.cenario else "dados_simulados.json"
        try:
            exportar_resultados(args.saida, nome_cenario, args.fifo, args.somente_livres, chamados)
        except OSError as erro:
            parser.exit(1, f"Falha ao exportar resultados: {erro}\n")
        print(f"Resultados exportados para {args.saida}")
    if args.historico:
        from despacho.experimentos import exportar_historico

        try:
            exportar_historico(args.historico, historico.quadros, cadastro, mapa=mapa)
        except OSError as erro:
            parser.exit(1, f"Falha ao exportar histórico: {erro}\n")
    if args.visual and historico.quadros:
        from despacho.visualizacao import exibir

        exibir(historico.quadros, fifo=args.fifo, equipes=cadastro, mapa=mapa)


if __name__ == "__main__":
    main()
