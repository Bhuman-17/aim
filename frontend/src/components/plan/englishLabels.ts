// englishLabels.ts — Rewrites a vector map style so every place name shows its English or Latin form, and the
// local script only when a place has no other name. Road numbers and other labels stay as they are.
// Called by: components/plan/englishMap.ts.  Calls: nothing (pure).
// Tested in: components/plan/englishLabels.test.ts.
export interface MapStyle {
  layers: { id: string; layout?: Record<string, unknown> }[];
  [key: string]: unknown;
}

export const ENGLISH_NAME = ["coalesce", ["get", "name:en"], ["get", "name_en"], ["get", "name:latin"], ["get", "name"]];

export function englishLabels(style: MapStyle): MapStyle {
  return {
    ...style,
    layers: style.layers.map((layer) => {
      const text = layer.layout?.["text-field"];
      if (!text || !JSON.stringify(text).includes("name")) return layer;
      return { ...layer, layout: { ...layer.layout, "text-field": ENGLISH_NAME } };
    }),
  };
}
