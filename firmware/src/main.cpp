#include <Arduino.h>
#include <Servo.h>
#include <EEPROM.h>
#include "config.h"

// =============================================================================
// CamShutter Firmware
// Controls a servo-driven camera shutter via physical button or serial commands.
// =============================================================================

// --- State -------------------------------------------------------------------
Servo shutter;
bool isOpen = false;
bool buttonWasPressed = false;
unsigned long lastDebounceTime = 0;

// --- Runtime servo parameters (overridable via serial SET commands) -----------
int servoLeft  = SERVO_LEFT;
int servoRight = SERVO_RIGHT;
int servoStop  = SERVO_STOP;
int moveDuration = MOVE_DURATION_MS;

// --- Forward Declarations ----------------------------------------------------
void checkButton();
void processSerial();
void open();
void close();
void toggle();
void sendStatus();
void sendConfig();
void blinkLED(int times, int interval);
void saveState();
bool loadState();
void saveConfig();
void loadConfig();

// =============================================================================
// Setup
// =============================================================================
void setup() {
  Serial.begin(SERIAL_BAUD_RATE);

  pinMode(PIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_LED, OUTPUT);

  shutter.attach(PIN_SERVO);

  // Load saved config from EEPROM (servo params)
  loadConfig();
  shutter.write(servoStop);  // Start with servo stopped

  // Load saved state from EEPROM
  bool savedOpen = loadState();
  if (savedOpen) {
    // Shutter was open when power was lost - close it for safety
    Serial.println("INFO: Was open at last shutdown, closing for safety...");
    close();
  } else {
    isOpen = false;
    digitalWrite(PIN_LED, LOW);
  }

  // Startup feedback: two quick blinks
  blinkLED(2, 150);

  Serial.print("CamShutter v");
  Serial.print(FIRMWARE_VERSION);
  Serial.println(" ready");
  Serial.println("Commands: OPEN | CLOSE | TOGGLE | STATUS | SHUTDOWN | SETZERO");
  Serial.println("Config:   SET LEFT|RIGHT|STOP|TIME <value> | GETCONFIG");
  sendStatus();
}

// =============================================================================
// Main Loop
// =============================================================================
void loop() {
  checkButton();
  processSerial();
}

// =============================================================================
// Button Handling (debounced, toggle)
// =============================================================================
void checkButton() {
  int reading = digitalRead(PIN_BUTTON);
  unsigned long now = millis();

  if (now - lastDebounceTime < DEBOUNCE_DELAY_MS) {
    return;
  }

  // Button pressed (active LOW due to INPUT_PULLUP)
  if (reading == LOW && !buttonWasPressed) {
    buttonWasPressed = true;
    lastDebounceTime = now;
    toggle();
  }

  // Button released
  if (reading == HIGH && buttonWasPressed) {
    buttonWasPressed = false;
    lastDebounceTime = now;
  }
}

// =============================================================================
// Serial Command Processing
// =============================================================================
void processSerial() {
  if (!Serial.available()) {
    return;
  }

  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  cmd.toUpperCase();

  if (cmd.length() == 0) {
    return;
  }

  if (cmd == "OPEN") {
    if (!isOpen) {
      open();
    } else {
      Serial.println("INFO: Already open");
    }
  } else if (cmd == "CLOSE") {
    if (isOpen) {
      close();
    } else {
      Serial.println("INFO: Already closed");
    }
  } else if (cmd == "TOGGLE") {
    toggle();
  } else if (cmd == "STATUS") {
    sendStatus();
  } else if (cmd == "SHUTDOWN") {
    if (isOpen) {
      close();
      Serial.println("INFO: Closed due to PC shutdown");
    } else {
      Serial.println("INFO: Already closed, shutdown acknowledged");
    }
  } else if (cmd == "SETZERO") {
    Serial.println("ACTION: Moving to zero (0 degrees)...");
    shutter.write(0);
    delay(1000);
    shutter.write(servoStop);
    Serial.println("INFO: Servo at zero position");
  } else if (cmd.startsWith("SET ")) {
    String param = cmd.substring(4);
    int spaceIdx = param.indexOf(' ');
    if (spaceIdx > 0) {
      String key = param.substring(0, spaceIdx);
      int val = param.substring(spaceIdx + 1).toInt();
      if (key == "LEFT") {
        servoLeft = constrain(val, 0, 180);
        Serial.print("CONFIG: LEFT = ");
        Serial.println(servoLeft);
      } else if (key == "RIGHT") {
        servoRight = constrain(val, 0, 180);
        Serial.print("CONFIG: RIGHT = ");
        Serial.println(servoRight);
      } else if (key == "STOP") {
        servoStop = constrain(val, 0, 180);
        Serial.print("CONFIG: STOP = ");
        Serial.println(servoStop);
      } else if (key == "TIME") {
        moveDuration = constrain(val, 100, 10000);
        Serial.print("CONFIG: TIME = ");
        Serial.println(moveDuration);
      } else {
        Serial.println("ERROR: Unknown param. Use: LEFT, RIGHT, STOP, TIME");
      }
      saveConfig();
    } else {
      Serial.println("ERROR: Usage: SET LEFT|RIGHT|STOP|TIME <value>");
    }
  } else if (cmd == "GETCONFIG") {
    sendConfig();
  } else if (cmd == "PING") {
    Serial.println("PONG");
  } else if (cmd == "VERSION") {
    Serial.print("VERSION: ");
    Serial.println(FIRMWARE_VERSION);
  } else {
    Serial.print("ERROR: Unknown command '");
    Serial.print(cmd);
    Serial.println("'");
    Serial.println("Commands: OPEN | CLOSE | TOGGLE | STATUS | SHUTDOWN | SETZERO | PING | VERSION");
  }
}

// =============================================================================
// Shutter Actions
// =============================================================================
void open() {
  Serial.println("ACTION: Opening...");
  digitalWrite(PIN_LED, HIGH);
  shutter.write(servoLeft);        // Spin left to open
  delay(moveDuration);             // Keep spinning
  shutter.write(servoStop);        // Stop the servo
  isOpen = true;
  saveState();
  sendStatus();
}

void close() {
  Serial.println("ACTION: Closing...");
  shutter.write(servoRight);       // Spin right to close
  delay(moveDuration);             // Keep spinning
  shutter.write(servoStop);        // Stop the servo
  isOpen = false;
  digitalWrite(PIN_LED, LOW);
  saveState();
  sendStatus();
}

void toggle() {
  if (isOpen) {
    close();
  } else {
    open();
  }
}

// =============================================================================
// EEPROM State Persistence
// =============================================================================
void saveState() {
  EEPROM.update(EEPROM_ADDR_MAGIC, EEPROM_MAGIC);
  EEPROM.update(EEPROM_ADDR_STATE, isOpen ? 1 : 0);
}

bool loadState() {
  uint8_t magic = EEPROM.read(EEPROM_ADDR_MAGIC);
  if (magic != EEPROM_MAGIC) {
    // First boot or corrupted - default to closed
    saveState();
    return false;
  }
  return EEPROM.read(EEPROM_ADDR_STATE) == 1;
}

// =============================================================================
// Config Persistence (EEPROM)
// =============================================================================
void saveConfig() {
  EEPROM.put(EEPROM_ADDR_LEFT, servoLeft);
  EEPROM.put(EEPROM_ADDR_RIGHT, servoRight);
  EEPROM.put(EEPROM_ADDR_STOP, servoStop);
  EEPROM.put(EEPROM_ADDR_TIME, moveDuration);
  EEPROM.update(EEPROM_ADDR_MCFG, EEPROM_MAGIC_CFG);
}

void loadConfig() {
  uint8_t magic = EEPROM.read(EEPROM_ADDR_MCFG);
  if (magic == EEPROM_MAGIC_CFG) {
    EEPROM.get(EEPROM_ADDR_LEFT, servoLeft);
    EEPROM.get(EEPROM_ADDR_RIGHT, servoRight);
    EEPROM.get(EEPROM_ADDR_STOP, servoStop);
    EEPROM.get(EEPROM_ADDR_TIME, moveDuration);
    // Sanity-check loaded values
    servoLeft  = constrain(servoLeft, 0, 180);
    servoRight = constrain(servoRight, 0, 180);
    servoStop  = constrain(servoStop, 0, 180);
    moveDuration = constrain(moveDuration, 100, 10000);
  }
  // else: keep compile-time defaults
}

void sendConfig() {
  Serial.print("CONFIG: LEFT=");
  Serial.print(servoLeft);
  Serial.print(" RIGHT=");
  Serial.print(servoRight);
  Serial.print(" STOP=");
  Serial.print(servoStop);
  Serial.print(" TIME=");
  Serial.println(moveDuration);
}

// =============================================================================
// Status & Utilities
// =============================================================================
void sendStatus() {
  Serial.print("STATUS: ");
  Serial.println(isOpen ? "OPEN" : "CLOSED");
}

void blinkLED(int times, int interval) {
  for (int i = 0; i < times; i++) {
    digitalWrite(PIN_LED, HIGH);
    delay(interval);
    digitalWrite(PIN_LED, LOW);
    delay(interval);
  }
}
