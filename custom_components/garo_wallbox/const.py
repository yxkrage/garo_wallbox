
DOMAIN = "garo_wallbox"

KEY_MAC = "mac"
KEY_IP = "ip"

TIMEOUT = 15
CONFIG_FETCH_INTERVAL = 300
ENERGY_FETCH_INTERVAL = 300

CONF_DEVICE_FETCH_INTERVAL = "device_fetch_interval"
DEFAULT_DEVICE_FETCH_INTERVAL = 15
CONF_METER_FETCH_INTERVAL = "meter_fetch_interval"
DEFAULT_METER_FETCH_INTERVAL = 10

SERVICE_SET_MODE = "set_mode"
SERVICE_SET_CURRENT_LIMIT = "set_current_limit"
SERVICE_ADD_SCHEDULE = "add_schedule"
SERVICE_SET_SCHEDULE = "set_schedule"
SERVICE_REMOVE_SCHEDULE = "remove_schedule"
SERVICE_ADD_CURRENT_LIMIT_PERIOD = "add_current_limit_period"
SERVICE_SET_CURRENT_LIMIT_PERIOD = "set_current_limit_period"
SERVICE_REMOVE_CURRENT_LIMIT_PERIOD = "remove_current_limit_period"

COORDINATOR = "coordinator"
COMPONENT_TYPES = ["sensor", "select", "number", "switch", "binary_sensor", "button", "update"]

ATTR_MODES = "modes"
