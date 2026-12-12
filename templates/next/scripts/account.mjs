// Keep the factory's PKCE and storage logic in one place.
import { copyFile, mkdir } from "node:fs/promises";

await mkdir("public/account", { recursive: true });
await copyFile("../product/public/account/account.js", "public/account/account.js");
