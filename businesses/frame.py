"""The Buyer portal's menu on the shared page frame (UI refresh ticket 05)."""

from shared.look import Frame, MenuItem

BUYER_FRAME = Frame(
    "buyer",
    "Buyer",
    [
        MenuItem("marketplace", "Marketplace", "store"),
        MenuItem("orders", "Orders", "package"),
        MenuItem("messages", "Messages", "message-circle", badge="data-unread"),
        MenuItem(
            "notifications", "Notifications", "bell", badge="data-notification-count"
        ),
        MenuItem("profile", "Profile", "circle-user"),
    ],
)
