# Animation credits

| File | What | Made by | Licence |
| --- | --- | --- | --- |
| `plane.json` | A paper plane gliding over clouds (AIm is working) | Drawn for AIm from plain shapes by `scripts/make_lottie.py` | Same as the project; no third-party artwork |
| `runner.json` | A figure running in place (empty states) | Drawn for AIm by `scripts/make_lottie.py` | Same as the project; no third-party artwork |
| `confetti.json` | Confetti burst, plays once (a plan was booked) | Drawn for AIm by `scripts/make_lottie.py` | Same as the project; no third-party artwork |

Player: [lottie-react](https://github.com/gamote/lottie-react) (MIT) with the light build of
[lottie-web](https://github.com/airbnb/lottie-web) (MIT).

To change a colour or timing, edit `scripts/make_lottie.py` and run `python scripts/make_lottie.py`.
With "reduce motion" on, the plane and runner are shown still and the confetti is skipped
(`components/common/Animation.tsx`).
