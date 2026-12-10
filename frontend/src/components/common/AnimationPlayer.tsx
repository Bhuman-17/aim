// AnimationPlayer.tsx — Plays one of AIm's Lottie files with the light lottie-web build (SVG only).
// Loaded on demand by Animation.tsx, so neither the player nor the files are in the first download.
// Called by: components/common/Animation.tsx (React.lazy).  Calls: lottie-react, assets/lottie/*.json.
// Tested in: components/common/Animation.test.tsx (mocked; jsdom has no SVG layout).
import { LottieLight } from "lottie-react";
import confetti from "../../assets/lottie/confetti.json";
import plane from "../../assets/lottie/plane.json";
import runner from "../../assets/lottie/runner.json";

export type AnimationName = "plane" | "runner" | "confetti";

const FILES: Record<AnimationName, object> = { plane, runner, confetti };

/** play=false (reduced motion): the first frame stays still, like a picture. */
export default function AnimationPlayer({ name, play }: { name: AnimationName; play: boolean }) {
  return <LottieLight src={FILES[name]} autoplay={play} loop={play && name !== "confetti"} className="h-full w-full" />;
}
