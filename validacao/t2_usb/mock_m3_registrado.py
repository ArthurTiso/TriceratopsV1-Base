"""T2 (e T4) — Mock do Módulo 3 com exportação do que ele recebeu.

Roda o mesmo mock do repositório (sender/mock_modulo3_server.py), com as
mesmas regras e o mesmo comportamento de `python -m sender.mock_modulo3_server`,
e acrescenta o registro em CSV, sem alterar o mock:

    m3_requisicoes.csv  cada requisição recebida (rota e código de resposta)
    m3_leituras.csv     cada leitura aceita (started, sample, completed)
    m3_rupturas.csv     a carga registrada pelo mock em cada "completed"
    m3_admin.csv        ações da "comissão" (/mock/armar, iniciar, encerrar, cancelar)
    m3_estado.json      estado completo do mock (atualizado a cada 10 s e ao sair)

Uso, a partir da raiz do repositório:

    python validacao/t2_usb/mock_m3_registrado.py

Encerrar com Ctrl+C. Ao reiniciar, o mock começa vazio (como o original) e
grava numa pasta nova.
"""

import json
import os
import signal
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "validacao"))

from app.config import carregar_env  # noqa: E402
from sender.mock_modulo3_server import BancoMock, criar_handler  # noqa: E402

from comum import metadados  # noqa: E402
from comum.registro import RegistroCSV, instante, proxima_ordem  # noqa: E402

# ---------------------------------------------------------------------------
# PARÂMETROS
# ---------------------------------------------------------------------------
INTERVALO_EXPORTACAO_S = 10.0
EQUIPE_ARMADA_NO_INICIO = "MOCK001"  # igual ao __main__ do mock original

CAMPOS = {
    "requisicoes": ["ordem", "t_mono_s", "data_hora", "metodo", "rota", "codigo"],
    "leituras": ["ordem", "t_mono_s", "data_hora", "run_id", "equipe", "evento",
                 "elapsed_ms", "load_grams"],
    "rupturas": ["ordem", "t_mono_s", "data_hora", "run_id", "equipe",
                 "carga_registrada_g", "test_status"],
    "admin": ["ordem", "t_mono_s", "data_hora", "acao", "codigo"],
}


def _interromper(*_):
    raise KeyboardInterrupt


def exportar_estado(banco, caminho):
    with banco.lock:
        estado = {
            "exportado_em": metadados.agora_texto(),
            "equipes": banco.equipes,
            "dispositivos": sorted(banco.dispositivos),
            "ensaios": {
                run_id: {**{k: v for k, v in e.items() if k != "amostras"},
                         "amostras": {str(seq): list(l) for seq, l in e["amostras"].items()}}
                for run_id, e in banco.ensaios.items()
            },
        }
    temporario = Path(f"{caminho}.tmp")
    temporario.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporario, caminho)


def main():
    carregar_env()
    porta = int(os.getenv("SPINO_MOCK_PORT", "8000"))
    token = os.getenv("SPINO_MODULO3_TOKEN") or None
    device = os.getenv("SPINO_DEVICE_CODE", "M2-01").upper()

    banco = BancoMock()
    HandlerOriginal = criar_handler(banco, token, device_padrao=device)
    trava = threading.Lock()
    ja_registrados = {"eventos": 0}
    registros = {}  # abertos depois que a porta for reservada

    class HandlerComRegistro(HandlerOriginal):
        def send_response(self, code, message=None):
            self._codigo = code
            super().send_response(code, message)

        def do_GET(self):
            super().do_GET()
            t, data_hora = instante()
            codigo = getattr(self, "_codigo", None)
            registros["requisicoes"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                            metodo="GET", rota=self.path, codigo=codigo)
            if self.path.startswith("/mock/"):
                registros["admin"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                          acao=self.path, codigo=codigo)

        def do_POST(self):
            super().do_POST()
            t, data_hora = instante()
            registros["requisicoes"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                            metodo="POST", rota=self.path,
                                            codigo=getattr(self, "_codigo", None))
            # Leituras que o mock aceitou desde o último registro
            with trava, banco.lock:
                novos = banco.eventos[ja_registrados["eventos"]:]
                ja_registrados["eventos"] = len(banco.eventos)
                for equipe, evento, elapsed_ms, load_grams, run_id in novos:
                    registros["leituras"].gravar(
                        ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora, run_id=run_id,
                        equipe=equipe, evento=evento, elapsed_ms=elapsed_ms, load_grams=load_grams)
                    if evento == "completed":
                        registros["rupturas"].gravar(
                            ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora, run_id=run_id,
                            equipe=equipe,
                            carga_registrada_g=banco.equipes[equipe]["actual_load_grams"],
                            test_status=banco.equipes[equipe]["test_status"])

    try:
        servidor = ThreadingHTTPServer(("0.0.0.0", porta), HandlerComRegistro)  # como criar_servidor()
    except OSError as erro:
        print(f"ERRO: não consegui usar a porta {porta} ({erro}).")
        print("Provavelmente outro mock já está aberto: feche-o (Ctrl+C na janela dele) e tente de novo.")
        return 1

    pasta = metadados.nova_execucao("M3_mock", f"porta{porta}")
    for nome, campos in CAMPOS.items():
        registros[nome] = RegistroCSV(pasta / f"m3_{nome}.csv", campos)
    metadados.salvar(pasta, {
        "teste": "Mock do Módulo 3 (T2/T4)", "inicio": metadados.agora_texto(), "fim": None,
        "porta": porta, "token_exigido": bool(token), "device_code": device,
        "versao_codigo": metadados.versao_codigo(), "sistema": metadados.info_sistema(),
    })
    # "kill" no Linux encerra como o Ctrl+C, gravando a exportação final.
    signal.signal(signal.SIGTERM, _interromper)

    banco.armar(EQUIPE_ARMADA_NO_INICIO, device)
    print(f"🧪 Mock do Módulo 3 em http://127.0.0.1:{porta} — ensaio da {EQUIPE_ARMADA_NO_INICIO} já armado no {device}")
    base = f"http://127.0.0.1:{porta}/mock"
    print(f"   Admin simulado: {base}/armar/MOCK002 | {base}/iniciar | {base}/encerrar | {base}/cancelar")
    print(f"[validação] Registrando o mock em {pasta}")

    parar = threading.Event()

    def exportar_periodicamente():
        while not parar.wait(INTERVALO_EXPORTACAO_S):
            exportar_estado(banco, pasta / "m3_estado.json")

    threading.Thread(target=exportar_periodicamente, daemon=True).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando mock do Módulo 3...")
    finally:
        parar.set()
        servidor.server_close()
        exportar_estado(banco, pasta / "m3_estado.json")
        for registro in registros.values():
            registro.fechar()
        meta = metadados.ler(pasta)
        meta["fim"] = metadados.agora_texto()
        metadados.salvar(pasta, meta)
        print(f"[validação] Dados do mock em {pasta}")


if __name__ == "__main__":
    raise SystemExit(main())
