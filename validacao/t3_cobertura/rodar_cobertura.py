"""T3 — Roda os testes automatizados do M2 com o coverage.py (sem alterar nenhum teste).

    python validacao/t3_cobertura/rodar_cobertura.py

Executa o mesmo comando dos testes do projeto, mas por dentro do coverage:

    python -m coverage run --branch --source=receiver,protocol,core,sender,app,dashboard \
           -m unittest discover -s tests -v

Os testes rodam numa CÓPIA LIMPA do código (pastas dos pacotes, tests/ e
.streamlit/) num diretório temporário. Motivo: o teste do painel lê o data.json
da raiz do projeto; sem a cópia, o resultado mudaria conforme o que o M2 deixou
gravado ali (por exemplo, depois do T2 ou do T4). Nada do projeto é alterado.

Grava em validacao/dados/T3/<data>_cobertura/:
    saida_testes.txt   saída completa do unittest (um teste por linha)
    testes.csv         nome, módulo e resultado de cada teste
    cobertura.json     relatório completo do coverage (dado bruto)
    relatorio.txt      tabela do coverage por arquivo
    html/index.html    relatório navegável (abra no navegador)
    metadados.json

Depois rode validacao/t3_cobertura/analisar_t3.py para o resumo por pacote.
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "validacao"))

from comum import metadados  # noqa: E402
from comum.registro import RegistroCSV  # noqa: E402

# ---------------------------------------------------------------------------
# PARÂMETROS
# ---------------------------------------------------------------------------
PACOTES = ("receiver", "protocol", "core", "sender", "app", "dashboard")
PASTA_TESTES = "tests"
COPIAR = PACOTES + (PASTA_TESTES, ".streamlit")   # o que vai para a cópia limpa

# Cabeçalho de cada teste na saída do unittest -v: "test_nome (modulo.Classe.test_nome) ..."
PADRAO_TESTE = re.compile(r"^(test\w+) \(([\w.]+)\)", re.MULTILINE)
# Resultado do teste: no fim da mesma linha ou numa linha seguinte (avisos podem aparecer no meio)
PADRAO_RESULTADO = re.compile(r"(?:\.\.\. |^)(ok|FAIL|ERROR|skipped.*|expected failure|unexpected success)$",
                              re.MULTILINE)


def resultados_dos_testes(saida):
    """Devolve [(teste, modulo.Classe, resultado)] a partir da saída do unittest -v."""
    cabecalhos = list(PADRAO_TESTE.finditer(saida))
    lista = []
    for i, cab in enumerate(cabecalhos):
        fim = cabecalhos[i + 1].start() if i + 1 < len(cabecalhos) else len(saida)
        resultado = PADRAO_RESULTADO.search(saida, cab.end(), fim)
        lista.append((cab.group(1), cab.group(2), resultado.group(1) if resultado else "?"))
    return lista


def versao(modulo):
    try:
        return __import__(modulo).__version__
    except Exception:
        return "não instalado"


def copia_limpa():
    """Copia só o código versionado necessário para um diretório temporário."""
    destino = Path(tempfile.mkdtemp(prefix="spino_t3_"))
    for nome in COPIAR:
        if (RAIZ / nome).exists():
            shutil.copytree(RAIZ / nome, destino / nome, ignore=shutil.ignore_patterns("__pycache__"))
    return destino


def rodar(comando, pasta):
    """Roda um comando na pasta indicada e devolve (código, saída)."""
    resultado = subprocess.run(comando, cwd=pasta, capture_output=True, text=True, encoding="utf-8",
                               errors="replace")
    return resultado.returncode, resultado.stdout + resultado.stderr


def main():
    pasta = metadados.nova_execucao("T3", "cobertura")
    dados_cov = pasta / ".coverage"
    cov = [sys.executable, "-m", "coverage"]

    copia = copia_limpa()
    print("Rodando os testes com o coverage numa cópia limpa do código (leva alguns segundos)...")
    codigo, saida = rodar(cov + ["run", "--branch", f"--data-file={dados_cov}",
                                 f"--source={','.join(PACOTES)}",
                                 "-m", "unittest", "discover", "-s", PASTA_TESTES, "-v"], copia)
    (pasta / "saida_testes.txt").write_text(saida, encoding="utf-8")
    if "No module named coverage" in saida:
        print("O coverage não está instalado: pip install -r validacao/requirements-validacao.txt")
        shutil.rmtree(copia, ignore_errors=True)
        return 1

    testes = RegistroCSV(pasta / "testes.csv", ["teste", "modulo_classe", "resultado"])
    for nome, origem, resultado in resultados_dos_testes(saida):
        testes.gravar(teste=nome, modulo_classe=origem, resultado=resultado)
    testes.fechar()

    # Os relatórios precisam dos arquivos-fonte: são gerados ainda na cópia.
    rodar(cov + ["json", f"--data-file={dados_cov}", "-o", str(pasta / "cobertura.json")], copia)
    _, relatorio = rodar(cov + ["report", f"--data-file={dados_cov}"], copia)
    (pasta / "relatorio.txt").write_text(relatorio, encoding="utf-8")
    rodar(cov + ["html", f"--data-file={dados_cov}", "-d", str(pasta / "html")], copia)
    shutil.rmtree(copia, ignore_errors=True)

    resumo = re.search(r"Ran (\d+) tests? in ([\d.]+)s\s+(\S.*)", saida)
    metadados.salvar(pasta, {
        "teste": "T3 — cobertura dos testes automatizados",
        "data_hora": metadados.agora_texto(),
        "comando": "python -m coverage run --branch --source=" + ",".join(PACOTES)
                   + " -m unittest discover -s tests -v",
        "executado_em": "cópia limpa temporária de " + ", ".join(COPIAR) + " (sem data.json)",
        "codigo_saida_unittest": codigo,
        "testes_executados": int(resumo.group(1)) if resumo else None,
        "duracao_s": float(resumo.group(2)) if resumo else None,
        "resultado_unittest": resumo.group(3).strip() if resumo else None,
        "testes_listados_em_testes_csv": testes.linhas,
        "versoes": {"coverage": versao("coverage"), "streamlit": versao("streamlit"),
                    "requests": versao("requests"), "serial (pyserial)": versao("serial")},
        "versao_codigo": metadados.versao_codigo(),
        "sistema": metadados.info_sistema(),
    })

    print(relatorio)
    print(saida.strip().splitlines()[-1] if saida.strip() else "")
    print(f"\nDados em {pasta}")
    print("Resumo por pacote: python validacao/t3_cobertura/analisar_t3.py")
    return 0 if codigo == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
