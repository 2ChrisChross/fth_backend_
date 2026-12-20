"""Signals the Order flow sends, so apps above it can react without the flow
importing them (ticket 51 keeps the flow's imports one way).

``delivery_opened``: an Order became an Open Delivery (a Farmer accepted an
Order a Mover carries). Sent inside the flow's transaction with
``terms``; receivers that do more than a little work should wait for the
commit. Movers announce Ready Loads on it (capstone ticket 11).
"""

from django.dispatch import Signal

delivery_opened = Signal()
