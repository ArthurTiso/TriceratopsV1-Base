"""Confere que a pasta m2_rf_50b1ae6/ é uma cópia idêntica do commit 50b1ae6.

    python validacao/t1_rf/verificar_copia_50b1ae6.py

1. Recalcula o SHA-256 de cada arquivo e compara com o valor registrado
   (as quebras de linha CRLF do Windows são convertidas para LF antes).
2. Se o git e o histórico do repositório estiverem disponíveis, compara
   também o conteúdo com `git show 50b1ae6:<arquivo>`.
"""

import hashlib
import subprocess
from pathlib import Path

COMMIT = "50b1ae6"
PASTA = Path(__file__).resolve().parent / "m2_rf_50b1ae6"
RAIZ_PROJETO = Path(__file__).resolve().parents[2]

ESPERADO = {
    "protocol/decoder.py": "f11277fb78dcedc5c18c52e156c7fd80dc55036124b03204b45a9df0f45fb89d",
    "receiver/base_receiver.py": "7c26692c854ea147064448ccb4a81ca0dc00949798f1042f35876cf1f923dece",
    "receiver/serial_receiver.py": "37016d7f25f0a824b8e2c467d8153210111dc4844740ad20b607cfd41408f75a",
    "firmware/receptor_rf/receptor_rf.ino": "8773bb0d47bebb6ae3b506101e23712a558c1301a4155457a3b73ef8252d43b6",
}


def conteudo_lf(dados: bytes) -> bytes:
    return dados.replace(b"\r\n", b"\n")


def main():
    tudo_ok = True
    for nome, sha_esperado in ESPERADO.items():
        dados = conteudo_lf((PASTA / nome).read_bytes())
        sha = hashlib.sha256(dados).hexdigest()
        situacao = "idêntico" if sha == sha_esperado else "DIFERENTE"
        tudo_ok &= sha == sha_esperado

        try:
            original = subprocess.run(
                ["git", "show", f"{COMMIT}:{nome}"], cwd=RAIZ_PROJETO,
                capture_output=True, timeout=10, check=True,
            ).stdout
            git = "igual ao git" if conteudo_lf(original) == dados else "DIFERENTE do git"
            tudo_ok &= conteudo_lf(original) == dados
        except Exception:
            git = "git indisponível (conferido só pelo SHA-256)"

        print(f"{nome:40s} {situacao:10s} {git}")

    print("\nCópia íntegra." if tudo_ok else "\nATENÇÃO: a cópia foi alterada.")
    return 0 if tudo_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
