/**
 * Where the app lives on its web server: '/' normally, or a path such as '/familytree/' when it
 * shares a domain with other sites (set VITE_BASE_PATH at build time; Vite gives it as BASE_URL).
 *
 * The server keeps working at its own root and stores picture links as '/api/photos/...', so
 * links to the server get the prefix here, on the way in and out, and nowhere else.
 */
const BASE = import.meta.env.BASE_URL || '/';

/** The prefix without its trailing slash: '' at the root, '/familytree' under a path. */
export const BASE_PATH = BASE.replace(/\/+$/, '');

/** An app path ('/dashboard', '/api') as the browser must ask for it. */
export const appPath = (path: string) => BASE_PATH + path;

const SERVER_LINK = '/api/';

/** Server data with its '/api/...' links made reachable from the browser. */
export function addBase<T>(value: T): T {
  if (!BASE_PATH) return value;
  return walk(value, (s) => (s.startsWith(SERVER_LINK) ? BASE_PATH + s : s));
}

/** Browser data with the prefix taken off those links again, as the server stores them. */
export function removeBase<T>(value: T): T {
  if (!BASE_PATH) return value;
  const prefixed = BASE_PATH + SERVER_LINK;
  return walk(value, (s) => (s.startsWith(prefixed) ? s.slice(BASE_PATH.length) : s));
}

function walk<T>(value: T, fix: (s: string) => string): T {
  if (typeof value === 'string') return fix(value) as unknown as T;
  if (Array.isArray(value)) return value.map((v) => walk(v, fix)) as unknown as T;
  if (value && typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype) {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) out[k] = walk(v, fix);
    return out as T;
  }
  return value;
}
