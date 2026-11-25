import * as Linking from "expo-linking";

// Static page in public/privacy.html, served by Vercel at /privacy.
const PRIVACY_POLICY_URL = "https://tripwise.raghavgaba.me/privacy";

export function openPrivacyPolicy() {
  void Linking.openURL(PRIVACY_POLICY_URL);
}
