// ============================================================
// SPINO — Validação T2-USB: Módulo 1 EMULADO por USB (Arduino Uno ou Mega)
//
// Substitui a balança (células de carga + HX711) quando o maquinário não
// está disponível. Fala na USB serial o MESMO protocolo do firmware
// firmware/modulo1_balanca_usb (115200 baud), que o M2 da versão final lê:
//
//   AMOSTRA_KG=12.3 | MEDIA_KG=12.1 | PICO_ABS_KG=12.4 | BRUTO=-325112   (a cada 500 ms)
//   Tarando: deixe a balanca sem carga (20 amostras).
//   TARA=7/20 | BRUTO=8423190
//   Tara concluida. Offset=8423190
//
// Como no firmware real: 10 leituras/s; MEDIA_KG = média móvel das últimas
// 10 leituras; PICO_ABS_KG = maior |MEDIA_KG| desde a tara; tara de 20
// leituras ao ligar e a cada comando "t".
//
// Diferença: a carga não vem do HX711, e sim de PERFIS fixos. A tara de
// quando liga deixa a carga em zero; cada tara pedida pelo M2 ("novo" ou
// "Iniciar ensaio") começa o próximo perfil 3 s depois da tara:
//   U1 ruptura simples ... sobe até 12,3 kg e cai (S1)
//   U2 alívio e retorno .. sobe a 8 kg, cai a 1,2 kg por 3 s, volta e rompe a 14,2 kg (S2)
//   U3 carga alta ........ sobe até 25,4 kg e cai
// e depois recomeça em U1. O ensaio só termina quando o operador confirma no M2.
//
// Ligações: nenhuma, só o cabo USB (Uno ou Mega).
// ============================================================

// ---- PARÂMETROS ----
const unsigned long TIQUE_MS = 100;        // 10 leituras por segundo
const unsigned long INTERVALO_SERIAL = 500UL;
const uint8_t TOTAL_AMOSTRAS_TARA = 20;
const uint8_t TAMANHO_MEDIA = 10;
const long OFFSET = 8423190L;              // valor "bruto" fixo (só ilustrativo)
const long ESCALA_POR_KG = -26422L;        // escala do firmware real, arredondada (só para o BRUTO)

struct Segmento { uint16_t tiques; int32_t g0; int32_t g1; };
const Segmento U1[] = {{30, 0, 0}, {200, 0, 12300}, {30, 12300, 12300}, {5, 12300, 200}};
const Segmento U2[] = {{30, 0, 0}, {150, 0, 8000}, {10, 8000, 1200}, {30, 1200, 1200},
                       {10, 1200, 9500}, {100, 9500, 14200}, {5, 14200, 300}};
const Segmento U3[] = {{30, 0, 0}, {300, 0, 25400}, {20, 25400, 25400}, {5, 25400, 400}};
struct Perfil { const Segmento *segmentos; uint8_t quantidade; };
const Perfil PERFIS[] = {{U1, 4}, {U2, 7}, {U3, 4}};
const uint8_t TOTAL_PERFIS = sizeof(PERFIS) / sizeof(PERFIS[0]);

bool tarando = true;
bool taraPedida = false;     // tara pedida pelo M2 (e não a de quando liga)
uint8_t contadorTara = 0;
int8_t perfilAtivo = -1;     // -1 = sem carga
uint8_t proximoPerfil = 0;
uint16_t tique = 0;          // tiques desde o início do perfil
int32_t amostraG = 0;
int32_t amostras[TAMANHO_MEDIA];
int32_t somaMedia = 0;
uint8_t indiceMedia = 0, quantidadeMedia = 0;
int32_t mediaG = 0, picoG = 0;
bool temLeitura = false;
unsigned long proximoTique = 0, ultimoSerial = 0;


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

// Imprime gramas como kg com 1 casa decimal (ex.: 12345 -> 12.3), sem usar float.
void imprimirKg(int32_t g) {
  if (g < 0) { Serial.print('-'); g = -g; }
  int32_t decimos = (g + 50) / 100;
  Serial.print(decimos / 10);
  Serial.print('.');
  Serial.print(decimos % 10);
}

void iniciarTara(bool pedida) {
  tarando = true;
  taraPedida = pedida;
  contadorTara = 0;
  perfilAtivo = -1;
  amostraG = 0; picoG = 0; mediaG = 0;
  somaMedia = 0; indiceMedia = 0; quantidadeMedia = 0;
  for (uint8_t i = 0; i < TAMANHO_MEDIA; i++) amostras[i] = 0;
  temLeitura = false;
  Serial.println(F("Tarando: deixe a balanca sem carga (20 amostras)."));
}

void lerCargaEmulada() {
  if (tarando) {
    temLeitura = true;
    if (++contadorTara < TOTAL_AMOSTRAS_TARA) return;
    tarando = false;
    temLeitura = false;  // como no firmware: espera a primeira amostra após a tara
    Serial.print(F("Tara concluida. Offset="));
    Serial.println(OFFSET);
    if (taraPedida) {  // tara pedida pelo M2: começa o próximo perfil
      perfilAtivo = proximoPerfil;
      proximoPerfil = (proximoPerfil + 1) % TOTAL_PERFIS;
      tique = 0;
    }
    return;
  }

  amostraG = (perfilAtivo < 0) ? 0 : cargaPerfil(PERFIS[perfilAtivo], ++tique);
  somaMedia -= amostras[indiceMedia];
  amostras[indiceMedia] = amostraG;
  somaMedia += amostraG;
  indiceMedia = (indiceMedia + 1) % TAMANHO_MEDIA;
  if (quantidadeMedia < TAMANHO_MEDIA) quantidadeMedia++;
  mediaG = somaMedia / quantidadeMedia;
  int32_t magnitude = mediaG < 0 ? -mediaG : mediaG;
  if (magnitude > picoG) picoG = magnitude;
  temLeitura = true;
}

void mostrarNoPC() {
  unsigned long agora = millis();
  if (agora - ultimoSerial < INTERVALO_SERIAL) return;
  ultimoSerial = agora;

  if (tarando) {
    Serial.print(F("TARA="));
    Serial.print(contadorTara);
    Serial.print('/');
    Serial.print(TOTAL_AMOSTRAS_TARA);
    if (temLeitura) { Serial.print(F(" | BRUTO=")); Serial.print(OFFSET); }
    Serial.println();
    return;
  }
  if (!temLeitura) return;

  Serial.print(F("AMOSTRA_KG=")); imprimirKg(amostraG);
  Serial.print(F(" | MEDIA_KG=")); imprimirKg(mediaG);
  Serial.print(F(" | PICO_ABS_KG=")); imprimirKg(picoG);
  Serial.print(F(" | BRUTO="));
  Serial.println(OFFSET + (amostraG * ESCALA_POR_KG) / 1000L);  // g x escala/kg (cabe em 32 bits até ~80 kg)
}

void setup() {
  Serial.begin(115200);
  Serial.println(F("SPINO - M1 EMULADO via USB (sem celulas de carga) - validacao T2"));
  Serial.println(F("Protocolo igual ao firmware modulo1_balanca_usb | Monitor Serial=115200 baud"));
  Serial.println(F("Comando: t + Enviar para tarar; cada tara pedida inicia o proximo perfil de carga."));
  iniciarTara(false);
  proximoTique = millis();
}

void loop() {
  while (Serial.available() > 0) {
    char comando = Serial.read();
    if (comando == 't' || comando == 'T') iniciarTara(true);
  }
  if ((long)(millis() - proximoTique) >= 0) {
    proximoTique += TIQUE_MS;
    lerCargaEmulada();
  }
  mostrarNoPC();
}
