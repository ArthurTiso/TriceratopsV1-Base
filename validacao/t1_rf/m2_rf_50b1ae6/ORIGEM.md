# Origem desta pasta

Cópia **sem nenhuma alteração** de arquivos do commit
[`50b1ae6`](https://github.com/ArthurTiso/TriceratopsV1-Base/commit/50b1ae6691ed135b3b986a9b27998dae641f7f50)
("Módulo 2: receptor serial, ciclo de ensaio e integração com o Módulo 3"),
a versão do M2 da **configuração RF** (Arduino receptor + Raspberry Pi).

O teste T1 usa esses arquivos para que a recepção e a decodificação sejam
exatamente as do M2 daquela configuração. A branch final
(`modulo2-notebook-usb`) já não tem esses arquivos.

| Arquivo | Função no T1 | SHA-256 (conteúdo com quebras de linha LF) |
|---|---|---|
| `protocol/decoder.py` | `ProtocolDecoder` e `calcular_checksum` | `f11277fb78dcedc5c18c52e156c7fd80dc55036124b03204b45a9df0f45fb89d` |
| `receiver/base_receiver.py` | classe base do receptor | `7c26692c854ea147064448ccb4a81ca0dc00949798f1042f35876cf1f923dece` |
| `receiver/serial_receiver.py` | `SerialReceiver` (lê a USB serial e filtra os quadros) | `37016d7f25f0a824b8e2c467d8153210111dc4844740ad20b607cfd41408f75a` |
| `firmware/receptor_rf/receptor_rf.ino` | firmware do Arduino Mega receptor (gravar sem alterar) | `8773bb0d47bebb6ae3b506101e23712a558c1301a4155457a3b73ef8252d43b6` |

Para conferir que a cópia continua idêntica:

```bash
python validacao/t1_rf/verificar_copia_50b1ae6.py
```

O script recalcula os SHA-256 (ignorando a conversão de quebra de linha que o
Git faz no Windows) e, se o repositório estiver disponível, compara também
com `git show 50b1ae6:<arquivo>`.
