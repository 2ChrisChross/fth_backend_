# Push notifications through one port, to the phones an Account registered, by FCM's HTTP API

Phones should show Farm to Home's notifications while the app is closed (frontend team request C1, capstone ticket 35). Like SMS (ADR 0008), every push goes out through one port, `shared/push.py`, and no other code talks to a push provider. `PUSH_PROVIDER` chooses it: `fake` (development and tests) sends nothing and records every push; `fcm`, the production default, is Firebase Cloud Messaging, the one service that reaches both Android and iOS phones, free of charge. `shared/fcm.py` is the only code that knows FCM. Until the owner's Firebase service account is set (ticket 38), push is off, which is logged and never an error.

**Push is a notification channel.** `PushChannel` in `NOTIFICATION_CHANNELS` pushes every in-app notification, after the event commits, to every phone the Account registered: the notification's title and body, and its data (with `notification_id` and `kind`) so the app opens the same screen the inbox does. There is no per-kind choice as SMS has, because a push costs nothing and the phone's own settings can silence the app; there is one switch per Account, on until the Account turns it off. Registering a phone is already a choice: the phone asks the person before it gives the app a token.

**One row per token.** The app registers its FCM registration token with `POST …/devices/` after sign-in and whenever FCM gives it a new one, and removes it with `DELETE …/devices/` on sign-out. A token belongs to the last Account that registered it, so a phone that changes hands never gets the old Account's notifications. When FCM answers that a token will never work again (`UNREGISTERED`, `SENDER_ID_MISMATCH`, or `INVALID_ARGUMENT` naming the token), the port deletes that row. Any other failure is logged, and the token is kept. An Account keeps its 10 most recently registered phones. Log lines name records by id, never tokens.

**FCM is called with `urllib`, as Xendit and road distance are.** The adapter signs the service account's JWT itself (RS256), trades it for an access token at Google's token endpoint, keeps that until shortly before it expires, and posts each message to the HTTP v1 API. Signing RS256 needs an RSA library, and none is in requirements.txt: `cryptography` is installed in development only because test tools bring it. Rather than add a dependency before there are credentials to use it with, the adapter imports `cryptography` when it starts and refuses to start without it, so push stays off with a warning. The owner adds `cryptography` to requirements.txt in the same change that sets the service account (ticket 38).

## Considered Options

- **The Firebase Admin SDK (`firebase-admin`).** It does the signing, token caching and error mapping, but pulls in Google's API client and gRPC libraries, far more than the two HTTP calls need.
- **RSA signing written in Python here, so no library is needed.** Possible in a few dozen lines, but hand-written cryptography is not timing-safe and nobody here would review it; `cryptography` is the standard library for this.
- **Adding `cryptography` to requirements.txt now.** Push would work the day the credentials arrive, but it adds a compiled dependency to every deploy for a feature that cannot run yet. Deferred to ticket 38, where it is one line. (Amended 2026-12-20: the owner chose to add it now, so push starts as soon as the service account is set.)
- **Expo's push service or OneSignal.** Simpler for some apps, but they put another company, with its own account and terms, between us and FCM, which they use underneath anyway.
- **Choosing kinds per Account, as SMS does.** More control, but every kind is already worth seeing in the inbox, and the phone can mute the app; one switch is enough until someone asks.

## Consequences

- Nothing is pushed in production until ticket 38: a Firebase project, its service account key on Render (`cryptography` is in requirements.txt), and for iOS an APNs key uploaded to Firebase. Until then `GET …/push-settings/` says `push_available: false`, and devices still register.
- Pushes go out in the request after commit, one HTTP call per phone with a 5-second timeout and no retry, as texts do. A queue would be needed at scale.
- The fake provider's `forget(token)` makes it answer as FCM does for an uninstalled app, so removing invalid tokens is tested without FCM.
- The web portals get no push (web push needs a service worker and its own keys); they show no push switch.
