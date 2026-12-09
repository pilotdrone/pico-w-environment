# Pico W Environment Monitor

MicroPython firmware for a Raspberry Pi Pico W with an AHT20 temperature /
humidity sensor and a PMS5003 particulate sensor. The firmware keeps the
original GPIO assignments, exposes an eight-second REPL grace period, reports
recoverable sensor faults through the LED, and optionally publishes Home
Assistant MQTT discovery and state messages over local Wi-Fi.

## Wiring

| Device | Pico W connection |
| --- | --- |
| External status LED | GP15 through a suitable resistor to GND |
| AHT20 SDA | GP2 |
| AHT20 SCL | GP3 |
| AHT20 VCC / GND | 3V3 / GND |
| PMS5003 TX | GP9 (UART1 RX) |
| PMS5003 RX | GP8 (UART1 TX, optional for read-only use) |
| PMS5003 VCC / GND | Use the sensor's rated supply and common GND |

The AHT20 I²C address is `0x38`. The PMS5003 is expected to emit standard
32-byte frames at 9600 baud. Do not connect a 5 V UART signal directly to the
Pico W. The firmware waits 100 ms after AHT20 power-on and at least 80 ms after
each measurement trigger, matching the conservative manufacturer timing.

## Configuration

`config.py` contains hardware pins, timing, thresholds, and service defaults.
The firmware does not require Wi-Fi or MQTT for sensor-only operation.

For Home Assistant integration:

1. Copy `secrets.example.py` to `secrets.py` on the Pico.
2. Set the local Wi-Fi SSID/password and MQTT broker address.
3. Optionally set the MQTT username, password, client ID, and topic prefix.
4. Copy `config.py`, `secrets.py`, `aht20.py`, `pms.py`,
   `homeassistant_mqtt.py`, and `main.py` to the Pico filesystem.
5. Copy `boot.py` only if the board should initialize the LED at boot.

`secrets.py` is intentionally ignored by Git. Never commit real credentials.
MQTT uses `umqtt.simple`, which must be installed on the Pico separately from
MicroPython's library manager or copied to the board as `umqtt/simple.py`.

The firmware publishes one retained Home Assistant discovery configuration for
each of temperature, humidity, PM1.0, PM2.5, and PM10. Measurements are sent
as JSON on the configured state topic, with a retained `online` / `offline`
availability topic and an MQTT last-will message.

## Deployment

Install a current MicroPython build for the Pico W and connect with Thonny,
`mpremote`, or another MicroPython tool. Install the MQTT dependency on the
board before first boot, for example with `mpremote mip install umqtt.simple`,
then upload `boot.py`, `config.py`, `secrets.py`, `aht20.py`, `pms.py`,
`homeassistant_mqtt.py`, and `main.py` from the deployment branch. Reset the
board after copying the files. During the eight-second LED grace window,
interrupt execution to use the REPL. The watchdog starts only after that
window and is fed during normal operation and Wi-Fi connection polling.

This repository's development changes are intended to be reviewed before
deployment. The development branch does not automatically update `main` and
does not deploy to a physical board.

## Tests

The test suite runs on CPython with fake I²C and UART devices; it does not need
hardware:

```text
python -m unittest discover -s tests -v
```

Tests cover AHT20 calibration and conversion, invalid status and missing
sensors, PMS5003 synchronization, frame length and checksum failures, partial
frames, fault latching/recovery, and the no-credentials MQTT path. Physical
sensor timing, electrical wiring, Wi-Fi association, broker access, and actual
watchdog resets require a connected Pico W and cannot be validated by the
desktop suite.

