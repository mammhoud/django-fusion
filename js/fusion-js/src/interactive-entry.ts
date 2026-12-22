/**
 * Optional self-hosted interactive runtime entry.
 *
 * Bundles `initInteractive` and boots automatically once the DOM is ready when
 * `window.__FUSION_INTERACTIVE__` is present. Consumers that want manual
 * control can import `initInteractive` directly instead.
 */

import { initInteractive, type InitInteractiveOptions, type InteractiveHandle } from './modules/interactive';

export function autoInit(options: InitInteractiveOptions = {}): InteractiveHandle {
  return initInteractive(options);
}

export function bootInteractive(options: InitInteractiveOptions = {}): InteractiveHandle | null {
  if (typeof window === 'undefined') return null;
  if (window.__FUSION_INTERACTIVE_BOOTED__) return null;
  return initInteractive(options);
}

if (typeof window !== 'undefined') {
  const run = (): void => {
    if (window.__FUSION_INTERACTIVE__) bootInteractive();
  };
  if (typeof document !== 'undefined' && document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', run, { once: true });
  } else {
    run();
  }
}

export * from './modules/interactive';
export default bootInteractive;
