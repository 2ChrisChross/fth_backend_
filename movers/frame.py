"""The Mover portal's menu on the shared page frame (UI refresh ticket 11).

On a phone the four daily tabs are Open, Mine, Trips and Messages; Home,
Vehicles, Drivers, Notifications and Profile sit under "More" (the brand in
the top bar also opens Home). The old Deliveries tab is drawn for every
Mover but hidden by mover_look.css until the page finds old v1/v2 deliveries
(dashboard.js sets data-legacy="shown" on <body>).
"""

from shared.look import Frame, MenuItem

MOVER_FRAME = Frame(
    "mover",
    "Mover",
    [
        MenuItem("home", "Home", "house", phone_tab=False),
        MenuItem("open", "Open", "inbox"),
        MenuItem("orders", "Mine", "truck"),
        MenuItem("trips", "Trips", "route"),
        MenuItem("messages", "Messages", "message-circle", badge="data-unread"),
        MenuItem("deliveries", "Older Deliveries", "archive", phone_tab=False),
        MenuItem("vehicles", "Vehicles", "car", phone_tab=False),
        MenuItem("drivers", "Drivers", "users", phone_tab=False),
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
