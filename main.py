# =========================
# main.py — production firmware with grace window
# =========================

import time
from machine import Pin, WDT, I2C, UART
import config
from aht20 import AHT20
from pms import PMSensor

# -------------------------
# Grace window (REPL access)
# -------------------------
GRACE_SECONDS = 8
led = Pin(config.LED_PIN, Pin.OUT)
led.off()

start = time.time()
while time.time() - start < GRACE_SECONDS:
    led.on()
    time.sleep(0.05)
    led.off()
    time.sleep(0.95)

# -------------------------
# Hardware setup
# -------------------------
i2c = I2C(config.I2C_ID, scl=Pin(3), sda=Pin(2))
uart = UART(config.UART_ID, baudrate=config.UART_BAUD, tx=Pin(config.UART_TX), rx=Pin(config.UART_RX))

# -------------------------
# Sensor initialization
# -------------------------
aht = AHT20(i2c)
pm = PMSensor(uart)

# -------------------------
# Watchdog (starts AFTER grace)
# -------------------------
wdt = WDT(timeout=config.WDT_TIMEOUT_MS)

# -------------------------
# Fault counters & codes
# -------------------------
aht_failures = 0
pm_failures = 0
fault_code = config.FAULT_NONE

# -------------------------
# LED fault blink
# -------------------------
def blink_fault(count):
    while True:
        for _ in range(count):
            led.on()
            time.sleep(0.2)
            led.off()
            time.sleep(0.2)
        time.sleep(1.5)

# -------------------------
# Initial read check (immediate fault if missing)
# -------------------------
try:
    temp, hum = aht.read()
    if temp is None or hum is None:
        aht_failures = config.MAX_AHT_FAILS

    pm25 = pm.read()
    if pm25 is None:
        pm_failures = config.MAX_PM_FAILS
except Exception:
    # Any exception during init → mark both sensors as failed
    aht_failures = config.MAX_AHT_FAILS
    pm_failures = config.MAX_PM_FAILS

# -------------------------
# MAIN LOOP
# -------------------------
try:
    while True:
        # --- AHT20 read ---
        try:
            temp, hum = aht.read()
            if temp is None or hum is None:
                aht_failures += 1
            else:
                aht_failures = 0
        except Exception:
            aht_failures += 1

        if aht_failures >= config.MAX_AHT_FAILS:
            fault_code = config.FAULT_AHT20
            raise Exception("AHT20 fault")

        # --- PM2.5 read ---
        try:
            pm25 = pm.read()
            if pm25 is None or pm25 < 0:
                pm_failures += 1
            else:
                pm_failures = 0
        except Exception:
            pm_failures += 1

        if pm_failures >= config.MAX_PM_FAILS:
            fault_code = config.FAULT_PM25
            raise Exception("PM2.5 fault")

        # --- Normal operation ---
        led.off()
        wdt.feed()
        time.sleep(2)

except Exception:
    # --- Fault handling ---
    if fault_code == config.FAULT_AHT20:
        blink_fault(1)
    elif fault_code == config.FAULT_PM25:
        blink_fault(2)
    else:
        led.on()
        while True:
            pass
