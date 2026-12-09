import types
import unittest

import config
from homeassistant_mqtt import HomeAssistantMqtt
from main import FaultTracker


class FaultHandlingTests(unittest.TestCase):
    def test_fault_latches_at_threshold_and_clears_after_recovery(self):
        tracker = FaultTracker(3, 2)

        self.assertEqual(tracker.record("aht20", False), config.FAULT_NONE)
        self.assertEqual(tracker.record("aht20", False), config.FAULT_NONE)
        self.assertEqual(tracker.record("aht20", False), config.FAULT_AHT20)
        self.assertEqual(tracker.record("aht20", True), config.FAULT_NONE)
        self.assertEqual(tracker.diagnostics()["aht20_failures"], 0)

    def test_unknown_sensor_is_rejected(self):
        with self.assertRaises(ValueError):
            FaultTracker(3, 2).record("unknown", False)


class MQTTTests(unittest.TestCase):
    def test_mqtt_is_disabled_without_local_credentials(self):
        settings = types.SimpleNamespace(WIFI_SSID="", MQTT_BROKER="")
        mqtt = HomeAssistantMqtt(settings)

        self.assertFalse(mqtt.configured)
        self.assertFalse(mqtt.connect())
        self.assertEqual(mqtt.last_error, "not_configured")


if __name__ == "__main__":
    unittest.main()

