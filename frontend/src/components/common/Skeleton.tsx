// Skeleton.tsx — Grey placeholder shapes shown while a page or a card loads, in the page's own layout,
// so nothing jumps when the data arrives. The shimmer stops for people who ask for reduced motion
// (.aim-shim in styles/index.css). Screen readers hear one "Loading…" per skeleton.
// Called by: App.tsx (page fallback), pages while their first data loads.  Calls: nothing.
// Tested in: components/common/Skeleton.test.tsx.

export function SkeletonBlock({ className = "" }: { className?: string }) {
  return <span aria-hidden="true" className={`aim-shim block rounded-xl bg-routine ${className}`} />;
}

/** A title, a hint line and a few cards: the shape every v2 page starts with. */
export function PageSkeleton({ cards = 3 }: { cards?: number }) {
  return (
    <div role="status" aria-label="Loading…" className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <SkeletonBlock className="h-8 w-56" />
        <SkeletonBlock className="h-4 w-80 max-w-full" />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: cards }, (_, i) => (
          <SkeletonBlock key={i} className="h-28" />
        ))}
      </div>
    </div>
  );
}

/** A few list rows (plans, files, sessions). */
export function ListSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading…" className="flex flex-col gap-2">
      {Array.from({ length: rows }, (_, i) => (
        <SkeletonBlock key={i} className="h-14" />
      ))}
    </div>
  );
}
