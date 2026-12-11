// PageTitle.test.tsx — Each page names itself in the browser tab; Home keeps the full site title.
import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { HOME_TITLE, PageTitle, pageTitle } from "./PageTitle";

test("a page title ends with the site name; home is the site title", () => {
  expect(pageTitle("Calendar")).toBe("Calendar · AIm");
  expect(pageTitle(null)).toBe(HOME_TITLE);
});

test("rendering sets document.title", () => {
  render(<PageTitle title="Goals" />);
  expect(document.title).toBe("Goals · AIm");
});
