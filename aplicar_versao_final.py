"""Aplica a avaliação de despacho e a triagem experimental ao protótipo."""

import json
import os
import tempfile
from pathlib import Path


RAIZ = Path(__file__).resolve().parent
PROJETO = RAIZ / "pre_projeto"
DESPACHO = PROJETO / "despacho"


TRIAGEM = '''def sugerir_prioridade(item):
    """Aplica as regras da simulação aos sinais relatados no registro."""
    if item.get("necessidade_socorro_relatada") == "sim":
        return 10, "Necessidade de socorro relatada no cenário"

    if item.get("situacao_em_andamento") == "sim":
        return 7, "Situação em andamento relatada no cenário"

    return None, "Nenhuma condição das regras experimentais foi acionada"
'''


EXPORTACAO = '''def exportar_resultados(saida, cenario, fifo, somente_livres, chamados):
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


'''


ABERTURA_CENARIO = '''def carregar_cenario(arquivo=None, *, usar_triagem=False):
    if arquivo is None:
        arquivo = Path(__file__).with_name("dados_simulados.json")

    dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
'''


LEITURA_PRIORIDADE = '''        entrada = item["instante_chamado"]
        informada = item.get("prioridade")
        if informada is not None and (type(informada) is not int or not 1 <= informada <= 10):
            raise ValueError(f"{id_chamado}: prioridade deve ser um inteiro de 1 a 10.")

        sugerida = None
        origem = "informada"
        motivo = "Prioridade cadastrada no cenário"
        if usar_triagem:
            sugerida, motivo = sugerir_prioridade(item)
            if sugerida is None:
                origem = "informada_revisao"
                motivo += ". Revisar dados de entrada"
            else:
                origem = "regra_experimental"

        prioridade = informada if sugerida is None else sugerida
        if prioridade is None:
            raise ValueError(f"{id_chamado}: informe uma prioridade de 1 a 10 para executar o cenário.")
'''


def substituir(caminho, texto, substituicoes):
    for anterior, novo in substituicoes:
        if novo in texto:
            continue
        if texto.count(anterior) != 1:
            trecho = anterior.strip().splitlines()[0]
            raise ValueError(f"Trecho inesperado em {caminho.name}: {trecho}")
        texto = texto.replace(anterior, novo, 1)
    return texto


def atualizar_cenario(caminho, texto):
    if "def carregar_cenario():\n" in texto:
        abertura = '''def carregar_cenario():
    arquivo = Path(__file__).with_name("dados_simulados.json")
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
'''
        texto = substituir(caminho, texto, [(abertura, ABERTURA_CENARIO)])

    return substituir(caminho, texto, [
        ("from pathlib import Path\n", "from pathlib import Path\n\nfrom .triagem import sugerir_prioridade\n"),
        ("def carregar_cenario(arquivo=None):\n", ABERTURA_CENARIO.splitlines(keepends=True)[0]),
        ("    chegada: int | None = None\n",
         "    chegada: int | None = None\n"
         "    passos: int | None = None\n"
         "    prioridade_informada: int | None = None\n"
         "    prioridade_sugerida: int | None = None\n"
         '    origem_prioridade: str = "informada"\n'
         '    motivo_prioridade: str = "Prioridade cadastrada no cenário"\n'),
        ('''        prioridade, entrada = item["prioridade"], item["instante_chamado"]
        if type(prioridade) is not int or not 1 <= prioridade <= 10:
            raise ValueError(f"{id_chamado}: prioridade deve ser um inteiro de 1 a 10.")
''', LEITURA_PRIORIDADE),
        ('            posicao_livre(item["posicao"], id_chamado), prioridade, entrada,\n',
         '            posicao_livre(item["posicao"], id_chamado), prioridade, entrada,\n'
         "            prioridade_informada=informada, prioridade_sugerida=sugerida,\n"
         "            origem_prioridade=origem, motivo_prioridade=motivo,\n"),
    ])


def atualizar_despachante(caminho, texto):
    confirmacao = '        self.registrar("CONFIRMA", f"{equipe} confirmou {id_chamado} com uma rota de {passos} passos.")\n'
    return substituir(caminho, texto, [
        ("    def __init__(self, chamados, equipes, fifo, terminal, historico=None):\n",
         "    def __init__(self, chamados, equipes, fifo, terminal, historico=None, *, somente_livres=False):\n"),
        ("        self.fifo = fifo\n", "        self.fifo = fifo\n        self.somente_livres = somente_livres\n"),
        ('                    f"Prioridade {chamado.prioridade}/10 ({chamado.nivel}).",\n',
         '                    f"Prioridade {chamado.prioridade}/10 ({chamado.nivel}). "\n'
         '                    f"Origem: {chamado.origem_prioridade}. {chamado.motivo_prioridade}",\n'),
        ("        if mais_rapida.espera and not chamado.urgente:\n",
         "        if mais_rapida.espera and not chamado.urgente and not self.somente_livres:\n"),
        ('        else:\n            motivo = "menor tempo previsto até a chegada entre as propostas."\n',
         '        elif self.somente_livres:\n            motivo = "menor rota entre as equipes livres."\n'
         '        else:\n            motivo = "menor tempo previsto até a chegada entre as propostas."\n'),
        (confirmacao, "        chamado.passos = passos\n" + confirmacao),
    ])


def atualizar_terminal(caminho, texto):
    return substituir(caminho, texto, [
        ("import argparse\n", "import argparse\nimport csv\nfrom pathlib import Path\n"),
        ("def main():\n", EXPORTACAO + "def main():\n"),
        ("    args = parser.parse_args()\n", '''    parser.add_argument("--cenario", type=Path, help="Caminho do JSON de cenário")
    parser.add_argument("--somente-livres", action="store_true",
                        help="Escolhe a melhor equipe livre quando disponível")
    parser.add_argument("--triagem", action="store_true", help="Aplica as regras experimentais de prioridade")
    parser.add_argument("--saida", type=Path, help="Caminho do CSV de resultados")
    args = parser.parse_args()
'''),
        ("        cadastro, chamados = carregar_cenario()\n",
         "        cadastro, chamados = carregar_cenario(args.cenario, usar_triagem=args.triagem)\n"),
        ("    despachante = Despachante(chamados, nomes, args.fifo, terminal, historico)\n",
         "    despachante = Despachante(\n"
         "        chamados, nomes, args.fifo, terminal, historico, somente_livres=args.somente_livres,\n"
         "    )\n"),
        ("    if despachante.erro:\n        raise SystemExit(1)\n", '''    if despachante.erro:
        raise SystemExit(1)
    if args.saida:
        nome_cenario = args.cenario.name if args.cenario else "dados_simulados.json"
        try:
            exportar_resultados(args.saida, nome_cenario, args.fifo, args.somente_livres, chamados)
        except OSError as erro:
            parser.exit(1, f"Falha ao exportar resultados: {erro}\\n")
        print(f"Resultados exportados para {args.saida}")
'''),
    ])


def criar_cenarios():
    original = (DESPACHO / "dados_simulados.json").read_text(encoding="utf-8")
    exemplos = {
        "cenario_simultaneo.json": ("OC004", "instante_chamado", 0),
        "cenario_triagem.json": ("OC003", "situacao_em_andamento", "sim"),
    }
    for nome, (identificador, campo, valor) in exemplos.items():
        caminho = DESPACHO / nome
        if caminho.exists():
            continue
        dados = json.loads(original)
        ocorrencias = {item["id_ocorrencia"]: item for item in dados["ocorrencias"]}
        ocorrencias[identificador][campo] = valor
        yield caminho, json.dumps(dados, ensure_ascii=False, indent=2) + "\n"


def gravar(caminho, texto, original):
    quebra = "\r\n" if original and b"\r\n" in original else "\n"
    temporario = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline=quebra, dir=caminho.parent, delete=False,
    )
    caminho_temporario = Path(temporario.name)
    try:
        with temporario:
            temporario.write(texto)
        os.replace(caminho_temporario, caminho)
    finally:
        caminho_temporario.unlink(missing_ok=True)


def main():
    alteracoes = []
    for caminho, atualizar in [
        (DESPACHO / "cenario.py", atualizar_cenario),
        (DESPACHO / "agentes" / "despachante.py", atualizar_despachante),
        (PROJETO / "prototipo_terminal.py", atualizar_terminal),
    ]:
        original = caminho.read_bytes()
        texto = original.decode("utf-8").replace("\r\n", "\n")
        novo = atualizar(caminho, texto)
        if novo != texto:
            alteracoes.append((caminho, novo, original))

    triagem = DESPACHO / "triagem.py"
    if triagem.exists():
        if triagem.read_text(encoding="utf-8") != TRIAGEM:
            raise ValueError(f"Já existe um arquivo diferente em {triagem.relative_to(RAIZ)}")
    else:
        alteracoes.insert(0, (triagem, TRIAGEM, None))

    for caminho, texto in criar_cenarios():
        alteracoes.append((caminho, texto, None))

    for caminho, novo, _ in alteracoes:
        if caminho.suffix == ".py":
            compile(novo, str(caminho), "exec")

    for caminho, novo, original in alteracoes:
        atual = caminho.read_bytes() if caminho.exists() else None
        if atual != original:
            raise ValueError(f"{caminho.relative_to(RAIZ)} mudou durante a execução. Rode o script novamente.")
        gravar(caminho, novo, original)
        print(f"Aplicado: {caminho.relative_to(RAIZ)}")

    if not alteracoes:
        print("As mudanças já estão aplicadas.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, SyntaxError) as erro:
        raise SystemExit(f"Aplicação interrompida: {erro}") from erro
