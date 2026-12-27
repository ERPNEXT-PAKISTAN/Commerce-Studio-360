"""Stable external-order identity shared by future import adapters."""

import hashlib


def order_identity(company: str, customer: str, marketplace: str, external_order_id: str) -> str | None:
    """Identify an external order by ERPNext Customer and marketplace, not store."""
    parts = (company.strip(), customer.strip(), marketplace.strip().casefold(), external_order_id.strip())
    if not all(parts):
        return None
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()
