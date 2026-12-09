# =========================
# pms.py — PM2.5 UART driver
# =========================

class PMSensor:
    def __init__(self, uart):
        self.uart = uart

    def read(self):
        if self.uart.any() < 32:
            return None
        data = self.uart.read(32)
        if not data or len(data) != 32:
            return None
        if data[0] != 0x42 or data[1] != 0x4D:
            return None
        pm25 = (data[12] << 8) | data[13]
        return pm25
