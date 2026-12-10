"""T1 — Quadros que o transmissor de teste (transmissor_t1.ino) envia.

O Arduino Uno e este arquivo usam o MESMO gerador pseudoaleatório, com a
MESMA semente. Assim, para cada número de sequência n, sabemos exatamente
quais valores de CM e CA deveriam chegar ao Raspberry Pi.

Gerador: congruencial linear de 32 bits (constantes do livro Numerical Recipes)

    estado <- (estado * 1664525 + 1013904223) mod 2^32
    valor  <- (estado >> 16) mod 10000          (0 a 9999, 4 dígitos)

Para cada quadro, na ordem: primeiro sorteia CM, depois CA.

Executar sozinho mostra os primeiros quadros, para comparar com o Monitor
Serial do Uno (teste de bancada):

    python validacao/t1_rf/gerador_t1.py
"""

import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# PARÂMETROS — devem ser IGUAIS aos do topo de transmissor_t1/transmissor_t1.ino
# ---------------------------------------------------------------------------
SEMENTE = 2026
TOTAL_QUADROS = 300
INTERVALO_MS = 500
BAT_FIXO = 100
DEF_FIXO = 50

# Usa a regra de checksum do próprio M2 (cópia do commit 50b1ae6).
sys.path.insert(0, str(Path(__file__).resolve().parent / "m2_rf_50b1ae6"))
from protocol.decoder import calcular_checksum  # noqa: E402

MULTIPLICADOR = 1664525
INCREMENTO = 1013904223
MASCARA_32_BITS = 0xFFFFFFFF

# Tempo de ar de um quadro na RadioHead RH_ASK (RH_ASK.cpp, função send):
# preâmbulo de 8 símbolos + 2 símbolos por byte de (1 contagem + 4 cabeçalho
# + 27 dados + 2 CRC); cada símbolo tem 6 bits.
SIMBOLOS_PREAMBULO = 8
BYTES_POR_PACOTE = 1 + 4 + 27 + 2
BITS_POR_QUADRO = (SIMBOLOS_PREAMBULO + 2 * BYTES_POR_PACOTE) * 6
TAXA_BPS = 2000


def tempo_de_ar_ms(taxa_bps=TAXA_BPS) -> float:
    return BITS_POR_QUADRO / taxa_bps * 1000


def quadros_esperados(semente=SEMENTE, total=TOTAL_QUADROS, bat=BAT_FIXO, deflexao=DEF_FIXO):
    """Devolve {n: dados do quadro n} para n = 1..total."""
    if not 1 <= total <= 9999:
        raise ValueError("TOTAL_QUADROS precisa caber nos 4 dígitos de TEM (1 a 9999)")
    estado = semente & MASCARA_32_BITS

    def proximo_valor():
        nonlocal estado
        estado = (estado * MULTIPLICADOR + INCREMENTO) & MASCARA_32_BITS
        return (estado >> 16) % 10000

    quadros = {}
    for n in range(1, total + 1):
        cm = proximo_valor()
        ca = proximo_valor()
        flag = n % 2
        corpo = f"{bat:03d}{cm:04d}{ca:04d}{deflexao:03d}{n:04d}{flag:1d}"
        chk = calcular_checksum(corpo)
        quadros[n] = {
            "bat": bat, "cm": cm, "ca": ca, "def": deflexao, "tem": n, "flag": flag,
            "chk": chk, "quadro": f"***{corpo}{chk}###",
        }
    return quadros


if __name__ == "__main__":
    quadros = quadros_esperados()
    print(f"Semente {SEMENTE}, {TOTAL_QUADROS} quadros, intervalo {INTERVALO_MS} ms")
    print(f"Tempo de ar de um quadro a {TAXA_BPS} bps: {BITS_POR_QUADRO} bits = {tempo_de_ar_ms():.0f} ms")
    print(f"Duração de uma repetição: {TOTAL_QUADROS * INTERVALO_MS / 1000:.0f} s\n")
    for n in (1, 2, 3, 4, 5, TOTAL_QUADROS):
        q = quadros[n]
        print(f"seq={n:4d}  {q['quadro']}  (CM={q['cm']:4d} CA={q['ca']:4d} F={q['flag']})")
