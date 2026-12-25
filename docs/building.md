# Build options and notes for modders

The basic build is in the [README](../README.md). The examples here use the same `NMC` variable and the same `../nmc-work` folder. Every build starts from the clean package files and needs a fresh output path.

`../nmc-work/mod` contains mod.yml, its copy sources under installed/ and the output fingerprint report. Use this folder as the mod in OpenKH Mods Manager, with Panacea available to load the native companions. The exact check covers 4,861 installed files and 1,060,256,071 bytes. It says nothing about how the game plays, so test that separately.

## options

Pass these to `build-mod-from-vanilla.py`. Engine slot 1 is Standard and slot 3 is Less Than Nothing.

| Build option | What changes | Comparison file |
|---|---|---|
| `--preset nmc` | Shipped game data and settings | nmc.json |
| `--preset standard-with-ltn-enemies` | Adds Standard to the slot-3 checks in 83 enemy scripts. Keeps the save difficulty and the original slot-3 behavior. | standard-with-ltn-enemies.json |
| `--preset nmc --exp-multiplier 2` | Doubles the Experience reward field in the enemy parameter table. The integer multiplier can range from 0 to 65. Level-up thresholds stay at their shipped values. | double-enemy-exp.json |
| `--preset nmc --rank-thresholds 1100 2500 4000 5500 7000 8500` | Moves the first displayed style-rank threshold. The six thresholds are exact binary32 values between successive recovery levels. Glow has its own shipped threshold. | first-rank-1100.json |

Check a configured build with its comparison file from config/:

```sh
python3 -B tools/config/check.py --reference "$NMC" --built ../nmc-work/mod --config config/nmc.json
```

The checker compares every output file and the declared BAR members. The full member list is in [configured members](configured-members.tsv). Enemy and style options have static branch tests. Gameplay balance and save progression have not been tested.

## data-only sample

For a small three-file OpenKH mod, skip the donor step and build a subset. `NMC_WORK` must be the absolute path of your work folder and the output has to be inside it:

```sh
export NMC_WORK="$(realpath ../nmc-work)"
python3 -B tools/build-mod-from-vanilla.py --vanilla ../nmc-work/clean --subset data --preset nmc --out ../nmc-work/sample
python3 -B tools/verify-byte-for-byte.py --reference "$NMC" --built ../nmc-work/sample --subset data
```

It builds the worldpoint table, the battle archive and the eh05 room. Everything else is left out: all other rooms, tables, object and weapon movesets, scripts, missions, messages, visuals, sounds and runtime companions. It is a sample for patch development, not a playable NMC.

## for modders

- Join INVENTORY-52.tsv to docs/inventory/baseline.tsv by installed path to find the writer of each file. Recipes live under patches/ by area.
- BAR member ordinals distinguish repeated names and shared ranges.
- A donor SHA-256 identifies content you must supply yourself. The importer checks its source before extracting it, and the builder checks the clean inputs and donor bytes again.
- `PYTHONPATH=tools python3 -B -m unittest discover -s tests` runs a synthetic format check. It needs no game files.

## before you share a changed copy

`tools/check-export.py` checks that a clean copy of this repo holds only the reviewed files listed in content-allowlist.json, and no private paths or binary data. Run it on an export, not on the clone itself:

```sh
mkdir ../nmc-export && git archive HEAD | tar -x -C ../nmc-export
python3 -B ../nmc-export/tools/check-export.py
```

If you changed a file on purpose, put its new SHA-256 into content-allowlist.json and the SHA-256 of that list into `DIGEST` in the script.
