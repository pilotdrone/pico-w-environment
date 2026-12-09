# =========================
# config.py — constants & pins
# =========================

# --- Pins ---
LED_PIN = 15

# I2C for AHT20
I2C_ID = 1
I2C_SDA = 2
I2C_SCL = 3

# UART for PM2.5
UART_ID = 1
UART_TX = 8
UART_RX = 9
UART_BAUD = 9600

# --- Watchdog ---
WDT_TIMEOUT_MS = 8000

# --- Fault thresholds ---
MAX_AHT_FAILS = 3
MAX_PM_FAILS = 5

# --- LED blink codes ---
FAULT_NONE = 0
FAULT_AHT20 = 1
FAULT_PM25 = 2
FAULT_FATAL = 99
