# Histoview viewer

SvelteKit (static adapter) + TypeScript + D3 scales, rendering lanes as SVG.
Builds to plain static files (`build/`) that any CDN can serve (A1, A3).

```sh
npm install
npm run data      # runs the Python pipeline, writes static/data/dataset.json and regenerates types
npm run dev       # http://localhost:5173
npm run build     # static site in build/
npm run check     # svelte-check / TypeScript
```

`src/lib/types/dataset.ts` is generated from `../schema/dataset.schema.json`
(Pydantic → JSON Schema → TypeScript); don't edit it by hand.
