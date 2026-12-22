/**
 * Interactive runtime bootstrap — coordinates HTMX, Alpine, the lifecycle
 * bridge, stores, magics, CSRF injection, and Alpine↔HTMX parameter sync.
 *
 * Resolves `window.__FUSION_INTERACTIVE__` (emitted by
 * `{% interactive_assets %}` / `{% interactive_config %}`), attaches both
 * runtimes and returns `{ htmx, alpine, dispose }`.
 */

import {
  attachHtmx,
  csrf as readCsrf,
  request as htmxRequest,
  setConfig,
  type HtmxLike,
} from './htmx';
import {
  attachAlpine,
  bindHtmxAlpine,
  destroyTree,
  initTree,
  registerAlpineStores,
  type AlpineLike,
} from './alpine';

export interface InteractiveHtmxConfig {
  enabled?: boolean;
  source?: string;
  extensions?: string[];
  config?: Record<string, unknown>;
  defaults?: Record<string, unknown>;
  csrf?: {
    enabled?: boolean;
    header?: string;
    cookie?: string;
    inject?: string;
  };
  history?: Record<string, unknown>;
}

export interface InteractiveAlpineConfig {
  enabled?: boolean;
  source?: string;
  csp?: boolean;
  plugins?: Array<unknown>;
  stores?: Record<string, unknown>;
}

export interface InteractiveBridgeConfig {
  enabled?: boolean;
  init_tree?: boolean;
  destroy_tree?: boolean;
  morph?: string;
  event_prefix?: string;
  stores?: boolean;
  magics?: boolean;
  sync_vals?: boolean;
  inject_csrf?: boolean;
  busy_indicator?: boolean;
  error_toast?: boolean;
  focus?: boolean;
  scroll?: string;
}

export interface InteractiveConfig {
  enabled?: boolean;
  version?: string;
  htmx?: InteractiveHtmxConfig;
  alpine?: InteractiveAlpineConfig;
  bridge?: InteractiveBridgeConfig;
  [key: string]: unknown;
}

export interface InitInteractiveOptions {
  htmx?: HtmxLike;
  alpine?: AlpineLike;
  config?: InteractiveConfig;
  onError?: (error: unknown) => void;
  onBusy?: (busy: boolean) => void;
}

export interface InteractiveHandle {
  htmx: HtmxLike | null;
  alpine: AlpineLike | null;
  dispose: () => void;
}

interface HtmxEvent extends Event {
  detail?: Record<string, unknown> & {
    elt?: Element;
    target?: Element;
    parameters?: Record<string, unknown>;
    headers?: Record<string, string>;
    xhr?: XMLHttpRequest;
    failed?: boolean;
    shouldSwap?: boolean;
    pathInfo?: { finalRequestPath?: string };
  };
}

declare global {
  interface Window {
    __FUSION_INTERACTIVE__?: InteractiveConfig;
    __FUSION_INTERACTIVE_BOOTED__?: boolean;
    FusionInteractive?: { init: (options?: InitInteractiveOptions) => InteractiveHandle };
  }
}

function dispatch(target: EventTarget | undefined, name: string, detail: unknown): void {
  if (!target) return;
  target.dispatchEvent(new CustomEvent(name, { detail }));
}

function readAlpineData(alpine: AlpineLike | null, el: Element): Record<string, unknown> | undefined {
  if (!alpine) return undefined;
  try {
    if (typeof alpine.$data === 'function') {
      const data = alpine.$data(el);
      if (data && typeof data === 'object') return data as Record<string, unknown>;
    }
  } catch {
    // fall through to internal stack
  }
  const stack = (el as unknown as { _x_dataStack?: Array<Record<string, unknown>> })._x_dataStack;
  if (Array.isArray(stack) && stack.length > 0) return stack[0];
  return undefined;
}

function nearestValsRoot(el: Element | null | undefined): Element | null {
  if (!el || typeof el.closest !== 'function') return null;
  return el.closest('[data-fusion-vals]');
}

export function initInteractive(options: InitInteractiveOptions = {}): InteractiveHandle {
  const config: InteractiveConfig =
    options.config ??
    (typeof window !== 'undefined' ? window.__FUSION_INTERACTIVE__ : undefined) ??
    {};
  const enabled = config.enabled !== false;
  const bridgeConfig: InteractiveBridgeConfig = config.bridge ?? {};
  const prefix = bridgeConfig.event_prefix ?? 'fusion:';
  const cleanups: Array<() => void> = [];

  let htmx: HtmxLike | null = null;
  let alpine: AlpineLike | null = null;
  let htmxStore: Record<string, unknown> = { lastTrigger: null, lastTarget: null, historyRestore: false };

  if (enabled && config.htmx?.enabled !== false) {
    htmx = attachHtmx(options.htmx);
    if (htmx) {
      const runtimeConfig = config.htmx?.config ?? {};
      const defaults = config.htmx?.defaults ?? {};
      setConfig(htmx, { ...defaults, ...runtimeConfig });
    }
  }

  if (enabled && config.alpine?.enabled !== false) {
    alpine = attachAlpine(options.alpine, {
      plugins: config.alpine?.plugins ?? [],
      stores: config.alpine?.stores ?? {},
      bindHtmx: false,
      htmx: htmx ?? undefined,
    });
  }

  const bridgeEnabled = enabled && config.bridge?.enabled !== false && htmx !== null && alpine !== null;

  const fusionStore = {
    busy: false,
    errors: [] as Array<Record<string, unknown>>,
    notify(message: string, level = 'info'): void {
      if (typeof window === 'undefined') return;
      dispatch(window, `${prefix}notify`, { message, level });
      dispatch(window, 'notify', { message, level });
    },
    confirm(message: string): boolean {
      if (typeof window !== 'undefined' && typeof window.confirm === 'function') {
        return window.confirm(message);
      }
      return false;
    },
    request(url: string, opts: Record<string, unknown> = {}): Promise<unknown> {
      const method = typeof opts.method === 'string' ? opts.method : 'GET';
      return htmxRequest(htmx, method, url, opts);
    },
    swap(url: string, target: string | Element, opts: Record<string, unknown> = {}): Promise<unknown> {
      return htmxRequest(htmx, 'GET', url, { ...opts, target });
    },
  };

  if (alpine && bridgeConfig.stores !== false) {
    registerAlpineStores(alpine, { fusion: fusionStore, htmx: htmxStore });
  }

  if (alpine && bridgeConfig.magics !== false && typeof alpine.magic === 'function') {
    alpine.magic('htmx', () => ({
      instance: htmx,
      trigger: (el: Element | string, event: string, detail?: unknown) => htmx?.trigger?.(el, event, detail),
      ajax: (verb: string, url: string, ctx?: Record<string, unknown>) => htmx?.ajax?.(verb, url, ctx),
      process: (root?: Element | Document) => htmx?.process?.(root),
    }));
    alpine.magic('request', () => (url: string, opts: Record<string, unknown> = {}) =>
      fusionStore.request(url, opts),
    );
    alpine.magic('notify', () => (message: string, level = 'info') => fusionStore.notify(message, level));
    alpine.magic('confirm', () => (message: string) => fusionStore.confirm(message));
    alpine.magic('busy', () => (state?: boolean) => {
      if (typeof state === 'boolean') {
        fusionStore.busy = state;
        options.onBusy?.(state);
      }
      return fusionStore.busy;
    });
    alpine.magic('fragment', () => (url: string, target: string | Element) =>
      fusionStore.swap(url, target),
    );
  }

  const setBusy = (active: boolean): void => {
    if (fusionStore.busy === active) return;
    fusionStore.busy = active;
    if (bridgeConfig.busy_indicator !== false && typeof document !== 'undefined') {
      document.body?.classList.toggle('fusion-busy', active);
    }
    dispatch(typeof window !== 'undefined' ? window : undefined, `${prefix}busy`, { busy: active });
    options.onBusy?.(active);
  };

  if (bridgeEnabled && htmx && alpine) {
    if (bridgeConfig.init_tree !== false) {
      cleanups.push(bindHtmxAlpine(alpine, htmx));
    }

    const on = (name: string, handler: (event: Event) => void): void => {
      htmx?.on?.(name, handler);
      cleanups.push(() => htmx?.off?.(name, handler));
    };

    const skipDestroy = (el: Element | undefined): boolean => {
      if (!el) return true;
      if (bridgeConfig.destroy_tree === false) return true;
      if (el.hasAttribute?.('hx-preserve')) return true;
      return false;
    };

    on('htmx:beforeCleanupElement', (event: Event) => {
      const evt = event as HtmxEvent;
      const el = (evt.detail?.elt ?? evt.target) as Element | undefined;
      if (!skipDestroy(el)) destroyTree(alpine, el);
    });

    on('htmx:load', (event: Event) => {
      const evt = event as HtmxEvent;
      const el = evt.detail?.elt ?? (evt.target as Element | undefined);
      if (el) initTree(alpine, el);
    });

    on('htmx:afterSwap', (event: Event) => {
      const evt = event as HtmxEvent;
      const root = evt.detail?.target ?? evt.detail?.elt;
      if (root) initTree(alpine, root);
      dispatch(window, `${prefix}swap`, { target: root });
    });

    on('htmx:oobAfterSwap', (event: Event) => {
      const evt = event as HtmxEvent;
      const root = evt.detail?.target ?? evt.detail?.elt;
      if (root) initTree(alpine, root);
    });

    on('htmx:afterSettle', (event: Event) => {
      const evt = event as HtmxEvent;
      const root = evt.detail?.target ?? evt.detail?.elt;
      if (root) initTree(alpine, root);
      alpine.nextTick?.(() => {
        if (bridgeConfig.focus === false) return;
        const active = typeof document !== 'undefined' ? document.activeElement : null;
        const autofocus = root?.querySelector?.('[data-autofocus]') as HTMLElement | null;
        if (autofocus) autofocus.focus();
        else if (!active || active === document.body) {
          const first = root?.querySelector?.('input, select, textarea, button') as HTMLElement | null;
          first?.focus();
        }
      });
    });

    on('htmx:historyRestore', () => {
      htmxStore.historyRestore = true;
      if (typeof document !== 'undefined' && document.body) initTree(alpine, document.body);
      dispatch(window, `${prefix}history-restore`, {});
    });

    on('htmx:beforeRequest', () => setBusy(true));
    on('htmx:afterRequest', () => setBusy(false));

    const handleError = (event: Event): void => {
      const evt = event as HtmxEvent;
      const status = evt.detail?.xhr?.status ?? 0;
      const error = {
        status,
        message: status ? `Request failed with status ${status}` : 'Network error',
        path: evt.detail?.pathInfo?.finalRequestPath ?? '',
      };
      fusionStore.errors.push(error);
      if (fusionStore.errors.length > 50) fusionStore.errors.shift();
      options.onError?.(error);
      dispatch(window, `${prefix}error`, error);
      if (bridgeConfig.error_toast !== false) {
        fusionStore.notify(error.message, 'error');
      }
    };
    on('htmx:responseError', handleError);
    on('htmx:sendError', handleError);

    on('htmx:configRequest', (event: Event) => {
      const evt = event as HtmxEvent;
      const detail = evt.detail;
      if (!detail) return;

      // CSRF header injection.
      const csrfConfig = config.htmx?.csrf;
      if ((bridgeConfig.inject_csrf !== false) && csrfConfig?.enabled !== false) {
        const token = readCsrf(csrfConfig?.header ?? 'X-CSRFToken', csrfConfig?.cookie ?? 'csrftoken');
        if (token) {
          detail.headers = { ...(detail.headers ?? {}), [csrfConfig?.header ?? 'X-CSRFToken']: token };
        }
      }

      // Alpine state → hx-vals sync.
      if (bridgeConfig.sync_vals !== false) {
        const root = nearestValsRoot(detail.elt ?? detail.target ?? null);
        const names = root?.getAttribute('data-fusion-vals');
        if (root && names) {
          const data = readAlpineData(alpine, root);
          if (data) {
            const params = { ...(detail.parameters ?? {}) };
            for (const rawName of names.split(',')) {
              const name = rawName.trim();
              if (!name) continue;
              if (name in data) params[name] = data[name];
            }
            detail.parameters = params;
          }
        }
      }
    });
  }

  if (typeof window !== 'undefined') {
    window.FusionInteractive = { init: initInteractive };
    window.__FUSION_INTERACTIVE_BOOTED__ = true;
    dispatch(window, `${prefix}ready`, { htmx, alpine });
  }

  const dispose = (): void => {
    for (const cleanup of cleanups.splice(0)) {
      try {
        cleanup();
      } catch {
        // ignore cleanup errors
      }
    }
    if (typeof window !== 'undefined') window.__FUSION_INTERACTIVE_BOOTED__ = false;
  };

  return { htmx, alpine, dispose };
}

export function autoInit(options: InitInteractiveOptions = {}): InteractiveHandle {
  return initInteractive(options);
}

export default initInteractive;
