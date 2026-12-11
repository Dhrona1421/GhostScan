/** @type {import('next').NextConfig} */
const allowedDevOrigins = (process.env.NEXT_ALLOWED_DEV_ORIGINS ?? "")
  .split(",")
  .map((origin) => origin.trim())
  .filter(Boolean);

const nextConfig = {
  reactStrictMode: true,
  output: "standalone",
  // Keep the dev HMR allowlist opt-in and explicit for remote preview hosts.
  allowedDevOrigins,
  async rewrites() {
    const backend = process.env.GHOSTSCAN_API_PROXY_TARGET;
    return backend ? [{ source: "/api/:path*", destination: `${backend}/api/:path*` }] : [];
  },
};

module.exports = nextConfig;
