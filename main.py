"""Pico W environmental monitor application.

The module keeps hardware imports inside ``run`` so the diagnostic helpers can
be tested on a desktop without MicroPython's ``machine`` module.
"""

import time

import config
from aht20 import AHT20
from homeassistant_mqtt import HomeAssistantMqtt
from pms import PMSensor


try:
    _sleep_ms = time.sleep_ms
except AttributeError:
    def _sleep_ms(milliseconds):
        time.sleep(milliseconds / 1000.0)


def _ticks_ms():
    if hasattr(time, "ticks_ms"):
        return time.ticks_ms()
    return int(time.time() * 1000)


def _ticks_diff(left, right):
    if hasattr(time, "ticks_diff"):
        return time.ticks_diff(left, right)
    return left - right


class FaultTracker:
    """Track consecutive failures and clear faults after recovery."""

    def __init__(self, aht_threshold, pm_threshold):
        self.thresholds = {"aht20": aht_threshold, "pm25": pm_threshold}
        self.failures = {"aht20": 0, "pm25": 0}
        self.active = set()

    def record(self, sensor, healthy):
        if sensor not in self.failures:
            raise ValueError("unknown sensor: %s" % sensor)
        if healthy:
            self.failures[sensor] = 0
            self.active.discard(sensor)
        else:
            self.failures[sensor] += 1
            if self.failures[sensor] >= self.thresholds[sensor]:
                self.active.add(sensor)
        return self.fault_code

    @property
    def fault_code(self):
        if "aht20" in self.active:
            return config.FAULT_AHT20
        if "pm25" in self.active:
            return config.FAULT_PM25
        return config.FAULT_NONE

    def diagnostics(self):
        return {
            "aht20_failures": self.failures["aht20"],
            "pm25_failures": self.failures["pm25"],
            "fault_code": self.fault_code,
        }


def read_pms_with_retry(pm, watchdog, timeout_ms=1500, poll_interval_ms=50):
    """Wait briefly for an active-mode PMS5003 frame.

    ``PMSensor.read`` is intentionally nonblocking.  The standalone REPL
    test naturally calls it again when the sensor has produced a frame, but
    the application previously made only one call per two-second loop and
    counted an empty or partial UART buffer as a sensor fault.  Retry within a
    bounded window so the watchdog remains fed without changing the driver.
    """
    started = _ticks_ms()
    while True:
        reading = pm.read()
        if reading is not None:
            return reading
        watchdog.feed()
        if _ticks_diff(_ticks_ms(), started) >= timeout_ms:
            return None
        _sleep_ms(poll_interval_ms)


def repl_grace_period(led, seconds):
    """Give the user a predictable REPL window before firmware starts."""
    deadline = _ticks_ms() + int(seconds * 1000)
    while _ticks_diff(deadline, _ticks_ms()) > 0:
        led.on()
        _sleep_ms(50)
        led.off()
        _sleep_ms(950)
    led.off()


def update_fault_led(led, fault_code, elapsed_ms):
    """Update a non-blocking LED fault pattern."""
    if fault_code == config.FAULT_FATAL:
        led.on()
        return
    if fault_code == config.FAULT_NONE:
        led.off()
        return
    blinks = 1 if fault_code == config.FAULT_AHT20 else 2
    cycle_ms = blinks * 400 + 1500
    position = elapsed_ms % cycle_ms
    if position < blinks * 400:
        led.value((position % 400) < 200)
    else:
        led.off()


def _fatal_loop(led, watchdog):
    """Signal a fatal startup fault and let the watchdog reset the board."""
    led.on()
    while True:
        # Deliberately do not feed the watchdog: a restart is safer than a
        # partially initialized firmware process.
        _sleep_ms(100)


def run():
    """Start the firmware.  This function is intentionally not run on import."""
    from machine import I2C, Pin, UART, WDT

    led = Pin(config.LED_PIN, Pin.OUT)
    led.off()
    repl_grace_period(led, config.REPL_GRACE_SECONDS)

    # The watchdog starts only after the REPL grace period and is fed during
    # every recoverable loop iteration, including Wi-Fi connection polling.
    watchdog = WDT(timeout=config.WDT_TIMEOUT_MS)
    try:
        i2c = I2C(
            config.I2C_ID,
            scl=Pin(config.I2C_SCL),
            sda=Pin(config.I2C_SDA),
        )
        uart = UART(
            config.UART_ID,
            baudrate=config.UART_BAUD,
            tx=Pin(config.UART_TX),
            rx=Pin(config.UART_RX),
        )
        aht = AHT20(i2c)
        pm = PMSensor(uart)
    except Exception as exc:
        print("Fatal hardware initialization error:", exc)
        _fatal_loop(led, watchdog)
        return

    faults = FaultTracker(config.MAX_AHT_FAILS, config.MAX_PM_FAILS)
    mqtt = HomeAssistantMqtt(config)
    if not mqtt.configured:
        print("MQTT disabled: configure secrets.py to enable local Home Assistant integration")
    else:
        print("MQTT configured; connection will be attempted in the main loop")

    last_mqtt_attempt = -config.MQTT_RECONNECT_INTERVAL_MS
    last_publish = -config.MQTT_PUBLISH_INTERVAL_MS
    led_epoch = _ticks_ms()

    while True:
        now = _ticks_ms()
        temperature, humidity = aht.read()
        aht_ok = temperature is not None and humidity is not None
        faults.record("aht20", aht_ok)

        particulate = read_pms_with_retry(pm, watchdog)
        pm_ok = particulate is not None
        faults.record("pm25", pm_ok)

        if not aht_ok or not pm_ok:
            print("Sensor diagnostics:", aht.diagnostics(), pm.diagnostics(), faults.diagnostics())

        if mqtt.configured:
            if not mqtt.connected and _ticks_diff(now, last_mqtt_attempt) >= config.MQTT_RECONNECT_INTERVAL_MS:
                last_mqtt_attempt = now
                mqtt.connect(feed_watchdog=watchdog.feed)
                if not mqtt.connected:
                    print("MQTT unavailable:", mqtt.last_error)
            if (
                mqtt.connected
                and aht_ok
                and pm_ok
                and _ticks_diff(now, last_publish) >= config.MQTT_PUBLISH_INTERVAL_MS
            ):
                if mqtt.publish_reading(temperature, humidity, particulate):
                    last_publish = now
                else:
                    print("MQTT publish failed:", mqtt.last_error)

        update_fault_led(led, faults.fault_code, _ticks_diff(now, led_epoch))
        watchdog.feed()
        _sleep_ms(config.SAMPLE_INTERVAL_MS)


if __name__ == "__main__":
    run()

