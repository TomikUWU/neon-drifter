# Neon Drifter

Standalone indie-style desktop game (not web) made with Python and `pygame`.

## What is included

- Multiple boss types: Nova, Twin Forge, Hydra Core
- Weapon classes: Blaster, Spread Cannon, Rail Lance
- Real pixel-art spritesheets in `assets/` for ships, enemies, bosses, and weapon icons
- Shader-like procedural visuals (chromatic aberration, scanlines, vignette, screen shake)
- Generated sound effects and adaptive procedural music
- Permanent upgrade hangar/shop between runs
- Persistent progression saved in user app data (`%LOCALAPPDATA%\NeonDrifter\save_data.json`)

## Install

1. Install Python 3.10+.
2. Install dependencies:
   - `pip install -r requirements.txt`

## Run

- `python main.py`

## Auto update (installed build)

- The installed `.exe` can auto-update on startup using an online JSON manifest.
- Set `UPDATE_MANIFEST_URL` in `main.py` to your hosted `update_manifest.json`.
- Publish both files online on each release:
  - `NeonDrifterSetup.exe`
  - `update_manifest.json` (with latest `version` + `installer_url`)
- If remote version is newer than `APP_VERSION`, game downloads installer and runs silent upgrade automatically.

## Controls

- `W A S D` or arrow keys: move (in run and shop menu)
- Left mouse button: shoot
- `Enter`: start a run from hangar
- `B`: buy selected upgrade in hangar
- `1/2/3`: switch weapon class during run (owned weapons only)
- `R`: return to hangar after death
- `ESC`: quit
