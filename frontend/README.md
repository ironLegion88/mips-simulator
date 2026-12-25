# Opcodile frontend

The Next.js app for Opcodile. The [root README](../README.md) explains what the project does and how to run the backend it talks to.

## Run it

Start the backend first (see the root README), then:

```bash
npm install
npm run dev -- --port 3000     # serves http://localhost:3000
```

`npm run dev` and `npm run build` first copy the Monaco editor from `node_modules` into `public/monaco` (`scripts/copy-monaco.mjs`), so the editor loads from the app itself rather than a CDN. Fonts are self-hosted too, in `public/fonts`.

The app calls the backend at `http://127.0.0.1:5001` unless `NEXT_PUBLIC_API_URL` is set. The backend accepts requests only from `localhost:3000` and `127.0.0.1:3000`.

## Check it

```bash
npx tsc --noEmit
npm run lint
npm run build
```

`npm run build` type-checks and lints as well, so it fails on anything the first two commands report. CI runs all three, after `npm ci`, on every pull request (see [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)).

## Layout

- `src/app/`: one route per view: `/` (Code), `/datapath`, `/memory`, `/profile`, `/convert` and `/learn`
- `src/components/`: the shell and navigation, the code editor, the datapath and pipeline figures, and the inspector panels
- `src/lib/engine/`: `types.ts` is the interface to the simulator and the rules it keeps; `http.ts` implements it with the backend's REST and Socket.IO API
- `src/lib/store.ts`: the zustand store that holds the editor buffer, machine state and settings
- `src/lib/types.ts`: TypeScript types for the state the backend returns
- `src/lib/useMachine.ts`: the hook components use to read data derived from that state
- `src/lib/mips.ts`, `format.ts`, `examples.ts`, `reference.ts`: instruction decoding and the datapath model, number formatting, the example programs, and the instruction and syscall reference

Colours, type and spacing follow [`DESIGN.md`](../DESIGN.md); the tokens live in `src/app/globals.css`.
