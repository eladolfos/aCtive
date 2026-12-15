# Which DragonWell image runs (`active-dw-image`)

DragonWell runs from an Apptainer image on MSU HPCC. New images appear there as DragonWell is developed (betas
`X.Y.Z.e-beta.N`, then a stable `X.Y.Z.e`). aCtive does not hard-code one. It reads the group's **index of
images** and asks the user before it moves to a newer one.

## The index on HPCC

`/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/src/IMAGES.json`, beside the images:

```json
{"images": [
 {"version": "1.0.3.e-beta.3", "channel": "beta", "date": "2026-12-12",
  "sif": "dragonwell_v1.0.3.e-beta.3.sif", "sha256": "…",
  "changes": "DragonWell is compiled with -O2 …; PDFEVSetOnlydta: …"}
]}
```

DragonWell's own release script writes it: `scripts/publish_hpcc.py <version>` in the DragonWell repository
(`eladolfos/dragonwell`). The script copies the built image to HPCC, computes its sha256 and adds an entry, with
the date and the changes taken from DragonWell's `CHANGELOG.md`. It never removes an entry or an image, so old
run folders can still run. aCtive only reads the index.

## What aCtive does

| Command | What it does |
|---|---|
| `active-dw-image check` | Shows the image in use. A line starting with `ASK:` means a newer image is on HPCC, or no image has been confirmed yet. A `NOTE:` line means a stable release is newer than the newest beta. |
| `active-dw-image list` | Lists every image in the index, newest first, with its changes. `*` marks the one in use. |
| `active-dw-image use <version>` | Uses this image from now on. `use latest` takes the newest image of the channel. |
| `active-dw-image channel beta\|stable` | `beta` (the default) offers the newest image of any kind. `stable` offers only stable releases. |

- **Order of versions.** A stable `X.Y.Z.e` is newer than its betas `X.Y.Z.e-beta.N`. `1.0.3.e-beta.10` comes after `beta.2`.
- **The choice.** It is per user, in `~/.active/dragonwell_image.json`. With no choice, aCtive proposes the newest image of the channel and asks the user to confirm it.
- **Never automatic.** When a newer image appears, aCtive keeps the user's image and asks: the `dragonwell` skill runs `check` before making a run folder. The newer image is recommended, with its changes.
- **Run folders.** `active-run new dragonwell/<task>` writes the image in use into `run.in` (`SIF`) as a concrete path, never "latest". So a run folder always says which image it used, and `manifest.json` adds the image's sha256 when it runs. `--set SIF=…` still overrides it.
- **Scans.** Every point of a scan (`active-dw-scan prepare`) uses the base folder's image. `prepare` asks if a newer image exists.
- **Error sets.** An error set (`active-dw-errorset new`) keeps its fit's image, so that both use the same code. It only notes a newer one.
- **No connection.** aCtive reads the index over the SSH connection of `active-hpcc`. The last copy it read is kept in `~/.active/dragonwell_images.json` and used when HPCC cannot be reached. With neither, the run folder keeps the template's image and aCtive says so.
- **A local index.** `ACTIVE_DW_IMAGES=<a local IMAGES.json>` replaces HPCC, for tests or a local copy.
