# Nobody May Cry, decomposed

Nobody May Cry (NMC) is a Kingdom Hearts II Final Mix mod in which you play as Roxas. This repo takes it apart: every change it makes is here as a readable patch, with tools that rebuild the whole mod from your own game. Use it to study NMC, change it or merge it with your own mod.

There are no game or mod files in here. If you only want to play, get [Roxas May Cry](https://github.com/dexedrne/roxas-may-cry) or [NMC Fixed](https://github.com/dexedrne/NMC-Fixed).

## build

You need Python 3.10 or newer, a clean Steam KH2 (its six `kh2_*` HED/PKG pairs) and a copy of NMC at revision `79a23a6d05b79553cac901345a6fe4ace1a60918` with its line endings unchanged. Set the two paths and run this in the repo folder, in a Linux shell:

```sh
PACKAGES="/path/to/KINGDOM HEARTS -HD 1.5+2.5 ReMIX-/Image/dt"
NMC=/path/to/nmc
for n in first second third fourth fifth sixth; do
    python3 -B tools/egs_extract.py --hed "$PACKAGES/kh2_$n.hed" --pkg "$PACKAGES/kh2_$n.pkg" \
        --names docs/needed-names.txt --out "../nmc-work/clean/kh2_$n" || break
done
python3 -B tools/extract-from-your-NMC.py --nmc "$NMC" --cache ../nmc-work/donors
python3 -B tools/build-mod-from-vanilla.py --vanilla ../nmc-work/clean --assets ../nmc-work/donors --preset nmc --out ../nmc-work/mod
python3 -B tools/verify-byte-for-byte.py --reference "$NMC" --built ../nmc-work/mod
```

`../nmc-work/mod` is the finished OpenKH mod. The last command checks all 4,861 files against your NMC, byte for byte. Keep that folder to yourself, it holds game files.

Options: Standard with the Less Than Nothing enemies, an EXP multiplier and style rank thresholds. They are in [docs/building.md](docs/building.md) with a three-file sample build and notes for modders.

## credits

Project Nobody May Cry and its contributors created the mod. OpenKH Team and Contributors documented the formats and developed the patcher and EGS reader on which the package extractor is based. Kingdom Hearts assets belong to their respective rights holders. The original reconstruction tools and documentation are MIT licensed. See [LICENSE](LICENSE) and [upstream notices](docs/upstream.md).

More Kingdom Hearts mods and tools: [vyvanse.beer/kh-mods](https://vyvanse.beer/kh-mods/)
