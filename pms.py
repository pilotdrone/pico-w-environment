"""Robust PMS5003 UART frame parser for MicroPython."""


class PMSensor:
    HEADER = b"\x42\x4D"
    FRAME_LENGTH_FIELD = 28
    FRAME_SIZE = 32

    def __init__(self, uart):
        self.uart = uart
        # MicroPython 1.27 on RP2040 does not implement bytearray.clear(),
        # slice deletion, or item deletion.  Immutable bytes plus slicing is
        # supported and is sufficient for this small streaming buffer.
        self._buffer = b""
        self.last_error = None

    def _fill_buffer(self):
        available = self.uart.any()
        if not available:
            return
        data = self.uart.read(available)
        if data:
            self._buffer += bytes(data)

    @staticmethod
    def _u16(frame, index):
        return (frame[index] << 8) | frame[index + 1]

    def _next_frame(self):
        while True:
            header_index = self._buffer.find(self.HEADER)
            if header_index < 0:
                if self._buffer[-1:] == self.HEADER[:1]:
                    self._buffer = self._buffer[-1:]
                else:
                    self._buffer = b""
                self.last_error = "header_not_found"
                return None

            if header_index:
                self._buffer = self._buffer[header_index:]
            if len(self._buffer) < 4:
                return None

            frame_length = (self._buffer[2] << 8) | self._buffer[3]
            if frame_length != self.FRAME_LENGTH_FIELD:
                self.last_error = "invalid_frame_length"
                self._buffer = self._buffer[1:]
                continue

            if len(self._buffer) < self.FRAME_SIZE:
                return None

            frame = self._buffer[:self.FRAME_SIZE]
            self._buffer = self._buffer[self.FRAME_SIZE:]
            expected = (frame[30] << 8) | frame[31]
            actual = sum(frame[:30]) & 0xFFFF
            if actual != expected:
                self.last_error = "checksum_mismatch"
                continue
            return frame

    def read(self):
        """Return atmospheric PM1.0, PM2.5, and PM10 in µg/m³.

        ``None`` means that no complete valid frame is currently available.
        Atmospheric values (rather than the CF=1 values) are returned.
        """
        try:
            self._fill_buffer()
            # Drain every complete frame currently buffered.  This prevents a
            # full 256-byte UART burst from becoming a backlog while ensuring
            # synchronization sees the entire burst before any bytes are
            # discarded.  Return the newest valid frame in the burst.
            frame = None
            while True:
                candidate = self._next_frame()
                if candidate is None:
                    break
                frame = candidate
            if frame is None:
                return None
            self.last_error = None
            return {
                "pm1_0": self._u16(frame, 10),
                "pm2_5": self._u16(frame, 12),
                "pm10": self._u16(frame, 14),
                "pm1_0_cf1": self._u16(frame, 4),
                "pm2_5_cf1": self._u16(frame, 6),
                "pm10_cf1": self._u16(frame, 8),
            }
        except Exception as exc:
            self.last_error = str(exc)
            return None

    def read_pm25(self):
        """Compatibility helper returning only atmospheric PM2.5."""
        reading = self.read()
        return None if reading is None else reading["pm2_5"]

    def diagnostics(self):
        return {
            "buffered_bytes": len(self._buffer),
            "last_error": self.last_error,
        }

