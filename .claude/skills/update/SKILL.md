---
name: update
description: Update aCtive itself to the latest published release (or check for one, or go back to a version). Only when the user asks to update aCtive.
disable-model-invocation: true
---

# update

1. Run `active-update --check` and tell the user which version they have and which one is available.
2. If there is a newer release and the user wants it, run `active-update --yes`. It refuses if the agent folder has local changes; then explain that and stop. To go back to a version the user names, run `active-update vX.Y.Z --yes`.
3. Report the versions and the CHANGELOG sections it printed. If it says the conda environment changed, show the suggested command and run it only if the user agrees (or run `active-update --update-env` again only when asked).
4. Tell the user to exit Claude and run `cteq-active` again: the new skills and hooks load in a new session.
