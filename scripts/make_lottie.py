"""
make_lottie.py — Writes AIm's three small Lottie animations (plane, runner, confetti) as JSON.

Called by: a developer, by hand: `python scripts/make_lottie.py` (writes frontend/src/assets/lottie/*.json)
Calls:     nothing (standard library only)
Tested in: frontend/src/components/common/Animation.test.tsx (the files load and have the right frames)

The animations are original, drawn here from plain shapes in AIm's colours, so they need no licence
beyond the project's own (credits: frontend/src/assets/lottie/CREDITS.md). Keeping them as code means
a colour or timing change is one edit and a re-run, not a trip to an animation tool.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "frontend" / "src" / "assets" / "lottie"
FPS = 30
INDIGO = [0.31, 0.275, 0.898, 1]  # #4F46E5, the accent
SKY = [0.58, 0.64, 0.98, 1]
INK = [0.12, 0.13, 0.2, 1]
CONFETTI = [INDIGO, [0.96, 0.62, 0.04, 1], [0.06, 0.73, 0.51, 1], [0.93, 0.27, 0.6, 1], SKY]


def static(value):
    return {"a": 0, "k": value}


def animated(frames):
    """frames: [(t, value), ...] with ease in/out between keys."""
    keys = []
    for i, (t, value) in enumerate(frames):
        key = {"t": t, "s": value if isinstance(value, list) else [value]}
        if i < len(frames) - 1:
            key["i"] = {"x": [0.45], "y": [1]}
            key["o"] = {"x": [0.55], "y": [0]}
        keys.append(key)
    return {"a": 1, "k": keys}


def transform(p=None, r=None, s=None, o=None, a=None):
    return {
        "o": o or static(100),
        "r": r or static(0),
        "p": p or static([0, 0, 0]),
        "a": a or static([0, 0, 0]),
        "s": s or static([100, 100, 100]),
    }


def path(points, closed=True):
    zeros = [[0, 0] for _ in points]
    return {"ty": "sh", "ks": static({"i": zeros, "o": zeros, "v": points, "c": closed})}


def group(*items, fill=None, stroke=None, width=3):
    shapes = list(items)
    if fill:
        shapes.append({"ty": "fl", "c": static(fill), "o": static(100), "r": 1})
    if stroke:
        shapes.append({"ty": "st", "c": static(stroke), "o": static(100), "w": static(width), "lc": 2, "lj": 2})
    shapes.append({"ty": "tr", "p": static([0, 0]), "a": static([0, 0]), "s": static([100, 100]), "r": static(0), "o": static(100)})
    return {"ty": "gr", "it": shapes}


def ellipse(size, at=(0, 0)):
    return {"ty": "el", "p": static(list(at)), "s": static([size, size])}


def rect(w, h):
    return {"ty": "rc", "p": static([0, 0]), "s": static([w, h]), "r": static(1)}


def layer(index, name, shapes, ks, frames):
    return {"ddd": 0, "ind": index, "ty": 4, "nm": name, "sr": 1, "ks": ks, "ao": 0, "shapes": shapes,
            "ip": 0, "op": frames, "st": 0, "bm": 0}


def animation(name, size, frames, layers):
    return {"v": "5.7.4", "fr": FPS, "ip": 0, "op": frames, "w": size, "h": size, "nm": name, "ddd": 0,
            "assets": [], "layers": layers}


def plane() -> dict:
    """A paper plane gliding up and down over two drifting clouds (loops)."""
    frames = 90
    body = group(path([[-18, 0], [16, -10], [-4, 6]]), fill=INDIGO)
    wing = group(path([[-4, 6], [16, -10], [0, 12]]), fill=SKY)
    glide = animated([(0, [60, 66, 0]), (45, [60, 52, 0]), (90, [60, 66, 0])])
    tilt = animated([(0, -6), (45, 6), (90, -6)])
    cloud = lambda: group(ellipse(14, (-7, 0)), ellipse(18, (4, -3)), ellipse(12, (13, 1)), fill=[0.9, 0.92, 1, 1])
    return animation("plane", 120, frames, [
        layer(1, "plane", [body, wing], transform(p=glide, r=tilt), frames),
        layer(2, "cloud-a", [cloud()], transform(p=animated([(0, [130, 34, 0]), (90, [-10, 34, 0])])), frames),
        layer(3, "cloud-b", [cloud()], transform(p=animated([(0, [70, 96, 0]), (90, [-70, 96, 0])]), s=static([70, 70, 100])), frames),
    ])


def runner() -> dict:
    """A simple figure running in place: bobbing head and body, legs and arms swinging (loops)."""
    frames = 24
    bob = animated([(0, [60, 60, 0]), (6, [60, 56, 0]), (12, [60, 60, 0]), (18, [60, 56, 0]), (24, [60, 60, 0])])
    def limb(name, top, length, swing, colour, index, phase):
        line = group(path([[0, 0], [0, length]], closed=False), stroke=colour, width=5)
        a, b = (swing, -swing) if phase == 0 else (-swing, swing)
        ks = transform(p=static([top[0], top[1], 0]), r=animated([(0, a), (12, b), (24, a)]))
        ks["p"] = static([60 + top[0], 60 + top[1], 0])
        return layer(index, name, [line], ks, frames)
    body = layer(1, "body", [group(ellipse(14, (0, -26)), fill=INDIGO),
                             group(path([[0, -18], [2, 6]], closed=False), stroke=INDIGO, width=6)],
                 transform(p=bob), frames)
    return animation("runner", 120, frames, [
        body,
        limb("arm-front", (0, -12), 16, 40, SKY, 2, 0),
        limb("arm-back", (0, -12), 16, 40, SKY, 3, 1),
        limb("leg-front", (2, 6), 22, 35, INDIGO, 4, 1),
        limb("leg-back", (2, 6), 22, 35, INK, 5, 0),
        layer(6, "ground", [group(path([[-30, 0], [30, 0]], closed=False), stroke=[0.85, 0.87, 0.95, 1], width=3)],
              transform(p=static([60, 96, 0])), frames),
    ])


def confetti() -> dict:
    """Pieces burst from the middle and fall, spinning and fading (plays once)."""
    frames = 54
    rng = random.Random(7)  # the same file every run
    layers = []
    for i in range(18):
        angle = (i / 18) * 2 * math.pi + rng.uniform(-0.2, 0.2)
        reach = rng.uniform(40, 75)
        peak = [100 + math.cos(angle) * reach, 70 + math.sin(angle) * reach * 0.6 - 25, 0]
        end = [peak[0] + rng.uniform(-10, 10), 190, 0]
        colour = CONFETTI[i % len(CONFETTI)]
        piece = group(rect(rng.choice([6, 8]), rng.choice([10, 12])), fill=colour)
        ks = transform(
            p=animated([(0, [100, 90, 0]), (16, peak), (frames, end)]),
            r=animated([(0, 0), (frames, rng.choice([-1, 1]) * rng.uniform(180, 540))]),
            o=animated([(0, 100), (38, 100), (frames, 0)]),
        )
        layers.append(layer(i + 1, f"piece-{i}", [piece], ks, frames))
    return animation("confetti", 200, frames, layers)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in (("plane", plane), ("runner", runner), ("confetti", confetti)):
        (OUT / f"{name}.json").write_text(json.dumps(build(), separators=(",", ":")), encoding="utf-8")
        print(f"wrote {name}.json")


if __name__ == "__main__":
    main()
