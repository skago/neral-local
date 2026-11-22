/**
 * AUTH-P0-4 §9: single shared safe-redirect validator. This module is a
 * thin re-export so product auth surfaces import one name from one place —
 * the implementation itself lives in packages/web-auth and is the ONLY
 * redirect validator in the repo.
 */
export { safeAuthRedirect } from "../../../../../../packages/web-auth/src/auth";
