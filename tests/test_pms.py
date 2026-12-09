import unittest

from pms import PMSensor


def u16(value):
    return bytes([(value >> 8) & 0xFF, value & 0xFF])


def make_frame(pm1=4, pm25=12, pm10=20, frame_length=28):
    frame = [0] * 32
    frame[0:4] = [0x42, 0x4D, (frame_length >> 8) & 0xFF, frame_length & 0xFF]
    frame[4:6] = list(u16(pm1))
    frame[6:8] = list(u16(pm25))
    frame[8:10] = list(u16(pm10))
    frame[10:12] = list(u16(pm1))
    frame[12:14] = list(u16(pm25))
    frame[14:16] = list(u16(pm10))
    checksum = sum(frame[:30]) & 0xFFFF
    frame[30:32] = list(u16(checksum))
    return bytes(frame)


class FakeUART:
    def __init__(self, data):
        self.data = bytes(data)

    def any(self):
        return len(self.data)

    def read(self, count):
        result = self.data[:count]
        self.data = self.data[count:]
        return result


class PMSTests(unittest.TestCase):
    def test_synchronizes_and_extracts_atmospheric_values(self):
        sensor = PMSensor(FakeUART(b"noise\x42" + make_frame(1, 25, 70)))

        reading = sensor.read()

        self.assertEqual(reading["pm1_0"], 1)
        self.assertEqual(reading["pm2_5"], 25)
        self.assertEqual(reading["pm10"], 70)
        self.assertEqual(sensor.diagnostics()["buffered_bytes"], 0)

    def test_rejects_bad_checksum_and_finds_next_frame(self):
        bad = list(make_frame(1, 2, 3))
        bad[31] ^= 0xFF
        sensor = PMSensor(FakeUART(bytes(bad) + make_frame(4, 5, 6)))

        self.assertEqual(sensor.read()["pm2_5"], 5)
        self.assertEqual(sensor.diagnostics()["buffered_bytes"], 0)

    def test_rejects_invalid_frame_length(self):
        invalid = make_frame(1, 2, 3, frame_length=27)
        sensor = PMSensor(FakeUART(invalid + make_frame(7, 8, 9)))

        self.assertEqual(sensor.read()["pm10"], 9)
        self.assertEqual(sensor.diagnostics()["buffered_bytes"], 0)

    def test_waits_for_partial_frame(self):
        frame = make_frame(1, 2, 3)
        uart = FakeUART(frame[:10])
        sensor = PMSensor(uart)

        self.assertIsNone(sensor.read())
        self.assertEqual(sensor.diagnostics()["buffered_bytes"], 10)
        uart.data += frame[10:]
        self.assertEqual(sensor.read()["pm1_0"], 1)
        self.assertEqual(sensor.diagnostics()["buffered_bytes"], 0)

    def test_noise_resets_buffer_but_preserves_a_partial_header(self):
        uart = FakeUART(b"noise\x42")
        sensor = PMSensor(uart)

        self.assertIsNone(sensor.read())
        self.assertEqual(sensor.diagnostics()["buffered_bytes"], 1)

        uart.data += make_frame(2, 3, 4)[1:]
        self.assertEqual(sensor.read()["pm10"], 4)
        self.assertEqual(sensor.diagnostics()["buffered_bytes"], 0)

    def test_valid_frame_survives_a_256_byte_uart_burst(self):
        frame = bytes(
            [
                0x42, 0x4D, 0x00, 0x1C,
                0x00, 0x01, 0x00, 0x01, 0x00, 0x01,
                0x00, 0x01, 0x00, 0x01, 0x00, 0x01,
                0x01, 0x20, 0x00, 0x4E, 0x00, 0x10,
                0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                0x97, 0x00, 0x01, 0xC7,
            ]
        )
        burst = b"\x00" * 96 + frame + b"\x00" * (256 - 96 - len(frame))
        sensor = PMSensor(FakeUART(burst))

        reading = sensor.read()

        self.assertEqual(reading["pm1_0"], 1)
        self.assertEqual(reading["pm2_5"], 1)
        self.assertEqual(reading["pm10"], 1)
        self.assertEqual(sensor.diagnostics()["buffered_bytes"], 0)


if __name__ == "__main__":
    unittest.main()

