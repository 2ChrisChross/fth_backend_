"""The Farmer portal's menu on the shared page frame (UI refresh ticket 09).

On a phone the four daily tabs are Home, Orders, Farms and Messages;
Notifications and Profile sit under "More".
"""

from shared.look import Frame, MenuItem

FARMER_FRAME = Frame(
    "farmer",
    "Farmer",
    [
        MenuItem("home", "Home", "house"),
        MenuItem("orders", "Orders", "package", badge="data-orders-count"),
        MenuItem("farms", "Farms", "sprout"),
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
