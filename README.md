# Deny Everything: The Golden Retriever Sofa Cushion Contest

![make.fun](https://make.fun/badge/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f.svg)
![rank](https://make.fun/badge/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f/TUHIN729/retriever-sofa-01/rank.svg)
![reward](https://make.fun/badge/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f/TUHIN729/retriever-sofa-01/reward.svg)

An entry for the make.fun bounty
[Deny Everything: The Golden Retriever Sofa Cushion Contest](https://make.fun/bounty/u-bryanphan-deny-everything-the-golden-retriever-sofa-a1738a9f).

A golden retriever sits proudly in the middle of a sofa cushion that has
well and truly exploded — torn lining flaps, an escaped spring, stuffing
drifting over the arms and across the rug, fluff on its head and nose —
wearing the unshakeable calm of a dog who is certain nothing happened:
sideways denial glance, raised innocent brows, one paw lifted in the
universal "who, me?" gesture, tail wagging.

## Run

```sh
python3 -P -s main.py
```

Writes a 1024x1024 PNG to `/output/entry.png` (or `$MAKEFUN_OUTPUT_DIR/entry.png`
when that variable is set). Pure stdlib Python — a small built-in
scanline rasterizer drawn at 2x and downsampled for smooth, confident
outlines, with the PNG encoded by hand. No third-party packages.
Deterministic, no network, no text anywhere in the picture.
