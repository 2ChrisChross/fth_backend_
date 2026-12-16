"""Farm to Home's payment layer (ADR 0002): Buyers' Payments and Payouts go
through here. v3 has no refunds (ADR 0005). Only payments/xendit.py knows the
gateway, so changing gateway replaces that module."""
