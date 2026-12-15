from decimal import Decimal
from typing import Annotated

from pydantic import PlainSerializer

# Quantities and nutrient values are serialised as JSON numbers (money uses strings; see API.md).
Quantity = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
