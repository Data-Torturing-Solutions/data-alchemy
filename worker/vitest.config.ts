import { cloudflareTest } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [
    cloudflareTest({
      wrangler: { configPath: "./wrangler.jsonc" },
      // ROOM_CODES "" turns the production room allow-list off: each test uses its own fresh room code
      miniflare: { bindings: { ADMIN_TOKEN: "test-admin-token", ROOM_CODES: "" } },
    }),
  ],
  test: { include: ["test/**/*.test.ts"] },
});
