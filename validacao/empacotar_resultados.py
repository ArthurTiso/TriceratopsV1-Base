"""Gera os resumos e junta tudo num .zip para enviar ao chat de escrita do TCC.

    python validacao/empacotar_resultados.py

1. Roda a análise de cada teste que tiver dados (T1, T2-RF, T2-USB, T3, T4).
2. Cria validacao/envio_resultados_<data-hora>.zip com:
       dados/    (CSVs brutos, metadados.json, terminal.log de cada execução)
       resumos/  (tabelas CSV e Markdown)
       fotos/    (se você criar a pasta validacao/fotos e colocar as fotos lá)
   As execuções de treino (--simular) também vão, marcadas no metadados.json.
"""

import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

PASTA_VALIDACAO = Path(__file__).resolve().parent
RAIZ = PASTA_VALIDACAO.parent

ANALISES = [
    ("T1", "t1_rf/analisar_t1.py"),
    ("T2RF", "t2_rf/analisar_t2_rf.py"),
    ("T2", "t2_usb/analisar_t2.py"),
    ("T3", "t3_cobertura/analisar_t3.py"),
    ("T4", "t4_desempenho/analisar_t4.py"),
]
PASTAS_INCLUIDAS = ("dados", "resumos", "fotos")
IGNORAR = {".coverage", "ultimas_respostas.json", "EM_EXECUCAO"}


def main():
    for teste, script in ANALISES:
        if any((PASTA_VALIDACAO / "dados" / teste).glob("*/metadados.json")):
            print(f"== Análise {teste} ==")
            resultado = subprocess.run([sys.executable, str(PASTA_VALIDACAO / script)], cwd=RAIZ)
            if resultado.returncode != 0:
                print(f"   (a análise {teste} terminou com erro; os dados brutos vão mesmo assim)")

    destino = PASTA_VALIDACAO / f"envio_resultados_{datetime.now():%Y%m%d-%H%M}.zip"
    arquivos = 0
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as zipado:
        for nome in PASTAS_INCLUIDAS:
            pasta = PASTA_VALIDACAO / nome
            if not pasta.exists():
                continue
            for arquivo in sorted(pasta.rglob("*")):
                if arquivo.is_file() and arquivo.name not in IGNORAR:
                    zipado.write(arquivo, arquivo.relative_to(PASTA_VALIDACAO))
                    arquivos += 1
    print(f"\n{arquivos} arquivos em {destino} ({destino.stat().st_size / 1024:.0f} KB)")
    print("Envie esse .zip no chat de escrita, junto com a foto da folha de anotações.")


if __name__ == "__main__":
    main()
