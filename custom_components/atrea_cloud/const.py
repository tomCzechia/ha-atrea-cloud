"""Konstanty."""

from datetime import timedelta

DOMAIN = "atrea_cloud"
CONF_UNIT = "unit"
BASE_URL = "https://control.atrea.eu/"
DEFAULT_VERSION = "003001022"
SCAN_INTERVAL = timedelta(minutes=3)
# Jak dlouho čekat, než portál naváže spojení s jednotkou.
SESSION_WAIT = 90
# Když se čas dat z jednotky tak dlouho nepohne, spojení se naváže znovu.
STALE_AFTER = timedelta(minutes=15)
