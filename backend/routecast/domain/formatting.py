"""Human-readable formatting used in generated explanations."""


def format_miles(miles: float) -> str:
    if miles == 0:
        return "0 mi"
    if miles < 10:
        return f"{miles:.1f} mi"
    return f"{miles:,.0f} mi"


def format_duration(seconds: float) -> str:
    hours, minutes = divmod(round(seconds / 60), 60)
    if hours and minutes:
        return f"{hours} h {minutes} min"
    if hours:
        return f"{hours} h"
    return f"{minutes} min"
