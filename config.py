"""Hardware and service configuration.

Copy ``secrets.example.py`` to ``secrets.py`` on the Pico and fill in local
values.  ``secrets.py`` is ignored by Git and is never required for sensor-
only operation.
"""

try:
    import secrets
except ImportError:
    secrets = None


def _secret(name, default=""):
    return default if secrets is None else getattr(secrets, name, default)


# GPIO assignments from the original firmware.
LED_PIN = 15
I2C_ID = 1
I2C_SDA = 2
I2C_SCL = 3
UART_ID = 1
UART_TX = 8
UART_RX = 9
UART_BAUD = 9600

# Runtime behavior.
REPL_GRACE_SECONDS = 8
WDT_TIMEOUT_MS = 8000
SAMPLE_INTERVAL_MS = 2000
MAX_AHT_FAILS = 3
MAX_PM_FAILS = 5

# Wi-Fi and MQTT are disabled when the broker or SSID is blank.
WIFI_SSID = _secret("WIFI_SSID")
WIFI_PASSWORD = _secret("WIFI_PASSWORD")
WIFI_CONNECT_TIMEOUT_MS = 15000
MQTT_BROKER = _secret("MQTT_BROKER")
MQTT_PORT = _secret("MQTT_PORT", 1883)
MQTT_USER = _secret("MQTT_USER")
MQTT_PASSWORD = _secret("MQTT_PASSWORD")
MQTT_CLIENT_ID = _secret("MQTT_CLIENT_ID", "pico-w-environment")
MQTT_KEEPALIVE = 60
MQTT_RECONNECT_INTERVAL_MS = 30000
MQTT_PUBLISH_INTERVAL_MS = 60000
MQTT_TOPIC_PREFIX = _secret(
    "MQTT_TOPIC_PREFIX", "homeassistant/sensor/pico_w_environment"
)

# LED fault codes.
FAULT_NONE = 0
FAULT_AHT20 = 1
FAULT_PM25 = 2
FAULT_FATAL = 99

