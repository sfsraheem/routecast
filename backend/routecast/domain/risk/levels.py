from enum import IntEnum, StrEnum


class RiskLevel(IntEnum):
    """Ordered risk levels; the integer value is the score used for averages.

    "Unknown" is deliberately *not* a member: an unknown level is ``None`` so the
    type checker forces every caller to handle it instead of letting it sort as
    the safest level.
    """

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def score(self) -> int:
        return int(self)


class Hazard(StrEnum):
    WIND = "wind"
    RAIN = "rain"
    SNOW = "snow"
