/**
 * Alpine.js wrapper and HTMX lifecycle bridge — framework-agnostic.
 *
 * Alpine is opt-in and optional; pass an instance (e.g. `import Alpine from
 * 'alpinejs'`) or let `attachAlpine` resolve `window.Alpine`. The bridge
 * re-initializes Alpine trees after HTMX swaps and destroys removed trees so
 * reactive state stays aligned with the DOM.
 *
 * ```ts
 * import { attachAlpine, bindHtmxAlpine } from 'fusion-js/modules/alpine';
 * const alpine = attachAlpine();
 * if (alpine && window.htmx) bindHtmxAlpine(alpine, window.htmx);
 * ```
 */

/** Minimal structural type — keeps this module decoupled from Alpine types. */
export interface AlpineLike {
  initTree?: (root: Element | Document | DocumentFragment) => void;
  destroyTree?: (root: Element | Document | DocumentFragment) => void;
  plugin?: (plugin: unknown) => void;
  store?: (name: string, value?: unknown) => unknown;
  magic?: (name: string, callback: (el: Element, helpers: Record<string, unknown>) => unknown) => void;
  $data?: (el: Element) => Record<string, unknown> | undefined;
  evaluate?: (expression: string, el?: Element) => unknown;
  nextTick?: (callback: () => void) => void;
  version?: string;
  [key: string]: unknown;
}


/** Global runtime configuration emitted by `{% fusion_alpine_config %}`. */
export interface FusionAlpineConfig {
  plugins?: Array<unknown>;
  stores?: Record<string, unknown>;
  csp?: boolean;
  source?: string;
}

export interface AttachAlpineOptions {
  /** Plugins to register before initializing trees. */
  plugins?: Array<unknown>;
  /** Initial `Alpine.store(...)` values. */
  stores?: Record<string, unknown>;
  /** Bind the HTMX lifecycle bridge automatically when `window.htmx` exists. Default: true. */
  bindHtmx?: boolean;
  /** HTMX instance to bind when `bindHtmx` is enabled. */
  htmx?: HtmxLike;
}

import type { HtmxLike } from './htmx';

declare global {
  interface Window {
    Alpine?: AlpineLike;
    __FUSION_ALPINE__?: FusionAlpineConfig;
  }
}

/** Register Alpine plugins; string names resolve from the optional global registry. */
export function registerAlpinePlugins(alpine: AlpineLike, plugins: Array<unknown> = []): void {
  if (typeof alpine.plugin !== 'function') return;
  const registry = (window as unknown as {
    __FUSION_ALPINE_PLUGIN_REGISTRY__?: Record<string, unknown>;
    __FUSION_ALPINE_PLUGINS__?: Array<unknown>;
  });
  for (const spec of plugins) {
    let plugin: unknown = spec;
    if (typeof spec === 'string') {
      plugin =
        registry.__FUSION_ALPINE_PLUGIN_REGISTRY__?.[spec] ??
        registry.__FUSION_ALPINE_PLUGINS__?.[Number(spec)];
    }
    if (plugin) alpine.plugin(plugin);
  }
}

/** Register initial Alpine store values. */
export function registerAlpineStores(
  alpine: AlpineLike,
  stores: Record<string, unknown> = {},
): void {
  if (typeof alpine.store !== 'function') return;
  for (const [name, value] of Object.entries(stores)) {
    alpine.store(name, value);
  }
}

/** Initialize an Alpine tree (defaults to `document.body`). */
export function initTree(alpine: AlpineLike | null | undefined, root?: Element | Document): void {
  if (!alpine || typeof alpine.initTree !== 'function') return;
  const target = root ?? (typeof document !== 'undefined' ? document.body : undefined);
  if (target) alpine.initTree(target);
}

/** Destroy an Alpine tree (used when an HTMX swap removes DOM). */
export function destroyTree(
  alpine: AlpineLike | null | undefined,
  root?: Element | Document | DocumentFragment,
): void {
  if (!alpine || typeof alpine.destroyTree !== 'function') return;
  const target = root ?? (typeof document !== 'undefined' ? document.body : undefined);
  if (target) alpine.destroyTree(target);
}

/**
 * Bind HTMX lifecycle events to Alpine tree init/destroy.
 * Returns an unsubscribe function.
 */
export function bindHtmxAlpine(alpine: AlpineLike, htmx: HtmxLike): () => void {
  let active = true;
  const onLoadHandler = (root: Element | Document): void => {
    if (!active) return;
    initTree(alpine, root);
  };
  const cleanupHandler = (event: Event): void => {
    if (!active) return;
    const target = (event as Event & { target?: Element | Document }).target;
    if (target) destroyTree(alpine, target);
  };

  if (typeof htmx.onLoad === 'function') {
    htmx.onLoad(onLoadHandler);
  } else if (typeof htmx.on === 'function') {
    htmx.on('htmx:afterSwap', (event: Event) => {
      if (!active) return;
      const detail = (event as Event & { detail?: { elt?: Element; target?: Element } }).detail;
      const root = detail?.elt ?? detail?.target;
      if (root) initTree(alpine, root);
    });
    htmx.on('htmx:afterSettle', (event: Event) => {
      if (!active) return;
      const detail = (event as Event & { detail?: { elt?: Element; target?: Element } }).detail;
      const root = detail?.target ?? detail?.elt;
      if (root) initTree(alpine, root);
    });
  }

  if (typeof htmx.on === 'function') {
    htmx.on('htmx:beforeCleanupElement', cleanupHandler);
  }

  return () => {
    active = false;
    if (typeof htmx.off === 'function') {
      htmx.off('htmx:beforeCleanupElement', cleanupHandler);
    }
  };
}

/**
 * Resolve Alpine, apply defaults, register plugins/stores and optionally bind
 * the HTMX bridge. Returns the Alpine instance or null when unavailable.
 */
export function attachAlpine(
  instance?: AlpineLike,
  config: AttachAlpineOptions = {},
): AlpineLike | null {
  const alpine = instance ?? (typeof window !== 'undefined' ? window.Alpine : undefined) ?? null;
  if (!alpine) return null;

  const emitted = typeof window !== 'undefined' ? window.__FUSION_ALPINE__ : undefined;
  const plugins = config.plugins ?? emitted?.plugins ?? [];
  const stores = config.stores ?? emitted?.stores ?? {};

  registerAlpinePlugins(alpine, plugins);
  registerAlpineStores(alpine, stores);

  if (typeof window !== 'undefined') window.Alpine = alpine;

  const shouldBind = config.bindHtmx ?? true;
  const htmx = config.htmx ?? (typeof window !== 'undefined' ? window.htmx : undefined);
  if (shouldBind && htmx) bindHtmxAlpine(alpine, htmx);

  return alpine;
}

export default {
  attachAlpine,
  bindHtmxAlpine,
  destroyTree,
  initTree,
  registerAlpinePlugins,
  registerAlpineStores,
};
