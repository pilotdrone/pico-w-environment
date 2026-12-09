import json
import types
import unittest
from unittest.mock import patch

from homeassistant_mqtt import HomeAssistantMqtt


def settings(**overrides):
    values = {
        "WIFI_SSID": "local-wifi",
        "WIFI_PASSWORD": "local-password",
        "WIFI_CONNECT_TIMEOUT_MS": 200,
        "MQTT_BROKER": "192.0.2.10",
        "MQTT_PORT": 1883,
        "MQTT_USER": "",
        "MQTT_PASSWORD": "",
        "MQTT_CLIENT_ID": "test-pico",
        "MQTT_KEEPALIVE": 60,
        "MQTT_TOPIC_PREFIX": "homeassistant/sensor/test-pico",
    }
    values.update(overrides)
    return types.SimpleNamespace(**values)


class FakeWLAN:
    def __init__(self, connects=True):
        self.connects = connects
        self.connected = False
        self.active_calls = []
        self.connect_calls = 0

    def active(self, enabled):
        self.active_calls.append(enabled)

    def connect(self, ssid, password):
        self.connect_calls += 1
        if self.connects:
            self.connected = True

    def isconnected(self):
        return self.connected


class FakeNetwork:
    STA_IF = 0

    def __init__(self, wlan):
        self.wlan = wlan

    def WLAN(self, interface):
        return self.wlan


class FakeMQTT:
    def __init__(self, fail_state=False):
        self.fail_state = fail_state
        self.published = []
        self.connected = False
        self.last_will = None
        self.disconnected = False

    def set_last_will(self, topic, message, retain=False):
        if not isinstance(topic, bytes) or not isinstance(message, bytes):
            raise TypeError("umqtt.simple wire values must be bytes")
        self.last_will = (topic, message, retain)

    def connect(self):
        self.connected = True

    def publish(self, topic, message, retain=False):
        if not isinstance(topic, bytes) or not isinstance(message, bytes):
            raise TypeError("umqtt.simple wire values must be bytes")
        if self.fail_state and topic.endswith(b"/state"):
            raise OSError("broker disconnected")
        self.published.append((topic, message, retain))

    def disconnect(self):
        self.disconnected = True


class MQTTIntegrationTests(unittest.TestCase):
    def test_connect_publishes_home_assistant_discovery_and_state(self):
        wlan = FakeWLAN()
        network = FakeNetwork(wlan)
        clients = []

        def factory(*args, **kwargs):
            client = FakeMQTT()
            clients.append(client)
            return client

        mqtt = HomeAssistantMqtt(settings(), network, factory)

        self.assertTrue(mqtt.connect())
        self.assertTrue(mqtt.publish_reading(22.5, 45.25, {"pm1_0": 1, "pm2_5": 2, "pm10": 3}))
        self.assertEqual(len(clients), 1)
        topics = [entry[0] for entry in clients[0].published]
        self.assertTrue(all(isinstance(entry[0], bytes) and isinstance(entry[1], bytes)
                            for entry in clients[0].published))
        self.assertEqual(sum(topic.endswith(b"/config") for topic in topics), 5)
        state = next(entry for entry in clients[0].published if entry[0].endswith(b"/state"))
        self.assertEqual(json.loads(state[1])["pm2_5"], 2)
        self.assertEqual(clients[0].last_will[1], b"offline")
        self.assertEqual("µg/m³", json.loads(next(
            entry[1].decode("utf-8")
            for entry in clients[0].published
            if entry[0].endswith(b"/pm2_5/config")
        ))["unit_of_measurement"])

    def test_publish_failure_marks_connection_down_and_reconnects(self):
        wlan = FakeWLAN()
        network = FakeNetwork(wlan)
        clients = []

        def factory(*args, **kwargs):
            client = FakeMQTT(fail_state=(len(clients) == 0))
            clients.append(client)
            return client

        mqtt = HomeAssistantMqtt(settings(), network, factory)
        self.assertTrue(mqtt.connect())
        self.assertFalse(mqtt.publish_reading(1, 2, {"pm1_0": 1, "pm2_5": 2, "pm10": 3}))
        self.assertFalse(mqtt.connected)
        wlan.connected = False
        self.assertTrue(mqtt.connect())
        self.assertTrue(mqtt.connected)
        self.assertEqual(len(clients), 2)
        self.assertEqual(wlan.connect_calls, 2)

    def test_wifi_timeout_feeds_watchdog_and_reports_failure(self):
        wlan = FakeWLAN(connects=False)
        network = FakeNetwork(wlan)
        mqtt = HomeAssistantMqtt(settings(), network, lambda *args, **kwargs: FakeMQTT())
        clock = [0]
        feeds = []

        def now():
            return clock[0]

        def sleep(milliseconds):
            clock[0] += milliseconds

        with patch("homeassistant_mqtt._ticks_ms", side_effect=now), patch(
            "homeassistant_mqtt._sleep_ms", side_effect=sleep
        ):
            self.assertFalse(mqtt.connect(feed_watchdog=lambda: feeds.append(True)))

        self.assertGreater(len(feeds), 0)
        self.assertIn("timed out", mqtt.last_error)

