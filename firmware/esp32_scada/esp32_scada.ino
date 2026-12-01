/*
 * Mini-SCADA — Firmware ESP32 (RTU + Controle PI/PID de Rastreador Solar)
 * ----------------------------------------------------------------------
 * Lê sensores (ou simula leituras), executa controle PI/PID discreto para
 * comandar um motor de passo (NEMA 17 + driver A4988/DRV8825) ajustando o
 * ângulo de ataque de placas solares e publica a telemetria via MQTT.
 *
 * Bibliotecas necessárias (instalar pelo Library Manager da Arduino IDE):
 *   - PubSubClient (Nick O'Leary)
 *   - DHT sensor library (Adafruit) -> apenas se usar DHT22 físico
 *
 * Tópicos publicados:
 *   scada/temp_01/data        -> temperatura (°C)
 *   scada/tensao_01/data      -> tensão (V)
 *   scada/angulo_sol/data     -> ângulo estimado do Sol / setpoint (°)
 *   scada/angulo_placa/data   -> ângulo atual da placa solar (°)
 *   scada/potencia_solar/data -> potência solar estimada (W)
 *   scada/erro_pid/data       -> erro angular setpoint - placa (°)
 *
 * Tópico assinado (telecomando PI/PID):
 *   scada/pid/cmd             -> JSON com kp, ki, kd, modo, setpoint_manual, perturbacao
 */

#include <WiFi.h>
#include <PubSubClient.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

// ---------- CONFIGURAÇÃO — AJUSTE AQUI ----------
const char* WIFI_SSID   = "SEU_WIFI";
const char* WIFI_PASS   = "SUA_SENHA";
const char* MQTT_BROKER = "192.168.0.10";   // IP do Mosquitto ou broker em nuvem
const int   MQTT_PORT   = 1883;
const char* DEVICE_ID   = "esp32_01";
const char* TOPICO_CMD  = "scada/pid/cmd";

// Intervalo entre ciclos de controle e publicação (ms)
const unsigned long INTERVALO_PUBLICACAO = 3000;

// ---------- HARDWARE DO RASTREADOR SOLAR (MOTOR DE PASSO + LDRs) ----------
#define STEP_PIN       18
#define DIR_PIN        19
#define ENABLE_PIN     21
#define LDR_LESTE_PIN  32
#define LDR_OESTE_PIN  33

// Descomente para acionar fisicamente os pinos STEP/DIR em hardware real
// #define USAR_MOTOR_FISICO
// #define USAR_LDR_FISICO

// ---------- PARÂMETROS DO MOTOR DE PASSO E CONTROLADOR PI/PID ----------
const float GRAUS_POR_PASSO   = 0.45f;   // 1.8° / 4 (microstepping 1/4)
const float ANGULO_MIN        = 15.0f;
const float ANGULO_MAX        = 165.0f;
const float VEL_ANGULAR_MAX   = 18.0f;   // °/s
const float DEADBAND_GRAUS    = 0.45f;   // 1 micropasso
const float LIMITE_INTEGRAL   = 25.0f;
const float POTENCIA_NOMINAL  = 500.0f;  // W

float kp = 0.30f;
float ki = 0.04f;
float kd = 0.04f; // Defina kd = 0.0f para operar como controlador PI puro

float integralPid     = 0.0f;
float erroAnteriorPid = 0.0f;
bool  primeiroCiclo   = true;

bool  modoManual      = false;
float setpointManual  = 90.0f;
float anguloSol       = 45.0f;
float direcaoSol      = 1.0f;
float anguloPlaca     = 90.0f;

// ---------- USO DE SENSOR DE TEMPERATURA REAL (opcional) ----------
// #include <DHT.h>
// #define DHT_PIN 4
// #define DHT_TYPE DHT22
// DHT dht(DHT_PIN, DHT_TYPE);

WiFiClient espClient;
PubSubClient mqttClient(espClient);

unsigned long ultimaPublicacao = 0;

float limitarFaixa(float v, float minimo, float maximo) {
  if (v < minimo) return minimo;
  if (v > maximo) return maximo;
  return v;
}

bool extrairCampoJson(const char* json, const char* chave, float* destino) {
  char padrao[40];
  snprintf(padrao, sizeof(padrao), "\"%s\"", chave);
  const char* pos = strstr(json, padrao);
  if (!pos) return false;

  const char* doisPontos = strchr(pos + strlen(padrao), ':');
  if (!doisPontos) return false;

  *destino = strtof(doisPontos + 1, nullptr);
  return true;
}

void onMqttMessage(char* topic, byte* payload, unsigned int length) {
  if (strcmp(topic, TOPICO_CMD) != 0) return;

  char msg[256];
  unsigned int tamanho = (length < sizeof(msg) - 1) ? length : (sizeof(msg) - 1);
  memcpy(msg, payload, tamanho);
  msg[tamanho] = '\0';

  float val = 0.0f;
  if (extrairCampoJson(msg, "kp", &val) && val >= 0.0f) kp = val;
  if (extrairCampoJson(msg, "ki", &val) && val >= 0.0f) {
    ki = val;
    if (ki == 0.0f) integralPid = 0.0f;
  }
  if (extrairCampoJson(msg, "kd", &val) && val >= 0.0f) kd = val;
  if (extrairCampoJson(msg, "setpoint_manual", &val)) {
    setpointManual = limitarFaixa(val, ANGULO_MIN, ANGULO_MAX);
  }
  if (extrairCampoJson(msg, "perturbacao", &val)) {
    anguloPlaca = limitarFaixa(anguloPlaca + val, ANGULO_MIN, ANGULO_MAX);
  }
  if (strstr(msg, "\"manual\"") != nullptr) modoManual = true;
  if (strstr(msg, "\"auto\"") != nullptr)   modoManual = false;
  if (strstr(msg, "\"resetar\":true") != nullptr || strstr(msg, "\"resetar\": true") != nullptr) {
    integralPid = 0.0f;
    primeiroCiclo = true;
  }
}

void conectarWiFi() {
  Serial.print("Conectando ao WiFi");
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi conectado. IP: " + WiFi.localIP().toString());
}

void conectarMQTT() {
  while (!mqttClient.connected()) {
    Serial.print("Conectando ao broker MQTT...");
    String clientId = String(DEVICE_ID) + "-" + String(random(0xffff), HEX);
    if (mqttClient.connect(clientId.c_str())) {
      Serial.println(" conectado!");
      mqttClient.subscribe(TOPICO_CMD);
    } else {
      Serial.print(" falhou, rc=");
      Serial.print(mqttClient.state());
      Serial.println(" tentando novamente em 3s");
      delay(3000);
    }
  }
}

// ---------- LEITURA DE SENSORES E ATUAÇÃO DO MOTOR DE PASSO ----------

float lerTemperatura() {
  // Versão simulada — substitua por: return dht.readTemperature();
  float base = 25.0f;
  float ruido = (random(-50, 50) / 10.0f);
  return base + ruido;
}

float lerTensao() {
  // Versão simulada — substitua pela leitura do ADC com divisor resistivo
  float base = 220.0f;
  float ruido = (random(-100, 100) / 10.0f);
  return base + ruido;
}

float lerAnguloSolar(float dt) {
#ifdef USAR_LDR_FISICO
  int leste = analogRead(LDR_LESTE_PIN);
  int oeste = analogRead(LDR_OESTE_PIN);
  float diferenca = (oeste - leste) / 4095.0f;
  anguloSol = limitarFaixa(anguloPlaca + diferenca * 45.0f, ANGULO_MIN, ANGULO_MAX);
#else
  anguloSol += direcaoSol * 1.2f * dt;
  if (anguloSol >= ANGULO_MAX) {
    anguloSol = ANGULO_MAX;
    direcaoSol = -1.0f;
  } else if (anguloSol <= ANGULO_MIN) {
    anguloSol = ANGULO_MIN;
    direcaoSol = 1.0f;
  }
#endif
  return anguloSol;
}

float calcularPID(float setpoint, float medicao, float dt) {
  if (dt <= 0.0f) return 0.0f;

  float erro = setpoint - medicao;
  if (fabsf(erro) <= DEADBAND_GRAUS) {
    erroAnteriorPid = erro;
    primeiroCiclo = false;
    return 0.0f;
  }

  float p = kp * erro;
  float d = primeiroCiclo ? 0.0f : kd * ((erro - erroAnteriorPid) / dt);
  erroAnteriorPid = erro;
  primeiroCiclo = false;

  float integralCandidata = limitarFaixa(integralPid + erro * dt, -LIMITE_INTEGRAL, LIMITE_INTEGRAL);
  float saidaCandidata = p + (ki * integralCandidata) + d;

  // Anti-windup condicional
  if (fabsf(saidaCandidata) <= VEL_ANGULAR_MAX || (erro * saidaCandidata) < 0.0f) {
    integralPid = integralCandidata;
  }

  float saida = p + (ki * integralPid) + d;
  return limitarFaixa(saida, -VEL_ANGULAR_MAX, VEL_ANGULAR_MAX);
}

void moverMotorPasso(int passos) {
  if (passos == 0) return;

#ifdef USAR_MOTOR_FISICO
  digitalWrite(ENABLE_PIN, LOW);
  digitalWrite(DIR_PIN, (passos > 0) ? HIGH : LOW);
  int total = abs(passos);
  for (int i = 0; i < total; i++) {
    digitalWrite(STEP_PIN, HIGH);
    delayMicroseconds(800);
    digitalWrite(STEP_PIN, LOW);
    delayMicroseconds(800);
  }
#endif
}

float calcularPotenciaSolar(float solGraus, float placaGraus) {
  float irradiancia = sinf(solGraus * DEG_TO_RAD);
  if (irradiancia < 0.25f) irradiancia = 0.25f;

  float fatorAtaque = cosf((solGraus - placaGraus) * DEG_TO_RAD);
  if (fatorAtaque < 0.0f) fatorAtaque = 0.0f;

  return POTENCIA_NOMINAL * irradiancia * fatorAtaque;
}

void publicarLeitura(const char* topicoSufixo, float valor) {
  char topico[64];
  snprintf(topico, sizeof(topico), "scada/%s/data", topicoSufixo);

  char payload[16];
  dtostrf(valor, 4, 2, payload);

  mqttClient.publish(topico, payload);

  Serial.print(topico);
  Serial.print(" -> ");
  Serial.println(payload);
}

void setup() {
  Serial.begin(115200);

  pinMode(STEP_PIN, OUTPUT);
  pinMode(DIR_PIN, OUTPUT);
  pinMode(ENABLE_PIN, OUTPUT);
  digitalWrite(ENABLE_PIN, HIGH);

  conectarWiFi();
  mqttClient.setServer(MQTT_BROKER, MQTT_PORT);
  mqttClient.setCallback(onMqttMessage);

  // dht.begin(); // descomente se estiver usando DHT22 real
}

void loop() {
  if (!mqttClient.connected()) {
    conectarMQTT();
  }
  mqttClient.loop();

  unsigned long agora = millis();
  if (agora - ultimaPublicacao >= INTERVALO_PUBLICACAO) {
    float dt = (ultimaPublicacao == 0)
      ? (INTERVALO_PUBLICACAO / 1000.0f)
      : ((agora - ultimaPublicacao) / 1000.0f);
    ultimaPublicacao = agora;

    float temperatura = lerTemperatura();
    float tensao      = lerTensao();
    float sol         = lerAnguloSolar(dt);
    float setpoint    = modoManual ? setpointManual : sol;

    float comandoVel = calcularPID(setpoint, anguloPlaca, dt);
    float maxDelta   = VEL_ANGULAR_MAX * dt;
    float delta      = limitarFaixa(comandoVel * dt, -maxDelta, maxDelta);
    int   passos     = (int)lroundf(delta / GRAUS_POR_PASSO);

    float novoAngulo = limitarFaixa(anguloPlaca + passos * GRAUS_POR_PASSO, ANGULO_MIN, ANGULO_MAX);
    int passosEfetivos = (int)lroundf((novoAngulo - anguloPlaca) / GRAUS_POR_PASSO);
    moverMotorPasso(passosEfetivos);
    anguloPlaca += passosEfetivos * GRAUS_POR_PASSO;

    float erro     = setpoint - anguloPlaca;
    float potencia = calcularPotenciaSolar(sol, anguloPlaca);

    publicarLeitura("temp_01", temperatura);
    publicarLeitura("tensao_01", tensao);
    publicarLeitura("angulo_sol", sol);
    publicarLeitura("angulo_placa", anguloPlaca);
    publicarLeitura("potencia_solar", potencia);
    publicarLeitura("erro_pid", erro);
  }
}
