# Performance (2026-12-24)

Status: ready-for-agent

**Source:** owner, 2026-12-24: "do all you can to make the backend faster starting from the ones that would harm the system the least if anything went wrong." Measurements: `survey.md` in this folder.

Tickets in order of risk, least first:

| Ticket | Risk |
|---|---|
| [01: Remember enumerated values per process](issues/01-enum-lookup-cached.md) | query change, same answers |
| [02: The conversation list's latest message in one cheap query](issues/02-conversation-latest-message.md) | query change, same answers |
| [03: Look up Business addresses once per request](issues/03-business-address-once.md) | query change, same answers |
| [04: Build shared-pickup candidates once per Farmer request](issues/04-farmer-orders-pooling-once.md) | query change, same answers |
| [05: Buyer v3/orders without per-Order lookups](issues/05-buyer-orders-lookups.md) | query change, same answers |
| [06: Two indexes, built without blocking writes](issues/06-two-indexes.md) | index |
| [07: Keep database connections open between requests](issues/07-persistent-connections.md) | setting |
| [08: Compress API answers](issues/08-gzip-api.md) | setting |
| [09: gunicorn workers, threads and timeout](issues/09-gunicorn-workers.md) | Render settings (owner) |
| [10: Changes the mobile app must adopt](issues/10-app-visible-load.md) | app change (mobile developers) |

**Safety net (every ticket):** before changing code, add a test that records the full JSON answer of each affected route on a rich fixture (several accounts, many rows, every Order state) and asserts it is identical after the change, plus a query-count test whose ceiling does not grow with the number of rows. Answers to the app stay byte-for-byte the same.
