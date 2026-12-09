# =========================
# aht20.py — production-safe AHT20 driver
# =========================

from time import sleep_ms

class AHT20:
    """
    Simple AHT20 driver for MicroPython
    Returns (temperature °C, humidity %)
    Returns (None, None) if sensor missing or invalid
    """
    def __init__(self, i2c, address=0x38):
        self.i2c = i2c
        self.addr = address
        self.init_sensor()

    def init_sensor(self):
        """
        Initialize the AHT20 sensor
        """
        try:
            self.i2c.writeto(self.addr, b'\xE1\x08\x00')
            sleep_ms(40)
        except Exception:
            # Sensor missing; will be caught on read
            pass

    def read(self):
        """
        Read temperature and humidity
        Returns (None, None) if sensor missing or invalid
        """
        try:
            data = self.i2c.readfrom(self.addr, 6)

            # Check for all-zero bytes → likely sensor missing
            if all(b == 0 for b in data):
                return None, None

            temp = ((data[3] & 0x0F) << 16 | data[4] << 8 | data[5]) * 200 / 1048576 - 50
            hum = (data[1] << 12 | data[2] << 4 | (data[3] >> 4)) * 100 / 1048576

            # Plausibility check
            if temp < -40 or temp > 85 or hum < 0 or hum > 100:
                return None, None

            return temp, hum

        except Exception:
            # Any I2C error → sensor missing
            return None, None
