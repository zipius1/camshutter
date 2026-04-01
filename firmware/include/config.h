#ifndef CONFIG_H
#define CONFIG_H

// =============================================================================
// CamShutter Configuration
// =============================================================================

// --- Pin Definitions ---------------------------------------------------------
#define PIN_BUTTON        2       // Physical toggle button (INPUT_PULLUP)
#define PIN_SERVO         9       // Servo motor signal pin
#define PIN_LED           13      // Status LED (built-in)

// --- Servo Movement ----------------------------------------------------------
// Continuous-rotation servo: values below 90 spin one way, above 90 the other.
// 90 = stop. Adjust SPEED values if your servo drifts or is too fast/slow.
#define SERVO_STOP        90      // Stop signal (no movement)
#define SERVO_LEFT        0       // Full speed left  (open direction)
#define SERVO_RIGHT       180     // Full speed right (close direction)
#define MOVE_DURATION_MS  1000    // How long to spin in each direction (ms)

// --- Debounce ----------------------------------------------------------------
#define DEBOUNCE_DELAY_MS 50      // Button debounce delay (ms)

// --- Serial ------------------------------------------------------------------
#define SERIAL_BAUD_RATE  9600    // Serial communication baud rate

// --- EEPROM ------------------------------------------------------------------
#define EEPROM_ADDR_STATE  0      // EEPROM address for shutter state
#define EEPROM_MAGIC       0xCA   // Magic byte to detect first boot
#define EEPROM_ADDR_MAGIC  1      // EEPROM address for magic byte
#define EEPROM_ADDR_LEFT   2      // EEPROM address for servo left value (2 bytes)
#define EEPROM_ADDR_RIGHT  4      // EEPROM address for servo right value (2 bytes)
#define EEPROM_ADDR_STOP   6      // EEPROM address for servo stop value (2 bytes)
#define EEPROM_ADDR_TIME   8      // EEPROM address for move duration (2 bytes)
#define EEPROM_MAGIC_CFG   0xCB   // Magic byte for config block
#define EEPROM_ADDR_MCFG   10     // EEPROM address for config magic byte

// --- Version -----------------------------------------------------------------
#define FIRMWARE_VERSION  "1.4.0"

#endif // CONFIG_H
