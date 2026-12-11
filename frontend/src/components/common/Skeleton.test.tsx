// Skeleton.test.tsx — A loading page announces itself once and hides its shapes from screen readers.
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { ListSkeleton, PageSkeleton } from "./Skeleton";

test("page and list skeletons are one status each", () => {
  render(
    <>
      <PageSkeleton cards={2} />
      <ListSkeleton rows={3} />
    </>,
  );
  expect(screen.getAllByRole("status", { name: "Loading…" })).toHaveLength(2);
});
