// ============================================================
// SPINO — Validação T2-RF: Módulo 1 EMULADO (Arduino Uno + transmissor 433 MHz)
//
// Substitui o Módulo 1 quando o maquinário (células de carga + HX711) não
// está disponível. Não lê sensor nenhum: a carga vem de PERFIS fixos
// (rampas, alívio, queda), e o restante segue a lógica do firmware do Módulo 1
// da configuração RF, como descrita no simulador do commit 50b1ae6
// (receiver/simulated_receiver.py):
//
//   INICIO (3 s) e TARANDO (2 s): sem transmissão;
//   MONITORANDO: 10 leituras/s; CA = média de janelas de 2 s; CM = maior CA;
//                um quadro a cada 500 ms e um quadro imediato após a tara;
//   COLAPSO: janela fecha com CA <= 20% de CM e CM >= 2 kg -> quadro imediato
//            e repetição do quadro final (tempo congelado) por 8 s; depois
//            volta a INICIO e passa ao próximo perfil.
//
// Quadro: *** BAT CM CA DEF TEM F CHK ###  (BAT = DEF = 0, como no M1 real)
// Rádio: RadioHead RH_ASK a 2000 bps, igual ao receptor_rf (commit 50b1ae6).
//
// Tudo é calculado com inteiros (gramas, tiques de 100 ms), por isso
// validacao/t2_rf/perfis_m1.py sabe exatamente cada quadro que sai daqui.
// PARÂMETROS E PERFIS DEVEM SER IGUAIS AOS DE perfis_m1.py.
//
// Uso: ligar ou apertar RESET -> LED pisca rápido por 5 s -> executa os 5
// perfis em sequência (~3,5 min) -> LED aceso fixo = terminou.
// Monitor Serial (opcional, bancada): 115200 baud.
//
// Ligações (Arduino Uno -> módulo transmissor 433 MHz), iguais às do T1:
//   D12 -> DATA     5V -> VCC     GND -> GND     antena 17,3 cm no ponto ANT
// Os pinos 11 (RX) e 10 (PTT) ficam reservados pela RH_ASK, sem ligação.
// ============================================================

#include <RH_ASK.h>
#include <SPI.h>  // exigido pela RadioHead, mesmo sem usar SPI

// ---- PARÂMETROS (iguais aos de perfis_m1.py) ----
const bool FIRMWARE_CORRIGIDO = false;  // false: flag 1 durante todo o ensaio (firmware da época)
const unsigned long TIQUE_MS = 100;
const uint16_t TIQUES_JANELA = 20;
const uint16_t TIQUES_QUADRO = 5;
const uint16_t TIQUES_COLAPSO = 80;
const uint16_t TIQUES_INICIO = 30;
const uint16_t TIQUES_TARA = 20;
const unsigned long ESPERA_INICIAL_MS = 5000UL;
const int32_t PESO_MINIMO_COLAPSO_G = 2000;
const int32_t FRACAO_COLAPSO_PCT = 20;

// ---- PERFIS: {duração em tiques, carga inicial (g), carga final (g)} ----
struct Segmento { uint16_t tiques; int32_t g0; int32_t g1; };
const Segmento P1[] = {{200, 0, 5000}, {40, 5000, 5000}, {30, 5000, 300}};
const Segmento P2[] = {{160, 0, 8000}, {20, 8000, 4500}, {40, 4500, 4500},
                       {80, 4500, 10400}, {20, 10400, 10400}, {20, 10400, 500}};
const Segmento P3[] = {{60, 0, 15300}, {20, 15300, 15300}, {10, 15300, 200}};
const Segmento P4[] = {{200, 0, 21000}, {40, 21000, 3000}};
const Segmento P5[] = {{300, 0, 45670}, {20, 45670, 45670}, {10, 45670, 600}};

struct Perfil { const Segmento *segmentos; uint8_t quantidade; };
const Perfil PERFIS[] = {{P1, 3}, {P2, 6}, {P3, 3}, {P4, 2}, {P5, 3}};
const uint8_t TOTAL_PERFIS = sizeof(PERFIS) / sizeof(PERFIS[0]);

// ---- Pinos ----
const uint8_t PIN_RF_TX = 12;
const uint8_t PIN_RF_RX_UNUSED = 11;
const uint8_t PIN_RF_PTT_UNUSED = 10;
const uint8_t PIN_LED = LED_BUILTIN;

RH_ASK radio(2000, PIN_RF_RX_UNUSED, PIN_RF_TX, PIN_RF_PTT_UNUSED, false);

enum Estado { INICIO, TARANDO, MONITORANDO, COLAPSO, FIM };
Estado estado = INICIO;

uint8_t perfilAtual = 0;
uint16_t contador = 0;   // tiques no estado atual (INICIO, TARANDO, COLAPSO)
uint16_t tique = 0;      // tiques desde a tara (MONITORANDO)
int32_t somaJanela = 0;
int32_t cargaMaxima = 0; // CM em gramas
int32_t cargaAtual = 0;  // CA em gramas (média da última janela)
char quadro[28];         // 27 caracteres + '\0'
unsigned long proximoTique = 0;


// Carga do perfil no tique n (n = 1, 2, ...): interpolação linear inteira.
int32_t cargaPerfil(const Perfil &p, uint16_t n) {
  uint16_t inicio = 0;
  for (uint8_t i = 0; i < p.quantidade; i++) {
    const Segmento &s = p.segmentos[i];
    if (n <= inicio + s.tiques) {
      return s.g0 + ((s.g1 - s.g0) * (int32_t)(n - inicio)) / (int32_t)s.tiques;
    }
    inicio += s.tiques;
  }
  return p.segmentos[p.quantidade - 1].g1;
}

// Gramas -> kg x 10 arredondado, limitado a 4 dígitos (como pesoParaCampo).
unsigned campo(int32_t g) {
  int32_t v = (g + 50) / 100;
  if (v < 0) v = 0;
  if (v > 9999) v = 9999;
  return (unsigned)v;
}

void montarQuadro(uint16_t tem, uint8_t flag) {
  char corpo[20];
  snprintf(corpo, sizeof(corpo), "%03u%04u%04u%03u%04u%1u",
           0u, campo(cargaMaxima), campo(cargaAtual), 0u, (unsigned)tem, (unsigned)flag);
  unsigned soma = (corpo[16] - '0') + (corpo[17] - '0') + (corpo[18] - '0');
  snprintf(quadro, sizeof(quadro), "***%s%02u###", corpo, soma % 100);
}

void enviarQuadro(const char *nomeEstado) {
  radio.send((uint8_t *)quadro, 27);  // não espera terminar: os tiques seguem no tempo
  digitalWrite(PIN_LED, !digitalRead(PIN_LED));
  Serial.print('P'); Serial.print(perfilAtual + 1);
  Serial.print(F(" tique=")); Serial.print(tique);
  Serial.print(' '); Serial.print(nomeEstado);
  Serial.print(' '); Serial.println(quadro);
}

void avancar() {
  uint8_t flagEnsaio = FIRMWARE_CORRIGIDO ? 0 : 1;

  switch (estado) {
    case INICIO:
      if (++contador >= TIQUES_INICIO) { estado = TARANDO; contador = 0; }
      break;

    case TARANDO:
      if (++contador >= TIQUES_TARA) {
        estado = MONITORANDO;
        tique = 0; somaJanela = 0; cargaMaxima = 0; cargaAtual = 0;
        montarQuadro(0, flagEnsaio);
        enviarQuadro("MONITORANDO");  // quadro imediato após a tara
      }
      break;

    case MONITORANDO:
      tique++;
      somaJanela += cargaPerfil(PERFIS[perfilAtual], tique);
      if (tique % TIQUES_JANELA == 0) {
        cargaAtual = (somaJanela + TIQUES_JANELA / 2) / TIQUES_JANELA;
        somaJanela = 0;
        if (cargaAtual > cargaMaxima) cargaMaxima = cargaAtual;
        if (cargaMaxima >= PESO_MINIMO_COLAPSO_G &&
            cargaAtual * 100 <= cargaMaxima * FRACAO_COLAPSO_PCT) {
          montarQuadro(tique / 10, 1);   // tempo congela no colapso
          enviarQuadro("COLAPSO");
          estado = COLAPSO;
          contador = 0;
          break;
        }
      }
      if (tique % TIQUES_QUADRO == 0) {
        montarQuadro(tique / 10, flagEnsaio);
        enviarQuadro("MONITORANDO");
      }
      break;

    case COLAPSO:
      contador++;
      if (contador % TIQUES_QUADRO == 0) enviarQuadro("COLAPSO");  // repete o quadro final
      if (contador >= TIQUES_COLAPSO) {
        contador = 0;
        perfilAtual++;
        estado = (perfilAtual < TOTAL_PERFIS) ? INICIO : FIM;
        if (estado == FIM) Serial.println(F("FIM: todos os perfis executados."));
      }
      break;

    case FIM:
      digitalWrite(PIN_LED, HIGH);
      break;
  }
}

void setup() {
  pinMode(PIN_LED, OUTPUT);
  Serial.begin(115200);
  if (!radio.init()) {
    Serial.println(F("ERRO: radio RH_ASK nao inicializou"));
    while (true) { digitalWrite(PIN_LED, !digitalRead(PIN_LED)); delay(1000); }
  }
  Serial.println(F("SPINO T2-RF - Modulo 1 emulado (sem celulas de carga)"));
  Serial.print(F("Perfis=")); Serial.print(TOTAL_PERFIS);
  Serial.print(F(" | Firmware corrigido=")); Serial.println(FIRMWARE_CORRIGIDO ? 1 : 0);

  unsigned long inicio = millis();
  while (millis() - inicio < ESPERA_INICIAL_MS) {
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
    delay(100);
  }
  digitalWrite(PIN_LED, LOW);
  proximoTique = millis();
}

void loop() {
  if ((long)(millis() - proximoTique) < 0) return;
  proximoTique += TIQUE_MS;
  avancar();
}
