import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
Element.prototype.scrollIntoView ??= () => {};
Element.prototype.hasPointerCapture ??= () => false;
window.scrollTo = () => {};
/** The layout width that components see. Tests start on a desktop screen. */
export const screenWidth = { px: 1440 };
window.matchMedia = (query) => ({ matches: Number(/min-width: (\d+)px/.exec(query)?.[1] ?? Infinity) <= screenWidth.px, media: query, onchange: null, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, dispatchEvent: () => false });
afterEach(() => { cleanup(); screenWidth.px = 1440; localStorage.clear(); sessionStorage.clear(); vi.restoreAllMocks(); history.replaceState(null, "", "/"); });
