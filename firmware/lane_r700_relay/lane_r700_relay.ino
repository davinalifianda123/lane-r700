// Firmware bridge Serial-to-GPIO untuk lane-r700 (Arduino Nano).
// Protokol text line (115200 baud, diakhiri '\n'):
//   PING         -> PONG
//   OPEN:<ms>    -> aktifkan relay selama <ms> (1..10000), matikan, lalu balas OK
//   (error)      -> ERR:<kode>

#include <Arduino.h>

constexpr uint8_t RELAY_PIN = 2;  // D2 (hindari D13 karena kedip saat bootloader)
constexpr bool RELAY_ACTIVE_LOW = true;

constexpr uint8_t RELAY_ON = RELAY_ACTIVE_LOW ? LOW : HIGH;
constexpr uint8_t RELAY_OFF = RELAY_ACTIVE_LOW ? HIGH : LOW;

constexpr unsigned long BAUD_RATE = 115200;
constexpr unsigned long MAX_OPEN_DURATION_MS = 10000;
constexpr size_t CMD_BUFFER_SIZE = 64;

char cmdBuffer[CMD_BUFFER_SIZE];
size_t cmdLength = 0;
bool lineOverflow = false;

bool parsePositiveDuration(const char* text, unsigned long& outMs) {
  if (text == nullptr || *text == '\0') {
    return false;
  }

  unsigned long value = 0;
  for (const char* p = text; *p != '\0'; ++p) {
    if (*p < '0' || *p > '9') {
      return false;
    }
    const unsigned long digit = static_cast<unsigned long>(*p - '0');
    if (value > (MAX_OPEN_DURATION_MS - digit) / 10UL) {
      return false;
    }
    value = value * 10UL + digit;
  }

  if (value == 0 || value > MAX_OPEN_DURATION_MS) {
    return false;
  }

  outMs = value;
  return true;
}

void handleCommand(char* line) {
  // Trim trailing/leading spaces
  while (*line == ' ' || *line == '\t') {
    ++line;
  }
  size_t len = strlen(line);
  while (len > 0 && (line[len - 1] == ' ' || line[len - 1] == '\t')) {
    line[--len] = '\0';
  }
  if (len == 0) {
    return;
  }

  if (strcmp(line, "PING") == 0) {
    Serial.println(F("PONG"));
    return;
  }

  if (strncmp(line, "OPEN:", 5) == 0) {
    unsigned long durationMs = 0;
    if (!parsePositiveDuration(line + 5, durationMs)) {
      Serial.println(F("ERR:INVALID_DURATION"));
      return;
    }

    digitalWrite(RELAY_PIN, RELAY_ON);
    delay(durationMs);
    digitalWrite(RELAY_PIN, RELAY_OFF);
    Serial.println(F("OK"));
    return;
  }

  Serial.println(F("ERR:UNKNOWN_CMD"));
}

void setup() {
  // Set state non-aktif SEBELUM pinMode OUTPUT agar relay tidak glitch saat boot.
  digitalWrite(RELAY_PIN, RELAY_OFF);
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, RELAY_OFF);

  Serial.begin(BAUD_RATE);
  Serial.println(F("READY"));
}

void loop() {
  while (Serial.available() > 0) {
    const char ch = static_cast<char>(Serial.read());
    if (ch == '\r') {
      continue;
    }
    if (ch == '\n') {
      if (lineOverflow) {
        Serial.println(F("ERR:LINE_TOO_LONG"));
      } else {
        cmdBuffer[cmdLength] = '\0';
        handleCommand(cmdBuffer);
      }
      cmdLength = 0;
      lineOverflow = false;
      continue;
    }

    if (cmdLength < CMD_BUFFER_SIZE - 1) {
      cmdBuffer[cmdLength++] = ch;
    } else {
      lineOverflow = true;
    }
  }
}
