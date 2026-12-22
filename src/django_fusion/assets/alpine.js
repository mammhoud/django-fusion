/**
 * Optional Alpine.js runtime entry for django-fusion.
 *
 * Only built when `alpinejs` is installed (see webpack/workspaces/default.js).
 * Reads `window.__FUSION_ALPINE__` emitted by `{% fusion_alpine_config %}`,
 * registers configured plugins/stores, exposes `window.Alpine`, and wires the
 * HTMX lifecycle bridge (`initTree` after swaps, `destroyTree` on cleanup).
 */
import Alpine from "alpinejs";

const config = (typeof window !== "undefined" && window.__FUSION_ALPINE__) || {};
const registry =
  (typeof window !== "undefined" && window.__FUSION_ALPINE_PLUGIN_REGISTRY__) || {};
const pluginList =
  (typeof window !== "undefined" && window.__FUSION_ALPINE_PLUGINS__) || [];

if (typeof Alpine.plugin === "function") {
  for (const spec of config.plugins || []) {
    const plugin =
      typeof spec === "string" ? registry[spec] || pluginList[Number(spec)] : spec;
    if (plugin) Alpine.plugin(plugin);
  }
}

if (typeof Alpine.store === "function") {
  for (const [name, value] of Object.entries(config.stores || {})) {
    Alpine.store(name, value);
  }
}

if (typeof window !== "undefined") {
  window.Alpine = Alpine;

  const htmx = window.htmx;
  if (htmx) {
    if (typeof htmx.onLoad === "function") {
      htmx.onLoad((root) => {
        if (typeof Alpine.initTree === "function") Alpine.initTree(root);
      });
    }
    if (typeof htmx.on === "function") {
      htmx.on("htmx:beforeCleanupElement", (event) => {
        if (typeof Alpine.destroyTree === "function" && event && event.target) {
          Alpine.destroyTree(event.target);
        }
      });
    }
  }
}

export { Alpine };
export default Alpine;
