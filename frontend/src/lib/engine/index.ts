import { HttpEngine } from './http';
import type { Engine } from './types';

export * from './types';

/** A simulator of its own for each caller. The server, however, holds a single machine for all its clients. */
export function createEngine(): Engine {
  return new HttpEngine((process.env.NEXT_PUBLIC_API_URL ?? 'http://127.0.0.1:5001').replace(/\/$/, ''));
}
