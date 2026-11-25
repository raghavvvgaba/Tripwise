// Google blocks OAuth inside embedded app browsers (error: disallowed_useragent).
// Links opened from X, LinkedIn, Instagram, Facebook, etc. land in one of these,
// so the sign-in screen warns the user to open the page in a real browser.
const IN_APP_BROWSER_PATTERN = /LinkedInApp|Twitter|FBAN|FBAV|Instagram|Snapchat|Line\/|; wv\)/i;

export function isInAppBrowser(): boolean {
  if (process.env.EXPO_OS !== "web" || typeof navigator === "undefined") return false;
  return IN_APP_BROWSER_PATTERN.test(navigator.userAgent);
}
