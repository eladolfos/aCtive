---
name: update
description: Update aCtive itself to the latest published release (or check for one, go back to a version, or switch between beta and stable releases). Only when the user asks to update aCtive.
disable-model-invocation: true
---

# update

1. Run `active-update --check` and tell the user which version they have and which one is available.
2. If there is a newer release and the user wants it, run `active-update --yes`. It refuses if the agent folder has local changes; then explain that and stop. To go back to a version the user names, run `active-update vX.Y.Z --yes`.
3. Report the versions and the CHANGELOG sections it printed. If it says the conda environment changed, show the suggested command and run it only if the user agrees (or run `active-update --update-env` again only when asked).
4. Channels: `active-update beta --yes` joins the beta channel (test versions such as v1.10.0b1, before their stable release); `active-update stable --yes` goes back to stable releases only, even to an older version. Run them only when the user asks for betas or for stable; the channel is remembered for later updates.
5. Tell the user to exit Claude and run `cteq-active` again: the new skills and hooks load in a new session.
