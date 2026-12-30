/** @type {import('next').NextConfig} */
const backend = process.env.BACKEND_URL || "http://localhost:8000";
const common = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "same-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];
export default {
  output: "standalone",
  poweredByHeader: false,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  // the automation pages moved out of settings; old links and bookmarks keep working
  async redirects() {
    return [
      { source: "/settings/automation", has: [{ type: "query", key: "tab", value: "cadences" }], destination: "/automation/cadences", permanent: false },
      { source: "/settings/automation/:path*", destination: "/automation", permanent: false },
      { source: "/settings/assignment", destination: "/automation/assignment", permanent: false },
    ];
  },
  async headers() {
    return [
      // the public web form is meant to be embedded in the company site (SPEC 12.1); everything else must not be framed
      { source: "/f/:id", headers: [...common, { key: "Content-Security-Policy", value: "frame-ancestors *" }] },
      // the website assistant opens inside the floating widget on the company site
      { source: "/chat", headers: [...common, { key: "Content-Security-Policy", value: "frame-ancestors *" }] },
      { source: "/((?!f/|chat$).*)", headers: [...common, { key: "X-Frame-Options", value: "DENY" }, { key: "Content-Security-Policy", value: "frame-ancestors 'none'" }] },
      { source: "/sw.js", headers: [{ key: "Cache-Control", value: "no-cache" }, { key: "Service-Worker-Allowed", value: "/" }] },
    ];
  },
};
