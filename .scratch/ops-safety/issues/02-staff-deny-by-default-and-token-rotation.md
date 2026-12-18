# 02: Staff with no group get nothing; rotated refresh tokens stop working

**What to build:**
1. `dashboard/permissions.py` stops granting every permission to active Staff with no group (owner's decision: deny by default). Superusers keep full access. A Staff account with no group can still sign in and sees a clear "You have no Staff permissions yet; ask an administrator" page instead of errors. Every place that relied on the old rule (menus, Needs attention queues, the frame's menu items) follows the same check.
2. A management command (e.g. `list_ungrouped_staff`) prints active Staff accounts with no group and no direct permissions, so an admin can fix them before deploying.
3. Token rotation: `SIMPLE_JWT` has `BLACKLIST_AFTER_ROTATION=True` but the blacklist app is not installed. Write a test that refreshes, then tries the old refresh token again. If the old token still works, make rotation retire it (via the existing custom revocation, or by installing simplejwt's blacklist app with its migration — pick the smaller, consistent change and justify). If it's already refused, keep the test and fix the misleading setting/doc.

**Blocked by:** None (can start immediately).

**Status:** resolved (merged in 39d0d7c)

- [ ] Ungrouped non-superuser Staff get no dashboard permission; superusers unaffected; tests for both, and for a grouped user
- [ ] Friendly no-permission page; no 500s anywhere for such a user (Needs attention, menus)
- [ ] `list_ungrouped_staff` command with a test
- [ ] Old refresh token refused after rotation, proven by a test
- [ ] ADMIN_GUIDE ("Per the configured policy…") and ARCHITECTURE (§ Staff permissions, §20 item 1) and CHANGELOG updated; the deploy note says to run the command first

## Notes from the build
- Token test: the old refresh token was already refused (401) for all three roles before any change; the misleading `BLACKLIST_AFTER_ROTATION` setting was removed and the Farmer refresh now retires the old token like the others.
- Follow-up (not done): the Farmer refresh path doesn't lock the User row as the Buyer/Mover path does, so two simultaneous refreshes with the same token could both succeed.
- Before deploying: run `python manage.py list_ungrouped_staff` on production and put anyone listed into a group.
