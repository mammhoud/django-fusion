import {
  attachHtmx,
  bindIndicator,
  busy,
  csrf,
  getConfig,
  history,
  isFragmentRequest,
  isHtmxRequest,
  onAfterSettle,
  onBeforeRequest,
  onSwap,
  request,
  setConfig,
  swap,
  trigger,
} from './htmx';
import {
  attachAlpine,
  bindHtmxAlpine,
  destroyTree,
  initTree,
  registerAlpinePlugins,
  registerAlpineStores,
} from './alpine';
import { createSSEClient } from './sse';
import { initInteractive } from './interactive';
import { loadFragment, refreshFragments } from './fragments';
import { initScrollReveal, initSmoothAnchors } from './scroll';
import { createTheme } from './theme';
import { htmxNavAttributes, installHtmxNavigation, isFragmentNavigable } from './nav';

/** Default export aggregating every fusion-js module. */
const fusion = {
  attachHtmx,
  bindIndicator,
  busy,
  csrf,
  getConfig,
  history,
  isFragmentRequest,
  isHtmxRequest,
  onAfterSettle,
  onBeforeRequest,
  onSwap,
  request,
  setConfig,
  swap,
  trigger,
  attachAlpine,
  bindHtmxAlpine,
  destroyTree,
  initTree,
  registerAlpinePlugins,
  registerAlpineStores,
  initInteractive,
  createSSEClient,
  loadFragment,
  refreshFragments,
  initScrollReveal,
  initSmoothAnchors,
  createTheme,
  htmxNavAttributes,
  isFragmentNavigable,
  installHtmxNavigation,
};

export default fusion;
