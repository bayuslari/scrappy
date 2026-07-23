import { NextResponse, type NextRequest } from "next/server";
import { createClient } from "@/lib/supabase/server";

// Supabase redirects here with a `code` after the user clicks the magic link.
// We exchange it for a session cookie, then send them to the dashboard.
//
// Redirect base resolution (so we never bounce to an internal/localhost origin
// behind a proxy like Vercel):
//   1. NEXT_PUBLIC_SITE_URL if set (canonical public URL)
//   2. the x-forwarded-host header (the real domain the request came in on)
//   3. the request origin (local dev fallback)
export async function GET(request: NextRequest) {
  const { searchParams, origin } = new URL(request.url);
  const code = searchParams.get("code");
  const next = searchParams.get("next") ?? "/dashboard";

  const forwardedHost = request.headers.get("x-forwarded-host");
  const forwardedProto = request.headers.get("x-forwarded-proto") ?? "https";
  const base =
    process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/$/, "") ||
    (forwardedHost ? `${forwardedProto}://${forwardedHost}` : origin);

  if (code) {
    const supabase = createClient();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) {
      return NextResponse.redirect(`${base}${next}`);
    }
  }

  return NextResponse.redirect(`${base}/login`);
}
