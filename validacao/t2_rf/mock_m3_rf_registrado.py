"""T2-RF — Mock do Módulo 3 da época do commit 50b1ae6, com registro em CSV.

O M2 da configuração RF usa o contrato antigo do Módulo 3 (team_code, sem
ensaio armado). Por isso o mock usado é o do próprio commit 50b1ae6
(sender/mock_modulo3_server.py daquela pasta), sem alterações. Este script
apenas o executa e registra:

    m3_requisicoes.csv  cada POST recebido (código de resposta)
    m3_leituras.csv     cada leitura aceita (equipe, evento, tempo, carga)
    m3_rupturas.csv     a carga de ruptura registrada em cada "completed"
    m3_estado.json      estado completo (a cada 10 s e ao sair)

Regra do mock da época: no "completed", a carga de ruptura registrada é o
MAIOR load_grams já recebido daquela equipe (inclusive de ensaios anteriores).

Uso (no Pi, na pasta do repositório da branch validacao-tcc):

    python validacao/t2_rf/mock_m3_rf_registrado.py
"""

import argparse
import json
import os
import signal
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "validacao"))

from comum import metadados  # noqa: E402
from comum.registro import RegistroCSV, instante, proxima_ordem  # noqa: E402

PASTA_M2_RF_PADRAO = RAIZ.parent / "spino-rf-50b1ae6"
TOKEN_PADRAO = "validacao-tcc"   # o mesmo de executar_m2_rf_registrado.py
PORTA_PADRAO = 8000
INTERVALO_EXPORTACAO_S = 10.0

CAMPOS = {
    "requisicoes": ["ordem", "t_mono_s", "data_hora", "metodo", "rota", "codigo"],
    "leituras": ["ordem", "t_mono_s", "data_hora", "equipe", "evento", "elapsed_ms", "load_grams"],
    "rupturas": ["ordem", "t_mono_s", "data_hora", "equipe", "carga_registrada_g", "test_status"],
}


def _interromper(*_):
    raise KeyboardInterrupt


def main():
    p = argparse.ArgumentParser(description="Mock do M3 (commit 50b1ae6) com registro")
    p.add_argument("--m2", default=str(PASTA_M2_RF_PADRAO))
    p.add_argument("--token", default=TOKEN_PADRAO)
    p.add_argument("--porta", type=int, default=PORTA_PADRAO)
    args = p.parse_args()

    pasta_m2 = Path(args.m2).expanduser().resolve()
    sys.path.insert(0, str(pasta_m2))
    from sender.mock_modulo3_server import ROTA, BancoMock, criar_handler

    banco = BancoMock()
    HandlerOriginal = criar_handler(banco, args.token)
    trava = threading.Lock()
    ja_registrados = {"eventos": 0}
    registros = {}

    class HandlerComRegistro(HandlerOriginal):
        def send_response(self, code, message=None):
            self._codigo = code
            super().send_response(code, message)

        def do_POST(self):
            super().do_POST()
            t, data_hora = instante()
            registros["requisicoes"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                            metodo="POST", rota=self.path,
                                            codigo=getattr(self, "_codigo", None))
            with trava, banco.lock:
                novos = banco.eventos[ja_registrados["eventos"]:]
                ja_registrados["eventos"] = len(banco.eventos)
                for equipe, evento, elapsed_ms, load_grams in novos:
                    registros["leituras"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                                 equipe=equipe, evento=evento, elapsed_ms=elapsed_ms,
                                                 load_grams=load_grams)
                    if evento == "completed":
                        registros["rupturas"].gravar(
                            ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora, equipe=equipe,
                            carga_registrada_g=banco.equipes[equipe]["actual_load_grams"],
                            test_status=banco.equipes[equipe]["test_status"])

    try:
        servidor = ThreadingHTTPServer(("0.0.0.0", args.porta), HandlerComRegistro)
    except OSError as erro:
        print(f"ERRO: não consegui usar a porta {args.porta} ({erro}). Outro mock já está aberto?")
        return 1

    pasta = metadados.nova_execucao("M3_mock_rf", f"porta{args.porta}")
    for nome, campos in CAMPOS.items():
        registros[nome] = RegistroCSV(pasta / f"m3_{nome}.csv", campos)
    metadados.salvar(pasta, {"teste": "Mock do Módulo 3 do commit 50b1ae6 (T2-RF)",
                             "inicio": metadados.agora_texto(), "fim": None, "porta": args.porta,
                             "pasta_m2": str(pasta_m2), "versao_codigo": metadados.versao_codigo(),
                             "sistema": metadados.info_sistema()})

    def exportar():
        with banco.lock:
            estado = {"exportado_em": metadados.agora_texto(), "equipes": banco.equipes,
                      "amostras": banco.amostras}
        temporario = pasta / "m3_estado.json.tmp"
        temporario.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporario, pasta / "m3_estado.json")

    parar = threading.Event()

    def exportar_periodicamente():
        while not parar.wait(INTERVALO_EXPORTACAO_S):
            exportar()

    threading.Thread(target=exportar_periodicamente, daemon=True).start()
    signal.signal(signal.SIGTERM, _interromper)
    print(f"🧪 Mock do Módulo 3 (commit 50b1ae6) em http://localhost:{args.porta}{ROTA}")
    print(f"   Token exigido: {args.token} | equipes: {', '.join(banco.equipes)}")
    print(f"[validação] Registrando o mock em {pasta}")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando mock do Módulo 3...")
    finally:
        parar.set()
        servidor.server_close()
        exportar()
        for registro in registros.values():
            registro.fechar()
        meta = metadados.ler(pasta)
        meta["fim"] = metadados.agora_texto()
        metadados.salvar(pasta, meta)
        print(f"[validação] Dados do mock em {pasta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
