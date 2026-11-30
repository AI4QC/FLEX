/*
 * Theme choice: follow the OS, or override it.
 *
 * The choice is written to `data-theme` on <html>, which theme.css keys off, and
 * remembered in localStorage. "system" removes the attribute so the media query
 * takes over again.
 *
 * A theme change also has to invalidate anything that read a CSS variable and
 * kept the value - the canvas scatters resolve tokens to literal colours because
 * a 2D context cannot parse var(...). Listeners registered here are notified so
 * they can redraw.
 */

export type ThemeChoice = "system" | "light" | "dark";

const STORAGE_KEY = "flex-theme";
const listeners = new Set<() => void>();

export function readThemeChoice(): ThemeChoice {
  const stored = localStorage.getItem(STORAGE_KEY);
  return stored === "light" || stored === "dark" ? stored : "system";
}

export function applyThemeChoice(choice: ThemeChoice): void {
  const root = document.documentElement;
  if (choice === "system") {
    root.removeAttribute("data-theme");
    localStorage.removeItem(STORAGE_KEY);
  } else {
    root.setAttribute("data-theme", choice);
    localStorage.setItem(STORAGE_KEY, choice);
  }
  listeners.forEach((listener) => listener());
}

/** True when dark is currently in effect, whether chosen or inherited from the OS. */
export function isDarkActive(): boolean {
  const attribute = document.documentElement.getAttribute("data-theme");
  if (attribute === "dark") return true;
  if (attribute === "light") return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export function onThemeChange(listener: () => void): () => void {
  listeners.add(listener);
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  // An OS-level change matters too, but only while the choice is "system".
  const onMedia = () => {
    if (!document.documentElement.hasAttribute("data-theme")) listener();
  };
  media.addEventListener("change", onMedia);
  return () => {
    listeners.delete(listener);
    media.removeEventListener("change", onMedia);
  };
}
