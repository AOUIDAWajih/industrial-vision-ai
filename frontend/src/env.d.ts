interface ImportMetaEnv {
  /** Base URL of the inspection API, e.g. http://localhost:8100 (no trailing slash needed). */
  readonly VITE_API_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
