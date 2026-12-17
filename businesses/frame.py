"""The Buyer portal's menu on the shared page frame (UI refresh tickets 05 and
08). Home comes first: the portal opens on what needs the Buyer. On a phone
Notifications and Profile sit under More; the top bar keeps a bell."""

from shared.look import Frame, MenuItem

BUYER_FRAME = Frame(
    "buyer",
    "Buyer",
    [
        MenuItem("home", "Home", "house"),
        MenuItem("marketplace", "Marketplace", "store"),
        MenuItem("orders", "Orders", "package"),
        MenuItem("messages", "Messages", "message-circle", badge="data-unread"),
        MenuItem(
            "notifications",
            "Notifications",
            "bell",
            badge="data-notification-count",
            phone_tab=False,
        ),
        MenuItem("profile", "Profile", "circle-user", phone_tab=False),
    ],
)
