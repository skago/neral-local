export type CaptchaConfig =
  | { required: false }
  | { required: true; provider: "turnstile"; siteKey: string };

/** Public-only CAPTCHA configuration. The provider secret never enters Web. */
export function captchaConfig(): CaptchaConfig {
  if (process.env.NEXT_PUBLIC_CAPTCHA_REQUIRED !== "true") return { required: false };
  const provider = process.env.NEXT_PUBLIC_CAPTCHA_PROVIDER;
  const siteKey = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY;
  if (provider !== "turnstile" || !siteKey || siteKey.includes("replace-with")) {
    throw new Error("Public CAPTCHA is required but not configured");
  }
  return { required: true, provider, siteKey };
}
