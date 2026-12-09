import unittest

from pms import PMSensor


def u16(value):
    return bytes([(value >> 8) & 0xFF, value & 0xFF])


def make_frame(pm1=4, pm25=12, pm10=20, frame_length=28):
    frame = bytearray(32)
    frame[0:4] = b"\x42\x4D" + bytes([(frame_length >> 8) & 0xFF, frame_length & 0xFF])
    frame[4:6] = u16(pm1)
    frame[6:8] = u16(pm25)
    frame[8:10] = u16(pm10)
    frame[10:12] = u16(pm1)
    frame[12:14] = u16(pm25)
    frame[14:16] = u16(pm10)
    checksum = sum(frame[:30]) & 0xFFFF
    frame[30:32] = u16(checksum)
    return bytes(frame)


class FakeUART:
    def __init__(self, data):
        self.data = bytearray(data)

    def any(self):
        return len(self.data)

    def read(self, count):
        result = bytes(self.data[:count])
        del self.data[:count]
        return result


class PMSTests(unittest.TestCase):
    def test_synchronizes_and_extracts_atmospheric_values(self):
        sensor = PMSensor(FakeUART(b"noise\x42" + make_frame(1, 25, 70)))

        reading = sensor.read()

        self.assertEqual(reading["pm1_0"], 1)
        self.assertEqual(reading["pm2_5"], 25)
        self.assertEqual(reading["pm10"], 70)

    def test_rejects_bad_checksum_and_finds_next_frame(self):
        bad = bytearray(make_frame(1, 2, 3))
        bad[31] ^= 0xFF
        sensor = PMSensor(FakeUART(bytes(bad) + make_frame(4, 5, 6)))

        self.assertEqual(sensor.read()["pm2_5"], 5)

    def test_rejects_invalid_frame_length(self):
        invalid = make_frame(1, 2, 3, frame_length=27)
        sensor = PMSensor(FakeUART(invalid + make_frame(7, 8, 9)))

        self.assertEqual(sensor.read()["pm10"], 9)

    def test_waits_for_partial_frame(self):
        frame = make_frame(1, 2, 3)
        uart = FakeUART(frame[:10])
        sensor = PMSensor(uart)

        self.assertIsNone(sensor.read())
        uart.data.extend(frame[10:])
        self.assertEqual(sensor.read()["pm1_0"], 1)


if __name__ == "__main__":
    unittest.main()

