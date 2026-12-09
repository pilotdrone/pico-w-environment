import unittest

from aht20 import AHT20


def measurement_bytes(temperature_c=25.0, humidity=50.0):
    raw_humidity = int(humidity * 1048576 / 100)
    raw_temperature = int((temperature_c + 50) * 1048576 / 200)
    return bytes(
        [
            0x08,
            (raw_humidity >> 12) & 0xFF,
            (raw_humidity >> 4) & 0xFF,
            ((raw_humidity & 0x0F) << 4) | ((raw_temperature >> 16) & 0x0F),
            (raw_temperature >> 8) & 0xFF,
            raw_temperature & 0xFF,
        ]
    )


class FakeI2C:
    def __init__(self, statuses=None, measurement=None, error=False):
        self.statuses = list(statuses or [])
        self.measurement = measurement or measurement_bytes()
        self.writes = []
        self.error = error

    def writeto(self, address, data):
        if self.error:
            raise OSError("sensor missing")
        self.writes.append((address, bytes(data)))

    def readfrom(self, address, length):
        if self.error:
            raise OSError("sensor missing")
        if length == 1:
            return bytes([self.statuses.pop(0) if self.statuses else 0x08])
        if length == 6:
            return self.measurement
        raise AssertionError("unexpected read length")


class AlwaysBusyI2C(FakeI2C):
    def readfrom(self, address, length):
        if length == 1:
            return b"\x80"
        return super().readfrom(address, length)


class AHT20Tests(unittest.TestCase):
    def test_initializes_calibrates_triggers_and_converts(self):
        # Initial status is ready but not calibrated, followed by a calibrated
        # status after init and another calibrated status after measurement.
        i2c = FakeI2C(statuses=[0x00, 0x08, 0x08])
        sensor = AHT20(i2c)

        temperature, humidity = sensor.read()

        self.assertAlmostEqual(temperature, 25.0, places=2)
        self.assertAlmostEqual(humidity, 50.0, places=2)
        self.assertEqual(
            [write[1] for write in i2c.writes],
            [b"\x71", b"\xBE\x08\x00", b"\x71", b"\xAC\x33\x00"],
        )

    def test_missing_sensor_is_reported_without_crashing(self):
        sensor = AHT20(FakeI2C(error=True))

        self.assertEqual(sensor.read(), (None, None))
        self.assertFalse(sensor.initialized)
        self.assertIn("sensor missing", str(sensor.last_error))

    def test_uncalibrated_measurement_status_is_rejected(self):
        i2c = FakeI2C(statuses=[0x08, 0x00])
        sensor = AHT20(i2c)

        self.assertEqual(sensor.read(), (None, None))
        self.assertIn("uncalibrated", str(sensor.last_error))

    def test_out_of_range_values_are_rejected(self):
        i2c = FakeI2C(statuses=[0x08, 0x08], measurement=measurement_bytes(90, 50))
        sensor = AHT20(i2c)

        self.assertEqual(sensor.read(), (None, None))
        self.assertIn("temperature", str(sensor.last_error))

    def test_busy_sensor_times_out(self):
        sensor = AHT20(AlwaysBusyI2C())

        self.assertEqual(sensor.read(), (None, None))
        self.assertIn("busy", str(sensor.last_error))


if __name__ == "__main__":
    unittest.main()

