/**
 * HTMX wrapper — framework-agnostic.
 *
 * Attaches an HTMX instance, applies safe defaults for fusion backends
 * (cross-origin fragments), and exposes typed request helpers. Zero
 * dependencies: pass any htmx 1.x/2.x instance (e.g. `import htmx from
 * 'htmx.org'`) or let `attachHtmx` pick one from `window.htmx`.
 */

/** Minimal structural type — keeps this module decoupled from htmx's own types. */
export interface HtmxLike {
  config?: Record<string, unknown>;
  on?: (event: string, handler: (event: Event) => void) => void;
  off?: (event: string, handler: (event: Event) => void) => void;
  onLoad?: (handler: (root: Element | Document) => void) => void;
  trigger?: (element: Element | string, event: string, detail?: unknown) => void;
  ajax?: (verb: string, path: string, context?: Record<string, unknown>) => unknown;
  process?: (root?: Element | Document) => void;
  [key: string]: unknown;
}

declare global {
  interface Window {
    htmx?: HtmxLike;
  }
}

export interface HtmxConfig {
  /** Allow requests to the fusion backend origin (fragments). Default: false. */
  selfRequestsOnly?: boolean;
  /** Global indicator element id toggled during requests. Default: 'htmx-global-indicator'. */
  indicatorId?: string;
  [key: string]: unknown;
}

const DEFAULT_CONFIG: HtmxConfig = {
  selfRequestsOnly: false,
  indicatorId: 'htmx-global-indicator',
};

/** True when the given headers object carries the htmx request marker. */
export function isHtmxRequest(headers?: Headers | Record<string, string>): boolean {
  if (!headers) return false;
  const value =
    headers instanceof Headers
      ? headers.get('HX-Request')
      : (headers as Record<string, string>)['HX-Request'];
  return String(value ?? '').toLowerCase() === 'true';
}

/** True when the request targets a fragment swap (HX-Target present). */
export function isFragmentRequest(headers?: Headers | Record<string, string>): boolean {
  if (!headers) return false;
  const value =
    headers instanceof Headers ? headers.get('HX-Target') : (headers as Record<string, string>)['HX-Target'];
  return Boolean(value);
}

/**
 * Attach an htmx instance and apply fusion-friendly defaults.
 * Returns the instance. When `instance` is omitted, resolves from
 * `window.htmx` (import the runtime somewhere first).
 */
export function attachHtmx(instance?: HtmxLike, config: HtmxConfig = {}): HtmxLike | null {
  const htmx = instance ?? (typeof window !== 'undefined' ? window.htmx : undefined) ?? null;
  if (!htmx) return null;

  const options = { ...DEFAULT_CONFIG, ...config };
  htmx.config = {
    ...(htmx.config ?? {}),
    selfRequestsOnly: options.selfRequestsOnly ?? false,
  };
  if (typeof window !== 'undefined') window.htmx = htmx;
  return htmx;
}

export function getConfig(htmx: HtmxLike): Record<string, unknown> {
  return { ...(htmx.config ?? {}) };
}

export function setConfig(htmx: HtmxLike, config: Record<string, unknown>): HtmxLike {
  htmx.config = { ...(htmx.config ?? {}), ...config };
  return htmx;
}

/** Show/hide a global request indicator bound to htmx lifecycle events. */
export function bindIndicator(htmx: HtmxLike, indicatorId = 'htmx-global-indicator'): () => void {
  const el = (): HTMLElement | null =>
    typeof document !== 'undefined' ? document.getElementById(indicatorId) : null;
  const on = htmx.on ?? (() => undefined);

  const show = (): void => {
    const node = el();
    if (node) node.classList.add('is-active');
  };
  const hide = (): void => {
    const node = el();
    if (node) node.classList.remove('is-active');
  };

  on('htmx:beforeRequest', show);
  on('htmx:afterRequest', hide);
  on('htmx:responseError', hide);
  on('htmx:sendError', hide);

  return () => {
    hide();
  };
}

/** Detail payload of htmx swap events (structural — decoupled from htmx types). */
export interface HtmxSwapDetail {
  elt: Element;
  target?: Element | null;
  [key: string]: unknown;
}

/** Wait for an htmx element swap (used after `hx-boost` navigation). */
export function onSwap(
  htmx: HtmxLike,
  handler: (detail: HtmxSwapDetail) => void,
): () => void {
  const on = htmx.on ?? (() => undefined);
  const listener = handler as unknown as (event: Event) => void;
  on('htmx:afterSwap', listener);
  return () => {
    htmx.off?.('htmx:afterSwap', listener);
  };
}

export function onBeforeRequest(htmx: HtmxLike, handler: (event: Event) => void): () => void {
  htmx.on?.('htmx:beforeRequest', handler);
  return () => htmx.off?.('htmx:beforeRequest', handler);
}

export function onAfterSettle(htmx: HtmxLike, handler: (event: Event) => void): () => void {
  htmx.on?.('htmx:afterSettle', handler);
  return () => htmx.off?.('htmx:afterSettle', handler);
}

export interface HtmxRequestOptions extends Record<string, unknown> {
  target?: string | Element;
  swap?: string;
  values?: Record<string, unknown>;
  headers?: Record<string, string>;
  indicator?: string | Element;
}

/** Issue an HTMX request (falls back to fetch when `ajax` is unavailable). */
export async function request(
  htmx: HtmxLike | null | undefined,
  method: string,
  url: string,
  options: HtmxRequestOptions = {},
): Promise<unknown> {
  const verb = method.toUpperCase();
  if (htmx && typeof htmx.ajax === 'function') {
    return htmx.ajax(verb, url, options);
  }
  if (typeof fetch !== 'function') return undefined;
  return fetch(url, {
    method: verb,
    headers: options.headers,
  });
}

/** Swap a URL into *target* via HTMX. */
export function swap(
  htmx: HtmxLike | null | undefined,
  url: string,
  target?: string | Element,
  options: HtmxRequestOptions = {},
): Promise<unknown> {
  return request(htmx, 'GET', url, { ...options, target: target ?? options.target });
}

/** Trigger an HTMX client event. */
export function trigger(
  htmx: HtmxLike | null | undefined,
  element: Element | string,
  event: string,
  detail?: unknown,
): void {
  htmx?.trigger?.(element, event, detail);
}

/** Toggle the busy state on the global indicator and document body. */
export function busy(active: boolean, indicatorId = 'htmx-global-indicator'): void {
  if (typeof document === 'undefined') return;
  const node = document.getElementById(indicatorId);
  if (node) node.classList.toggle('is-active', active);
  document.body?.classList.toggle('fusion-busy', active);
}

/** Read the CSRF token from cookies. */
export function csrf(headerName = 'X-CSRFToken', cookieName = 'csrftoken'): string {
  if (typeof document === 'undefined') return '';
  const cookies = document.cookie ? document.cookie.split(';') : [];
  for (const raw of cookies) {
    const [name, ...rest] = raw.trim().split('=');
    if (name === cookieName) return decodeURIComponent(rest.join('='));
  }
  return '';
}

/** Browser history helpers for HTMX navigations. */
export const history = {
  push(url: string): void {
    if (typeof window !== 'undefined' && window.history) {
      window.history.pushState({}, '', url);
    }
  },
  replace(url: string): void {
    if (typeof window !== 'undefined' && window.history) {
      window.history.replaceState({}, '', url);
    }
  },
};

export default {
  attachHtmx,
  isHtmxRequest,
  isFragmentRequest,
  bindIndicator,
  onSwap,
  onBeforeRequest,
  onAfterSettle,
  request,
  swap,
  trigger,
  busy,
  csrf,
  history,
  setConfig,
  getConfig,
};
