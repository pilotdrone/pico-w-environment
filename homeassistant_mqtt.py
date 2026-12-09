"""Optional Wi-Fi and MQTT integration for Home Assistant."""

import time

try:
    import ujson as json
except ImportError:
    import json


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


def _mqtt_bytes(value):
    """Encode a value for umqtt.simple's byte-oriented wire methods."""
    if isinstance(value, bytes):
        return value
    if isinstance(value, bytearray):
        return bytes(value)
    return str(value).encode("utf-8")


class HomeAssistantMqtt:
    """Connect only when locally supplied Wi-Fi and broker settings exist."""

    def __init__(self, config_module, network_module=None, mqtt_factory=None):
        self.config = config_module
        self.network_module = network_module
        self.mqtt_factory = mqtt_factory
        self.wlan = None
        self.client = None
        self.last_error = None
        self.connected = False

    @property
    def configured(self):
        return bool(self.config.WIFI_SSID and self.config.MQTT_BROKER)

    def _load_modules(self):
        if self.network_module is None:
            import network
            self.network_module = network
        if self.mqtt_factory is None:
            from umqtt.simple import MQTTClient
            self.mqtt_factory = MQTTClient

    def connect(self, feed_watchdog=None):
        if not self.configured:
            self.last_error = "not_configured"
            return False
        try:
            self._load_modules()
            self.wlan = self.network_module.WLAN(self.network_module.STA_IF)
            self.wlan.active(True)
            if not self.wlan.isconnected():
                self.wlan.connect(self.config.WIFI_SSID, self.config.WIFI_PASSWORD)
                started = _ticks_ms()
                while not self.wlan.isconnected():
                    if feed_watchdog:
                        feed_watchdog()
                    if _ticks_diff(_ticks_ms(), started) >= self.config.WIFI_CONNECT_TIMEOUT_MS:
                        raise OSError("Wi-Fi connection timed out")
                    _sleep_ms(100)

            self.client = self.mqtt_factory(
                self.config.MQTT_CLIENT_ID,
                self.config.MQTT_BROKER,
                port=self.config.MQTT_PORT,
                user=self.config.MQTT_USER or None,
                password=self.config.MQTT_PASSWORD or None,
                keepalive=self.config.MQTT_KEEPALIVE,
            )
            availability = self._topic("availability")
            if hasattr(self.client, "set_last_will"):
                self.client.set_last_will(
                    _mqtt_bytes(availability), _mqtt_bytes("offline"), retain=True
                )
            self.client.connect()
            self.connected = True
            self._publish_discovery()
            self._publish(availability, "online", retain=True)
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = str(exc)
            if self.client:
                try:
                    self.client.disconnect()
                except Exception:
                    pass
            self.connected = False
            self.client = None
            return False

    def _topic(self, suffix):
        return self.config.MQTT_TOPIC_PREFIX.rstrip("/") + "/" + suffix

    def _publish(self, topic, payload, retain=False):
        if not self.client:
            return False
        if not isinstance(payload, (str, bytes, bytearray)):
            payload = json.dumps(payload)
        self.client.publish(_mqtt_bytes(topic), _mqtt_bytes(payload), retain=retain)
        return True

    def _publish_discovery(self):
        state_topic = self._topic("state")
        availability_topic = self._topic("availability")
        device = {
            "identifiers": [self.config.MQTT_CLIENT_ID],
            "name": "Pico W Environment",
            "manufacturer": "DIY",
            "model": "Raspberry Pi Pico W",
        }
        sensors = (
            ("temperature", "Temperature", "°C", "temperature"),
            ("humidity", "Humidity", "%", "humidity"),
            ("pm1_0", "PM1.0", "µg/m³", "pm1"),
            ("pm2_5", "PM2.5", "µg/m³", "pm25"),
            ("pm10", "PM10", "µg/m³", "pm10"),
        )
        for key, name, unit, device_class in sensors:
            payload = {
                "name": name,
                "unique_id": self.config.MQTT_CLIENT_ID + "_" + key,
                "state_topic": state_topic,
                "value_template": "{{ value_json.%s }}" % key,
                "availability_topic": availability_topic,
                "unit_of_measurement": unit,
                "state_class": "measurement",
                "device_class": device_class,
                "device": device,
            }
            self._publish(self._topic("%s/config" % key), payload, retain=True)

    def publish_reading(self, temperature, humidity, particulate):
        if not self.connected:
            return False
        payload = {
            "temperature": round(temperature, 2),
            "humidity": round(humidity, 2),
            "pm1_0": particulate["pm1_0"],
            "pm2_5": particulate["pm2_5"],
            "pm10": particulate["pm10"],
        }
        try:
            self._publish(self._topic("state"), payload)
            return True
        except Exception as exc:
            self.last_error = str(exc)
            self.connected = False
            return False

    def disconnect(self):
        if self.client:
            try:
                self._publish(self._topic("availability"), "offline", retain=True)
                self.client.disconnect()
            except Exception:
                pass
        self.connected = False
        self.client = None

    def diagnostics(self):
        return {
            "configured": self.configured,
            "connected": self.connected,
            "last_error": self.last_error,
            "wifi": self.wlan is not None and self.wlan.isconnected(),
        }

