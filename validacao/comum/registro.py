"""Gravação dos dados brutos em CSV.

Regras usadas em todos os testes:

* um arquivo CSV por tipo de dado, com cabeçalho, separador vírgula e ponto
  decimal (formato aceito por qualquer programa de análise);
* cada linha é gravada e enviada ao disco na hora (flush), para que nada se
  perca se o programa for fechado de repente;
* cada linha recebe um número de ordem global (``ordem``), único entre todos os
  CSVs da mesma execução. Ele dá a ordem exata dos acontecimentos, mesmo quando
  dois registros têm o mesmo instante;
* o instante é gravado de duas formas: ``t_mono_s`` (relógio monotônico do
  Python, em segundos, bom para medir intervalos) e ``data_hora`` (relógio do
  sistema, para localizar o registro no dia).
"""

import csv
import itertools
import threading
import time
from datetime import datetime
from pathlib import Path

_contador = itertools.count(1)
_trava_contador = threading.Lock()


def proxima_ordem() -> int:
    """Número de ordem global (1, 2, 3...), seguro para várias threads."""
    with _trava_contador:
        return next(_contador)


def instante():
    """Devolve (t_mono_s, data_hora) do momento atual."""
    return round(time.monotonic(), 6), datetime.now().isoformat(timespec="milliseconds")


class RegistroCSV:
    """Arquivo CSV gravado linha a linha. Pode ser usado por várias threads."""

    def __init__(self, caminho, campos):
        self.caminho = Path(caminho)
        self.campos = list(campos)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self._trava = threading.Lock()
        self._arquivo = open(self.caminho, "w", encoding="utf-8", newline="")
        self._escritor = csv.DictWriter(self._arquivo, fieldnames=self.campos, extrasaction="ignore")
        self._escritor.writeheader()
        self._arquivo.flush()
        self.linhas = 0

    def gravar(self, **valores):
        with self._trava:
            if self._arquivo.closed:
                return
            self._escritor.writerow({campo: _texto(valores.get(campo)) for campo in self.campos})
            self._arquivo.flush()
            self.linhas += 1

    def fechar(self):
        with self._trava:
            if not self._arquivo.closed:
                self._arquivo.close()


def _texto(valor):
    """None vira célula vazia; booleanos viram 1/0; o resto vai como está."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return int(valor)
    return valor


def ler_csv(caminho):
    """Lê um CSV gravado por RegistroCSV e devolve uma lista de dicionários."""
    with open(caminho, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))
