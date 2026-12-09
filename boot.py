"""Minimal boot-time LED initialization."""

from machine import Pin

import config


led = Pin(config.LED_PIN, Pin.OUT)
led.off()

