/**
 * The app-wide authenticated API client (provided by `plugins/api.ts`).
 * See `createApiClient` for the refresh behaviour. `apiErrorMessage` lives in `utils/apiError.ts`.
 */
export function useApi() {
  return useNuxtApp().$api
}
