"""Cópia da saída do terminal em arquivo (terminal.log), com a hora de cada linha."""

import threading
from datetime import datetime


class SaidaDuplicada:
    """Escreve no terminal e também num arquivo, com a hora no início de cada linha.

    Uso: sys.stdout = SaidaDuplicada(sys.__stdout__, arquivo_aberto)
    """

    def __init__(self, original, arquivo):
        self._original = original
        self._arquivo = arquivo
        self._inicio_de_linha = True
        self._trava = threading.Lock()

    def write(self, texto):
        self._original.write(texto)
        with self._trava:
            if self._arquivo.closed:
                return len(texto)
            for pedaco in texto.splitlines(keepends=True):
                if self._inicio_de_linha:
                    self._arquivo.write(datetime.now().strftime("%H:%M:%S.%f")[:-3] + " ")
                self._arquivo.write(pedaco)
                self._inicio_de_linha = pedaco.endswith("\n")
            self._arquivo.flush()
        return len(texto)

    def flush(self):
        self._original.flush()
        if not self._arquivo.closed:
            self._arquivo.flush()

    def __getattr__(self, nome):
        return getattr(self._original, nome)
