"""Farm to Home's payment layer (ADR 0002): Buyers' Payments, and later
Payouts and refunds, go through here. Only payments/xendit.py knows the
gateway, so changing gateway replaces that module."""
