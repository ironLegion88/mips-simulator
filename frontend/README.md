# Opcodile frontend

The Next.js app for Opcodile. The [root README](../README.md) explains what the project does and how its parts fit together.

## Run it

```bash
npm install
npm run dev -- --port 3000     # serves http://localhost:3000
```

`npm run dev` and `npm run build` first copy the Monaco editor from `node_modules` into `public/monaco` (`scripts/copy-monaco.mjs`), and Pyodide and the simulator's Python files into `public/engine` (`scripts/copy-engine.mjs`), so everything loads from the app itself rather than a CDN. They also copy the [third-party notices](../THIRD-PARTY-NOTICES.md), which Learn links to. After a change to the Python code in `backend/`, run `npm run engine` and reload the page. Fonts are self-hosted too, in `src/fonts`.

`npm run dev:http` uses the Flask backend instead of the simulator in the browser: start it first (see the root README). It is expected at `http://127.0.0.1:5001` unless `NEXT_PUBLIC_API_URL` is set, and accepts requests only from `localhost:3000` and `127.0.0.1:3000`.

`npm run build` exports the app as plain files to `out/`, and `npm start` serves them at port 3000 with Cloudflare's local server (`wrangler.jsonc`, Node.js 22.19 or later), which applies the headers in `public/_headers` as the real one does. A change that loads something new, such as a script from another address, may need a change to the content security policy there; `npm run dev` does not apply it.

A site that is not at the root of its address needs to know where it is: `BASE_PATH=/opcodile npm run build` makes one for `https://example.org/opcodile/`, whose files are those in `out/`.

## Check it

```bash
npx tsc --noEmit
npm run lint
npm test                                      # unit tests, in tests/unit
npm run build
node --no-warnings scripts/check-site.mjs    # opens every page and runs every example of the built site in Chrome
npm run test:pages                            # its pages in Chrome: keyboard, accessibility (axe), appearance; in tests/pages
```

`npm run build` type-checks and lints as well, so it fails on anything the first two commands report. CI runs all of these, after `npm ci`, on every pull request (see [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)).

What the pages say is kept as text in `tests/pages/reference/texts-*.txt`, for an integer program, a floating-point program and one that stops with an exception. When a text is meant to change, run `npm run test:pages -- texts --update-snapshots`, read the diff and commit it.

The appearance test compares each page with a picture in `tests/pages/reference`. Fonts are drawn a little differently on each system, so the pictures come from CI and the test runs only on Linux. When a change is meant to look different, CI fails and offers the new pictures: look at them, then commit them with the change. What the failed tests saw is there too, as `page-test-results-1` to `-3`.

```bash
rm -r tests/pages/reference                   # the download does not replace files
gh run download <run id> -n page-pictures-1 -D tests/pages/reference   # or -2 or -3: the part that failed
```

## Layout

- `src/app/`: one route per view: `/` (Code), `/datapath`, `/memory`, `/profile`, `/convert` and `/learn`
- `src/components/`: the shell and navigation, the code editor, the pipeline figure, and the inspector panels
- `src/lib/engine/`: `types.ts` is the interface to the simulator and the rules it keeps; `browser.ts` implements it with a Web Worker (`worker.mjs`), `http.ts` with the backend's REST and Socket.IO API
- `src/lib/store.ts`: the zustand store that holds the editor buffer, machine state and settings
- `src/lib/types.ts`: TypeScript types for the state the backend returns
- `src/lib/useMachine.ts`: the hook components use to read data derived from that state
- `src/isa/`: `types.ts` is everything the pages need to know of an instruction set, `index.ts` finds one by its id, and `derive.ts` works out names and the instruction reference from its data; components get theirs with `useIsa()`
- `src/isa/mips32/`: MIPS32: `decode.ts` reads an instruction word, `activate.ts` works out what the datapath does with it, `Figure.tsx` draws that, `language.ts` colours the editor, `panels.tsx` shows HI, LO, the FPU and Coprocessor 0, `examples.ts` holds the example programs, `learn.tsx` the guides, the questions and the differences from MARS, and `table.generated.ts` comes from `isa/mips32/`
- `src/lib/format.ts`: number formatting

Colours, type and spacing follow [`DESIGN.md`](../DESIGN.md); the tokens live in `src/app/globals.css`.
