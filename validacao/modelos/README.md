# Modelos de metadados

Você **não precisa preencher estes arquivos à mão**. Cada script de coleta faz
as perguntas no terminal e grava sozinho o `metadados.json` da execução, em
`validacao/dados/<TESTE>/<data-hora>_<rótulo>/`. Os arquivos daqui mostram como
ele fica, para conferência e para citar no TCC.

| Arquivo | Gerado por |
|---|---|
| `metadados_T1_exemplo.json` | `t1_rf/coletar_t1.py` |
| `metadados_T2RF_exemplo.json` | `t2_rf/executar_m2_rf_registrado.py` |
| `metadados_T2_USB_exemplo.json` | `t2_usb/executar_m2_registrado.py` |
| `metadados_T4_exemplo.json` | `t2_usb/executar_m2_registrado.py --teste T4` |
| `m3_real_export_modelo.csv` | só se um dia usar o M3 real: copie para `validacao/dados/T2/m3_real_export.csv` e preencha `run_id` e a carga que o M3 registrou |

## Blocos do `metadados.json`

| Bloco | Conteúdo | Quem preenche |
|---|---|---|
| `condicoes` | distância, antena, alimentação, obstáculos, operador, observações… | você, respondendo às perguntas (Enter repete a resposta da execução anterior) |
| `parametros` / `m2` / `config_m2` | semente, número de quadros, porta, baud, endereço do M3, regras de colapso… | o script, a partir do código |
| `versao_codigo` | commit e branch do repositório; lista de arquivos versionados modificados (deve ficar vazia) | o script (`git`) |
| `sistema` | nome do computador, sistema operacional, versão do Python | o script |
| `inicio`, `fim`, `motivo_fim`, `contagem_bruta`, `linhas_gravadas` | horários e contagens simples da coleta | o script |
| `simulacao` (T1) | preenchido só nas execuções de treino (`--simular`); a análise as ignora | o script |
