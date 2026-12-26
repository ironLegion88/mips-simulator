import { BrowserEngine } from './browser';
import { HttpEngine } from './http';
import type { Engine } from './types';

export * from './types';

/**
 * The simulator this build of the app uses, a new one for each caller: in the browser, or with
 * NEXT_PUBLIC_ENGINE=http in the Python server, which holds a single machine for all its clients.
 * Only the build chooses. A link must not be able to point the app at another server.
 */
export function createEngine(): Engine {
  if (process.env.NEXT_PUBLIC_ENGINE === 'http') {
    return new HttpEngine((process.env.NEXT_PUBLIC_API_URL ?? 'http://127.0.0.1:5001').replace(/\/$/, ''));
  }
  const files = process.env.NEXT_PUBLIC_ENGINE_FILES;
  return new BrowserEngine(files ? JSON.parse(files) : null, `${process.env.NEXT_PUBLIC_BASE_PATH}/engine/`);
}
