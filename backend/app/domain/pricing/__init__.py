"""Supplier price comparison (Phase 8B). No database or web dependencies."""

from app.domain.pricing.comparison import (
    ComparedOffer,
    Issue,
    Offer,
    cheapest_supplier,
    compare_offers,
)

__all__ = ["ComparedOffer", "Issue", "Offer", "cheapest_supplier", "compare_offers"]
