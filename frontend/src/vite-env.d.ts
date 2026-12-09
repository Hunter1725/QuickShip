/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_ORDERING_API_BASE_URL?: string;
  readonly VITE_PAYMENT_API_BASE_URL?: string;
  readonly VITE_WORKFLOW_API_BASE_URL?: string;
  readonly VITE_SHOW_DEV_CONTROLS?: string;
  readonly VITE_OIDC_AUTHORITY?: string;
  readonly VITE_OIDC_CLIENT_ID?: string;
  readonly VITE_OIDC_SCOPE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
