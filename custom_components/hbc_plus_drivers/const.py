"""Constants of the HBC+ battery drivers integration (HBC+ v2.0)."""
from __future__ import annotations

DOMAIN = "hbc_plus_drivers"
VERSION = "2.0.0"

SLOTS = range(1, 7)                 # HBC+ slots B1..B6

CONF_BATTERIES = "batteries"
CONF_SLOT = "slot"
CONF_PROFILE = "profile"
CONF_NAME = "name"
CONF_CONNECTION = "connection"
CONF_ENTITIES = "entities"
CONF_MODE_MAP = "mode_map"
CONF_INVERT_POWER = "invert_power"
CONF_CAPACITY_WH = "capacity_wh"
CONF_MAX_CHARGE_W = "max_charge_w"
CONF_MAX_DISCHARGE_W = "max_discharge_w"
CONF_MIN_SOC = "min_soc"
CONF_CONTROL = "control"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_COMMAND_TIMEOUT = "command_timeout"

DEFAULT_SCAN_INTERVAL_S = 10        # HomePower reads every 10 s as well
DEFAULT_COMMAND_TIMEOUT_S = 180     # no HBC+ command for this long while forced: hand the battery back

READ_TIMEOUT_S = 20                 # as HomePower's coordinator
APPLY_TIMEOUT_S = 60
HANDBACK_TIMEOUT_S = 20
KEEPALIVE_EVERY_S = 60
OFFLINE_GRACE_S = 30                # a battery that missed reads this long shows unavailable (as hbc_bN_marstek_fresh)

# HBC+ Driver-API v1 modes (script.hbc_bN_set / Node-RED 'Battery driver')
MODES = ("stop", "charge", "discharge", "firmware")

SERVICE_SET = "set"
ATTR_SLOT = "slot"
ATTR_MODE = "mode"
ATTR_POWER_W = "power_w"

STORE_KEY = DOMAIN
STORE_VERSION = 1

# Chosen on HBC+'s Batteries view (packages/hbc_plus/drivers/hbc_driver_homepower.yaml), per slot N:
HELPER_PROFILE = "input_select.hbc_b{}_homepower_brand"    # the brand: a HomePower profile's label
HELPER_HOST = "input_text.hbc_b{}_homepower_host"          # its IP address (or its dongle's / gateway's)
HELPER_CONTROL = "input_boolean.hbc_b{}_homepower_control" # off = monitor only
HELPER_TYPE = "input_select.hbc_b{}_type"                  # HBC+'s battery type of the slot
TYPE_HOMEPOWER = "HomePower"
BRAND_FROM_YAML = "(hbc_config.yaml)"                      # first option: no brand chosen here
REBUILD_DELAY_S = 3                                        # wait for typing to finish before reconnecting
