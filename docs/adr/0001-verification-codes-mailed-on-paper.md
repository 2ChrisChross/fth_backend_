# Verification Codes are mailed on paper, not sent by SMS

Every new Account must be Verified before it can trade. We mail an 8-character Verification Code on paper to the registered address after Staff review the Account's documents, and the code stays valid for 14 days. A code that arrives at the address proves the address is real and that a real person lives or trades there; an SMS code would only prove someone holds a phone.

## Considered Options

- **SMS code**: instant and cheap, but proves only possession of a phone number, not an address or a real person. Rejected.
- **Staff review only, no code**: proves the documents look right, but not that the applicant can receive mail at the address on them. Rejected.

## Consequences

Verification takes days, not seconds, so codes live for 14 days and an expired code needs a new Code Request.

Codes are redeemed against their hash. Since 2026-12-20 (ADR 0011), an encrypted copy is also kept while the code works, so Staff who issue codes can see it again and print its letter (capstone ticket 45); without `CODE_ENCRYPTION_KEY` a code is shown once, as before.
