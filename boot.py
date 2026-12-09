# =========================
# boot.py — minimal init
# =========================
from machine import Pin
import config

# External LED setup
led = Pin(config.LED_PIN, Pin.OUT)
led.off()