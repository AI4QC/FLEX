/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Absolute origin of the API, baked in at build time.
   *
   * Empty in development so paths stay relative and Vite's proxy serves the
   * browser one origin. Set it when the frontend is hosted apart from the API -
   * a static host has no proxy, and a relative `/api/...` would resolve against
   * the static origin. */
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
