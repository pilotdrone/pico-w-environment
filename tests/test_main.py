import types
import unittest

import config
from homeassistant_mqtt import HomeAssistantMqtt
from main import FaultTracker, read_pms_with_retry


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

    def test_pms_integration_retries_until_a_frame_arrives(self):
        class DelayedPMS:
            def __init__(self):
                self.calls = 0

            def read(self):
                self.calls += 1
                if self.calls < 3:
                    return None
                return {"pm1_0": 1, "pm2_5": 2, "pm10": 3}

        class FakeWatchdog:
            def __init__(self):
                self.feeds = 0

            def feed(self):
                self.feeds += 1

        pm = DelayedPMS()
        watchdog = FakeWatchdog()

        reading = read_pms_with_retry(pm, watchdog, timeout_ms=100, poll_interval_ms=1)

        self.assertEqual(reading["pm2_5"], 2)
        self.assertEqual(pm.calls, 3)
        self.assertEqual(watchdog.feeds, 2)


class MQTTTests(unittest.TestCase):
    def test_mqtt_is_disabled_without_local_credentials(self):
        settings = types.SimpleNamespace(WIFI_SSID="", MQTT_BROKER="")
        mqtt = HomeAssistantMqtt(settings)

        self.assertFalse(mqtt.configured)
        self.assertFalse(mqtt.connect())
        self.assertEqual(mqtt.last_error, "not_configured")


if __name__ == "__main__":
    unittest.main()

