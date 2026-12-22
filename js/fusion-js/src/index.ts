/**
 * fusion-js — modular, framework-agnostic TS/ESM modules for
 * django-fusion frontends. Import individual modules for tree-shaking,
 * or use this barrel for convenience.
 *
 * ```ts
 * import { createTheme, initScrollReveal } from 'fusion-js';
 * ```
 */

export * from './modules/htmx';
export * from './modules/alpine';
export * from './modules/interactive';
export * from './modules/nav';
export * from './modules/sse';
export * from './modules/fragments';
export * from './modules/scroll';
export * from './modules/theme';
export * from './skeleton';
export * from './component-loader';
export * from './perf';
export { autoInit, bootInteractive } from './interactive-entry';

export { default } from './modules/index';
