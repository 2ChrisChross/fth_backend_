# 01: Demo and browser check in the repo

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** Anyone working on the UI can, with one command each, reset a local demo database with demo Farmer, Buyers, Mover and Staff, create Orders in every state, move an Order's clock forward to trigger deadlines, take screenshots of every portal page at phone and computer size, and run the 21 scripted browser flows. Today these tools live in a temporary folder a reboot can clear; this moves them into the repo as development-only tools, with their own development-only requirements (Playwright), so every later ticket's "done" check can run. Nothing about the app itself changes.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The demo resets, seeds and fills Orders in every state from documented commands, using the Fake GCash gateway and local stand-ins for road distances and photo storage
- [ ] A screenshot command captures every page of every portal at 390px and 1366px into a chosen folder, with an index
- [ ] The 21 scripted flows run from one command and report pass/fail per flow; all pass on the current branch
- [ ] The tools refuse to run against anything but a local DEBUG demo database
- [ ] Playwright and other tool dependencies are in a development-only requirements file; the app's requirements are unchanged
- [ ] README (or a short guide beside the tools) says how to start the demo and run the check
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
