"""Constants for the EPIC KeyWe Door Lock integration."""

DOMAIN = "keywe"

NAME_PREFIX = "KeyWe_"

SERVICE_UUID = "50910001-c567-11e5-8822-0002a5d5c51b"
WRITE_UUID = "50910002-c567-11e5-8822-0002a5d5c51b"
NOTIFY_UUID = "50910003-c567-11e5-8822-0002a5d5c51b"

CONF_EKEY = "ekey"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_AUTO_LOCK_DELAY = "auto_lock_delay"

DEFAULT_SCAN_INTERVAL = 5  # minutes
MIN_SCAN_INTERVAL = 1
MAX_SCAN_INTERVAL = 60

# Seconds after an unlock before re-reading the status (0 = disabled).
# Should be a little longer than the lock's own auto-lock delay.
DEFAULT_AUTO_LOCK_DELAY = 10
MAX_AUTO_LOCK_DELAY = 300

PACKET_TIMEOUT = 10.0  # seconds to wait for each lock reply
CONNECT_ATTEMPTS = 2
