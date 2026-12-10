"""Pastas de saída e arquivo de metadados de cada execução.

Cada execução de teste cria uma pasta própria:

    validacao/dados/<TESTE>/<AAAAMMDD-HHMMSS>_<rótulo>/
        metadados.json   ← condições do ensaio + versão do código
        *.csv            ← dados brutos

As respostas digitadas numa execução viram o valor padrão da próxima
(arquivo ``ultimas_respostas.json`` na pasta do teste): basta teclar Enter
quando nada mudou.
"""

import json
import platform
import re
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PASTA_VALIDACAO = Path(__file__).resolve().parent.parent
RAIZ_PROJETO = PASTA_VALIDACAO.parent
PASTA_DADOS = PASTA_VALIDACAO / "dados"
PASTA_RESUMOS = PASTA_VALIDACAO / "resumos"
ARQUIVO_VERSAO_PACOTE = PASTA_VALIDACAO / "VERSAO_DO_PACOTE.txt"


def rotulo_seguro(texto) -> str:
    """'D 6m/rep 1' -> 'D_6m-rep_1' (só letras, números, '-', '_' e '.')."""
    texto = re.sub(r"[\\/]+", "-", str(texto).strip())
    texto = re.sub(r"\s+", "_", texto)
    return re.sub(r"[^A-Za-z0-9._-]", "", texto) or "execucao"


def nova_execucao(teste: str, rotulo: str) -> Path:
    """Cria e devolve a pasta de uma nova execução."""
    agora = datetime.now().strftime("%Y%m%d-%H%M%S")
    pasta = PASTA_DADOS / teste / f"{agora}_{rotulo_seguro(rotulo)}"
    pasta.mkdir(parents=True, exist_ok=False)
    return pasta


def versao_codigo() -> dict:
    """Commit e branch do repositório (ou o arquivo de versão do pacote .zip)."""
    def git(*args):
        resultado = subprocess.run(
            ["git", *args], cwd=RAIZ_PROJETO, capture_output=True, text=True, timeout=10
        )
        if resultado.returncode != 0:
            raise RuntimeError(resultado.stderr.strip())
        return resultado.stdout.rstrip()  # rstrip: o "status --porcelain" começa com espaço

    try:
        alteracoes = git("status", "--porcelain", "--untracked-files=no")
        info = {
            "fonte": "git",
            "commit": git("rev-parse", "HEAD"),
            "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            # Arquivos versionados modificados localmente (deveria ficar vazio)
            "arquivos_modificados": [linha[3:] for linha in alteracoes.splitlines()],
        }
        if ARQUIVO_VERSAO_PACOTE.exists():  # pasta validacao/ veio do .zip
            info["pacote_validacao"] = ARQUIVO_VERSAO_PACOTE.read_text(encoding="utf-8").strip().splitlines()[:3]
        return info
    except Exception as erro:  # git não instalado ou pasta sem .git
        if ARQUIVO_VERSAO_PACOTE.exists():
            return {"fonte": ARQUIVO_VERSAO_PACOTE.name,
                    "descricao": ARQUIVO_VERSAO_PACOTE.read_text(encoding="utf-8").strip()}
        return {"fonte": "desconhecida", "erro": str(erro)[:200]}


def info_sistema() -> dict:
    return {
        "computador": socket.gethostname(),
        "sistema": platform.platform(),
        "python": sys.version.split()[0],
    }


def perguntar(teste: str, campos, respostas_prontas=None, interativo=True) -> dict:
    """Pergunta cada campo no terminal e devolve {chave: resposta}.

    campos: lista de (chave, pergunta, valor_padrao).
    respostas_prontas: valores já informados na linha de comando (não são perguntados).
    interativo=False: usa os valores padrão sem perguntar.
    """
    respostas_prontas = respostas_prontas or {}
    arquivo_anteriores = PASTA_DADOS / teste / "ultimas_respostas.json"
    anteriores = {}
    if arquivo_anteriores.exists():
        try:
            anteriores = json.loads(arquivo_anteriores.read_text(encoding="utf-8"))
        except ValueError:
            anteriores = {}

    if interativo:
        print("\nCondições desta execução (Enter mantém o valor entre colchetes):")
    respostas = {}
    for chave, pergunta_texto, padrao in campos:
        if respostas_prontas.get(chave) not in (None, ""):
            respostas[chave] = str(respostas_prontas[chave])
            continue
        sugestao = anteriores.get(chave, padrao)
        if interativo:
            digitado = input(f"  {pergunta_texto} [{sugestao}]: ").strip()
            respostas[chave] = digitado or sugestao
        else:
            respostas[chave] = sugestao

    arquivo_anteriores.parent.mkdir(parents=True, exist_ok=True)
    arquivo_anteriores.write_text(
        json.dumps({**anteriores, **respostas}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return respostas


def salvar(pasta: Path, metadados: dict):
    """Grava (ou regrava) o metadados.json da execução."""
    (Path(pasta) / "metadados.json").write_text(
        json.dumps(metadados, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def ler(pasta: Path) -> dict:
    return json.loads((Path(pasta) / "metadados.json").read_text(encoding="utf-8"))


def agora_texto() -> str:
    return datetime.now().isoformat(timespec="seconds")
