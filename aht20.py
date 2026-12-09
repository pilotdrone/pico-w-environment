"""AHT20 temperature and humidity driver for MicroPython.

The AHT20 requires an initialization/calibration command before the first
measurement.  ``read`` returns ``(temperature_c, relative_humidity)`` on
success and ``(None, None)`` after a transport or protocol failure.  The
last failure is available through ``last_error`` for diagnostics.
"""

import time


try:
    _sleep_ms = time.sleep_ms
except AttributeError:  # Allows the driver to be tested on CPython.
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


class AHT20Error(Exception):
    """Raised internally for an invalid AHT20 response."""


class AHT20:
    ADDRESS = 0x38
    STATUS_COMMAND = 0x71
    INITIALIZE_COMMAND = b"\xBE\x08\x00"
    MEASURE_COMMAND = b"\xAC\x33\x00"
    STATUS_BUSY = 0x80
    STATUS_CALIBRATED = 0x08
    POWER_ON_DELAY_MS = 100
    MEASURE_DELAY_MS = 80
    READY_TIMEOUT_MS = 120

    def __init__(self, i2c, address=ADDRESS):
        self.i2c = i2c
        self.address = address
        self.initialized = False
        self.calibrated = False
        self.last_error = None
        self.initialize()

    def _read_status(self, issue_command=False):
        if issue_command:
            self.i2c.writeto(self.address, bytes([self.STATUS_COMMAND]))
        data = self.i2c.readfrom(self.address, 1)
        if data is None or len(data) != 1:
            raise AHT20Error("AHT20 returned an invalid status response")
        return data[0]

    def _wait_ready(self, timeout_ms=READY_TIMEOUT_MS, issue_command=False):
        start = _ticks_ms()
        status = self._read_status(issue_command=issue_command)
        while status & self.STATUS_BUSY:
            if _ticks_diff(_ticks_ms(), start) >= timeout_ms:
                raise AHT20Error("AHT20 remained busy past the timeout")
            _sleep_ms(2)
            status = self._read_status()
        return status

    def initialize(self):
        """Wake, calibrate when required, and verify the sensor is ready."""
        self.initialized = False
        self.calibrated = False
        try:
            # Use the conservative power-on delay from the current datasheet.
            _sleep_ms(self.POWER_ON_DELAY_MS)
            status = self._wait_ready(issue_command=True)
            if not status & self.STATUS_CALIBRATED:
                self.i2c.writeto(self.address, self.INITIALIZE_COMMAND)
                _sleep_ms(10)
                status = self._wait_ready(issue_command=True)
                if not status & self.STATUS_CALIBRATED:
                    raise AHT20Error("AHT20 calibration did not complete")
            self.initialized = True
            self.calibrated = True
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = exc
            return False

    def read(self):
        """Trigger and read one validated measurement.

        The 20-bit humidity and temperature fields are converted using the
        AHT20 transfer functions from the datasheet.
        """
        if not self.initialized and not self.initialize():
            return None, None

        try:
            self.i2c.writeto(self.address, self.MEASURE_COMMAND)
            _sleep_ms(self.MEASURE_DELAY_MS)
            status = self._wait_ready()
            if status & self.STATUS_BUSY:
                raise AHT20Error("AHT20 measurement is still busy")
            if not status & self.STATUS_CALIBRATED:
                raise AHT20Error("AHT20 measurement reports an uncalibrated sensor")

            data = self.i2c.readfrom(self.address, 6)
            if data is None or len(data) != 6:
                raise AHT20Error("AHT20 returned an invalid measurement length")
            if data[0] & self.STATUS_BUSY:
                raise AHT20Error("AHT20 measurement response is busy")
            if not data[0] & self.STATUS_CALIBRATED:
                raise AHT20Error("AHT20 measurement response is uncalibrated")

            raw_humidity = ((data[1] << 16) | (data[2] << 8) | data[3]) >> 4
            raw_temperature = ((data[3] & 0x0F) << 16) | (data[4] << 8) | data[5]
            humidity = raw_humidity * 100.0 / 1048576.0
            temperature = raw_temperature * 200.0 / 1048576.0 - 50.0

            if not 0.0 <= humidity <= 100.0:
                raise AHT20Error("AHT20 humidity is outside the valid range")
            if not -40.0 <= temperature <= 85.0:
                raise AHT20Error("AHT20 temperature is outside the valid range")

            self.last_error = None
            return temperature, humidity
        except Exception as exc:
            self.last_error = exc
            self.initialized = False
            return None, None

    def diagnostics(self):
        return {
            "present": self.initialized,
            "calibrated": self.calibrated,
            "last_error": None if self.last_error is None else str(self.last_error),
        }

