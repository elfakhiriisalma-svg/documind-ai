// Copy only pinned local Swagger assets; the application needs no CDN requests.
import { mkdirSync, copyFileSync } from "node:fs";
mkdirSync("public/vendor/swagger", { recursive: true });
for (const file of [
  "swagger-ui-bundle.js",
  "swagger-ui.css",
  "favicon-32x32.png",
  "LICENSE",
]) {
  copyFileSync(
    `node_modules/swagger-ui-dist/${file}`,
    `public/vendor/swagger/${file}`,
  );
}
