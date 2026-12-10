# Development

## Source and assets

- `scripts/Build-Tech4.ps1` builds the underlying Tech 4 data from a retail balance package and compatible HUD inputs.
- `scripts/stage_brood_*.py` contains the crawler, Walker, and demo changes. The staging tools expect an expanded baseline with matching asset and gameplay definitions. Each tool describes its input in `--help`.
- The editable Blender scene is the separate **Walker Source ZIP** in Releases. It contains the dark oxide Walker, crawler rigs, and packed textures.
- The release game package is the starting point for iterating on the already-integrated build. Install New Arcadia’s [Isabel](https://docs.new-arcadia.net/isabel) and [Anders](https://github.com/newarcadia/anders) separately.

## Repackage a test build

Keep the expanded game package under an untracked workspace directory. Use Isabel to expand the playtest package, apply edits to that local copy, then run the package helper from PowerShell. Node.js is used to normalize paths inside the package. Choose a new output directory for each build.

```powershell
& ./scripts/Pack-BroodTrial.ps1 `
  -Source ./.local/playtest-source `
  -Runtime ./build/trial-runtime `
  -Isabel C:/Tools/Isabel.exe
```

The resulting package and manifest go together. Test from a local mod folder before preparing a release. The playable release ZIP should contain this matched pair and the corresponding player guide.

## Build the timed Skitterer trial

Expand the v0.1.0 playtest package into `.local/playtest-source`, then stage and pack the trial.

```powershell
python ./scripts/stage_brood_timed_spawns.py ./.local/playtest-source ./build/timed-skitterers/source
& ./scripts/Pack-BroodTrial.ps1 `
  -Source ./build/timed-skitterers/source `
  -Runtime ./build/timed-skitterers/runtime `
  -Isabel C:/Tools/Isabel.exe
```
