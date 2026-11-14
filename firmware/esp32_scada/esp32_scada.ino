/*
 * Mini-SCADA — Firmware ESP32
 * ----------------------------------
 * Lê sensores (ou simula leituras) e publica via MQTT
 * nos tópicos que o backend Python está assinando.
 *
 * Bibliotecas necessárias (instalar pelo Library Manager da Arduino IDE):
 *   - PubSubClient (Nick O'Leary)
 *   - DHT sensor library (Adafruit)  -> apenas se usar sensor real
 *
 * Tópicos publicados:
 *   scada/temp_01/data   -> valor de temperatura (°C)
 *   scada/tensao_01/data -> valor de tensão simulada (V)
 */

#include <WiFi.h>
#include <PubSubClient.h>

// ---------- CONFIGURAÇÃO — AJUSTE AQUI ----------
const char* WIFI_SSID   = "SEU_WIFI";
const char* WIFI_PASS   = "SUA_SENHA";
const char* MQTT_BROKER = "192.168.0.10";   // IP da máquina rodando o Mosquitto
const int   MQTT_PORT   = 1883;
const char* DEVICE_ID   = "esp32_01";

// Intervalo entre publicações (ms)
const unsigned long INTERVALO_PUBLICACAO = 3000;

// ---------- USO DE SENSOR REAL (opcional) ----------
// Descomente as linhas abaixo se for usar um DHT22 de verdade
// #include <DHT.h>
// #define DHT_PIN 4
// #define DHT_TYPE DHT22
// DHT dht(DHT_PIN, DHT_TYPE);

WiFiClient espClient;
PubSubClient mqttClient(espClient);

unsigned long ultimaPublicacao = 0;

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
    } else {
      Serial.print(" falhou, rc=");
      Serial.print(mqttClient.state());
      Serial.println(" tentando novamente em 3s");
      delay(3000);
    }
  }
}

// ---------- LEITURA DE SENSORES ----------
// Troque o corpo destas funções pela leitura real quando tiver o sensor.

float lerTemperatura() {
  // Versão simulada — substitua por: return dht.readTemperature();
  float base = 25.0;
  float ruido = (random(-50, 50) / 10.0);  // variação de -5.0 a +5.0
  return base + ruido;
}

float lerTensao() {
  // Versão simulada — substitua pela leitura de um divisor resistivo no ADC, por exemplo:
  // return (analogRead(34) / 4095.0) * 3.3 * FATOR_DIVISOR;
  float base = 220.0;
  float ruido = (random(-100, 100) / 10.0); // variação de -10.0 a +10.0
  return base + ruido;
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
  conectarWiFi();
  mqttClient.setServer(MQTT_BROKER, MQTT_PORT);

  // dht.begin(); // descomente se estiver usando sensor real
}

void loop() {
  if (!mqttClient.connected()) {
    conectarMQTT();
  }
  mqttClient.loop();

  unsigned long agora = millis();
  if (agora - ultimaPublicacao >= INTERVALO_PUBLICACAO) {
    ultimaPublicacao = agora;

    float temperatura = lerTemperatura();
    float tensao = lerTensao();

    publicarLeitura("temp_01", temperatura);
    publicarLeitura("tensao_01", tensao);
  }
}
