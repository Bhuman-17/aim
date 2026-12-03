// AimLogo.tsx — The AIm mark ("Summit A": the letter A as a mountain with a flag on the summit;
// the dotted crossbar is the climb) and the wordmark.
// Called by: auth/AuthGate.tsx (sign-in), components/layout/AppLayout.tsx, components/brand/BootSplash.tsx.
// Calls: nothing. Colours come from docs/DESIGN.md; "AI" in the wordmark is always the accent colour.

interface AimMarkProps {
  size?: number;
  animated?: boolean; // used by BootSplash: legs draw, crossbar appears, pole rises, flag unfurls
}

export function AimMark({ size = 40, animated = false }: AimMarkProps) {
  const cls = (name: string) => (animated ? name : undefined);
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" role="img" aria-label="AIm">
      {!animated && <rect width="64" height="64" rx="16" fill="#4338CA" />}
      <path
        className={cls("aim-legs")}
        pathLength={100}
        d="M13 50 L31 18 L49 50"
        fill="none"
        stroke="#FFFFFF"
        strokeWidth={animated ? 4 : 5}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        className={cls("aim-cross")}
        d="M21 39 L41 39"
        fill="none"
        stroke="#C7D2FE"
        strokeWidth={animated ? 3.5 : 4}
        strokeLinecap="round"
        strokeDasharray="1 6"
      />
      <path className={cls("aim-pole")} pathLength={100} d="M31 18 L31 8" fill="none" stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" />
      <path className={cls("aim-flag")} d="M31 8 L42 11.5 L31 15 Z" fill="#C7D2FE" />
    </svg>
  );
}

export function AimWordmark({ className = "" }: { className?: string }) {
  return (
    <span className={`font-['Space_Grotesk'] font-bold tracking-tight ${className}`}>
      <span className="text-indigo-700">AI</span>m
    </span>
  );
}
