"""Constants shared across modules."""

from typing import Final

API_PREFIX: Final = "/api/v1"
APP_NAME: Final = "QUANTX"
APP_VERSION: Final = "0.1.0"

DISCLAIMER: Final = (
    "QUANTX is not investment advice. It does not trade real money or connect to any broker. "
    "Anomaly alerts are statistical signals, not proof of market manipulation. Model "
    "probabilities are estimates whose reliability is measured empirically, not guarantees."
)

SYMBOL_PATTERN: Final = r"^[A-Z0-9.\-^=]{1,15}$"
SYNTHETIC_PREFIX: Final = "SYN_"

# Class order is fixed everywhere (plan §21.2).
CLASSES: Final = ("DOWN", "SIDEWAYS", "UP")
