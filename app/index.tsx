import { Redirect } from "expo-router";

// On the web, Vercel serves the landing page at "/". The native app still opens at "/",
// so send it to the Groups tab (or to sign-in, via the protected routes in _layout).
export default function Index() {
  return <Redirect href="/home" />;
}
