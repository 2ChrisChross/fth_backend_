from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

SQUARE_METERS_PER_UNIT = {
    "hectare": Decimal("10000"),
    "square_meter": Decimal("1"),
    "square_yard": Decimal("0.83612736"),
}
DEFAULT_UNIT = "hectare"
MIN_HECTARES = Decimal("0.1")
MAX_HECTARES = Decimal("1000")
CENT = Decimal("0.01")


def to_hectares(value, unit):
    """Convert an area to hectares rounded to the two decimals the database keeps."""
    try:
        amount = Decimal(value)
    except InvalidOperation, TypeError, ValueError:
        raise ValueError("Enter a valid number.")
    if not amount.is_finite():
        raise ValueError("Enter a valid number.")
    square_meters = amount * SQUARE_METERS_PER_UNIT[unit]
    return (square_meters / SQUARE_METERS_PER_UNIT["hectare"]).quantize(
        CENT, rounding=ROUND_HALF_UP
    )
