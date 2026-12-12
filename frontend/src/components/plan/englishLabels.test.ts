// englishLabels.test.ts — Place names become English/Latin first; road numbers and unlabelled layers stay.
import { expect, test } from "vitest";
import { ENGLISH_NAME, englishLabels } from "./englishLabels";

test("names show in English, the local script only as the last choice", () => {
  const both = ["case", ["has", "name:nonlatin"], ["concat", ["get", "name:latin"], "\n", ["get", "name:nonlatin"]], ["get", "name"]];
  const style = {
    version: 8,
    layers: [
      { id: "city", layout: { "text-field": both, "text-size": 12 } },
      { id: "shield", layout: { "text-field": ["to-string", ["get", "ref"]] } },
      { id: "water" },
    ],
  };
  const out = englishLabels(style);
  expect(out.layers[0].layout).toEqual({ "text-field": ENGLISH_NAME, "text-size": 12 });
  expect(JSON.stringify(out.layers[0])).not.toContain("nonlatin");
  expect(out.layers.slice(1)).toEqual(style.layers.slice(1));
  expect(out.version).toBe(8);
});
