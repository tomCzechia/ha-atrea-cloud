"""Konstanty."""

from datetime import timedelta

DOMAIN = "atrea_cloud"
CONF_UNIT = "unit"
BASE_URL = "https://control.atrea.eu/"
DEFAULT_VERSION = "003001022"
# Přednastavené výkony v procentech. Dají se změnit v nastavení integrace.
PRESETS = {"low": 25, "standard": 50, "high": 75}
# Nejnižší výkon, který regulace při přímém řízení přijímá (0 je vypnuto).
MIN_POWER = 12
# Jak dlouho čekat, než jednotka zapsanou hodnotu potvrdí.
CONFIRM_WAIT = 40
CONFIRM_POLL = 4
SCAN_INTERVAL = timedelta(minutes=3)
# Po změně výkonu nebo režimu se chvíli čte častěji, ať čísla nezaostávají.
FAST_INTERVAL = timedelta(minutes=1)
FAST_FOR = timedelta(minutes=10)
# Registr, který říká, kdo právě určuje výkon.
MODE_REGISTER = "H10712"
# Jak dlouho čekat, než portál naváže spojení s jednotkou.
SESSION_WAIT = 90
# Když se čas dat z jednotky tak dlouho nepohne, spojení se naváže znovu.
STALE_AFTER = timedelta(minutes=15)
# Kolik ppm znamená 10 V z čidla CO2. Běžná čidla mají 2000.
CONF_CO2_RANGE = "co2_range"
DEFAULT_CO2_RANGE = 2000
