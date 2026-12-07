# Nobody May Cry reconstruction

Nobody May Cry (NMC) reworks Kingdom Hearts II Final Mix around Roxas, with new movesets, enemy attack patterns, a style gauge, mission and room changes, and different visuals, music and voices. This project rebuilds the PC/US OpenKH mod using your game and your copy of NMC. The repository contains Python tools, recipes and fingerprints. Keep the donor cache and generated mod on your own machine.

## Build the mod

Use Python 3.10 or newer. Set `NMC` to your extracted NMC mod directory and `PACKAGES` to the directory containing your clean game's six kh2 HED/PKG pairs. The supported NMC revision is `79a23a6d05b79553cac901345a6fe4ace1a60918`. Preserve the original line endings, including those in mod.yml and the INIs. Run these commands from the repository directory. The examples put private inputs and outputs in a sibling directory. Choose fresh output names.

```sh
for n in first second third fourth fifth sixth; do
    pair=kh2_$n
    python3 -B tools/egs_extract.py --hed "$PACKAGES/$pair.hed" --pkg "$PACKAGES/$pair.pkg" \
        --names docs/needed-names.txt --out "../nmc-work/clean/$pair" || exit 1
done
python3 -B tools/extract-from-your-NMC.py --nmc "$NMC" --cache ../nmc-work/donors
python3 -B tools/build-mod-from-vanilla.py --vanilla ../nmc-work/clean --assets ../nmc-work/donors --preset nmc --out ../nmc-work/mod
python3 -B tools/verify-byte-for-byte.py --reference "$NMC" --built ../nmc-work/mod
```

The generated OpenKH mod directory is `../nmc-work/mod`. It contains mod.yml, its copy sources under installed/, and the output fingerprint report. Use this directory as the mod in OpenKH Mod Manager with Panacea available to load the native companions. Every new build starts from the clean package files. The exact check covers 4,861 installed files and 1,060,256,071 bytes. In-game behavior requires separate play testing.

## Configure a build

Pass these options to the build command with a fresh output path. The JSON examples in config/ drive the independent comparison command. Engine slot 1 is Standard and slot 3 is Less Than Nothing.

| Build option | What changes | Comparison file |
|---|---|---|
| `--preset nmc` | Shipped game data and settings | nmc.json |
| `--preset standard-with-ltn-enemies` | Adds Standard to the slot-3 checks in 83 enemy scripts. Keeps the save difficulty and the original slot-3 behavior. | standard-with-ltn-enemies.json |
| `--preset nmc --exp-multiplier 2` | Doubles the Experience reward field in the enemy parameter table. The integer multiplier can range from 0 to 65. Level-up thresholds stay at their shipped values. | double-enemy-exp.json |
| `--preset nmc --rank-thresholds 1100 2500 4000 5500 7000 8500` | Moves the first displayed style-rank threshold. The six thresholds are exact binary32 values between successive recovery levels. Glow has its own shipped threshold. | first-rank-1100.json |

```sh
python3 -B tools/config/check.py --reference "$NMC" --built ../nmc-work/mod --config config/nmc.json
```

Use the matching example file for each configured build. The checker compares every output file and the declared BAR members. The full member list is in [configured members](docs/configured-members.tsv). Enemy and style options have static branch tests. Gameplay balance and save progression have not been tested.

## Data-only sample

For a three-file OpenKH mod, run the build with `--subset data --preset nmc` and omit `--assets`. Set the environment variable `NMC_WORK` to the absolute path of your private work directory and choose an output inside it. It builds the worldpoint table, battle archive and eh05 room. All other rooms, tables, object and weapon movesets, scripts outside those three files, missions, messages, visuals, sounds and runtime companions are omitted. This is a patch-development sample. Use the full build for NMC.

## For modders

Join INVENTORY-52.tsv to docs/inventory/baseline.tsv by installed path to find each writer. Recipes live under patches/ by area. BAR member ordinals distinguish repeated names and shared ranges. A donor SHA-256 identifies content you must supply locally. The importer checks its source before extracting it. The builder checks the clean inputs and donor bytes again. For a synthetic format check run `PYTHONPATH=tools python3 -B -m unittest discover -s tests`. Run `python3 -B tools/check-export.py` against the clean source export before distribution. Keep work directories outside the export for this check.

## more kingdom hearts stuff

- [Friends May Cry](https://dexedrne.github.io/friends-may-cry/) adds Xion and Axel’s movesets, campaign character switching in Friends Are Everything, and Arena Practice and Network Versus. [Windows Arena Preview 49](https://github.com/dexedrne/dexedrne.github.io/releases/tag/v0.1.6-preview.49)
- [Roxas May Cry](https://github.com/dexedrne/roxas-may-cry): the Roxas campaign played to the end, built on your PC from your own game files
- [NMC Fixed](https://github.com/dexedrne/NMC-Fixed): the original mod with every fix and addition, for the Steam version through OpenKH
- [Nobody May Cry: Recompiled](https://github.com/dexedrne/nmc-recomp): the game and the mod recompiled to run natively on iPhone, macOS and Linux
- [kh2fm-save-converter](https://github.com/dexedrne/kh2fm-save-converter): bring a PS2 (PCSX2) Final Mix save into the Steam version
- [358/2 Days on iPhone](https://github.com/dexedrne/khdays-port/tree/ios) (work in progress): the native Days port brought to iPhone and iPad, single screen, DualSense and Switch Pro controllers, touch controls (auto, on or off), HD cutscenes, 60 to 120 fps

## Credits and terms

Project Nobody May Cry and its contributors created the mod. OpenKH Team and Contributors documented the formats and developed the patcher and EGS reader on which the package extractor is based. Kingdom Hearts assets belong to their respective rights holders. The original reconstruction tools and documentation are MIT licensed. See LICENSE and [upstream notices](docs/upstream.md).
