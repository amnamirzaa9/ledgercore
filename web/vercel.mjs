const configuredOrigin = process.env.LEDGERCORE_API_ORIGIN;

if (!configuredOrigin) {
  throw new Error("Set LEDGERCORE_API_ORIGIN in the Vercel project settings.");
}

let apiOrigin;
try {
  apiOrigin = new URL(configuredOrigin);
} catch {
  throw new Error("LEDGERCORE_API_ORIGIN must be a valid HTTPS origin.");
}

if (
  apiOrigin.protocol !== "https:" ||
  !apiOrigin.host ||
  apiOrigin.username ||
  apiOrigin.password ||
  apiOrigin.pathname !== "/" ||
  apiOrigin.search ||
  apiOrigin.hash
) {
  throw new Error("LEDGERCORE_API_ORIGIN must be an HTTPS origin without credentials or a path.");
}

export const config = {
  rewrites: [
    {
      source: "/api/:path*",
      destination: `${apiOrigin.origin}/api/:path*`,
    },
    {
      source: "/(.*)",
      destination: "/index.html",
    },
  ],
};

// Keep a default export as well for Vercel CLI/runtime versions that read
// programmatic configuration from the module default export.
export default config;
