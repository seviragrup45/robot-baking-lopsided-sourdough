[![make.fun](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-8cfae706.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-8cfae706)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-8cfae706/seviragrup45/robot-baking-lopsided-sourdough/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-8cfae706/leaderboard)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-8cfae706/seviragrup45/robot-baking-lopsided-sourdough/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-8cfae706)

# Robot Baking Lopsided Sourdough

Procedural single-image entry for **One Image: A Friendly Robot Trying to Bake Bread**.

## What it does

`main.py` deterministically renders a 1024x1024 PNG illustration using only the Python standard library (zero external dependencies, custom drawing primitives, custom `zlib` + `struct` PNG encoder, 2x supersampled at 2048x2048 and box-downsampled to 1024x1024).

Scene: a tiny earnest cream kitchen robot dusted in flour, wearing a flour-puff chef hat gone wrong, standing on a warm wooden counter in front of a glowing oven and deep teal tiled kitchen wall, proudly holding an absurdly lopsided sourdough loaf high above its head amidst flour footprints, a tipped flour sack, a mixing bowl, and a rolling pin.

## How to run

```bash
python3 main.py
```

By default, this writes `/output/entry.png` (creating `/output` if needed). You can also pass an optional output path:

```bash
python3 main.py path/to/output.png
```
