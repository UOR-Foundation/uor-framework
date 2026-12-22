import { pathToFileURL } from "node:url";

const [modulePath, payload] = process.argv.slice(2);

if (!modulePath || payload == null) {
  throw new Error("usage: node hologram_peer.mjs /abs/path/to/holo-uor.mjs '{\"foo\":\"bar\"}'");
}

const { jcs, sha256hex, kappa } = await import(pathToFileURL(modulePath).href);
const value = JSON.parse(payload);

let content = value;
if (value && typeof value === "object" && !Array.isArray(value)) {
  const { id, alsoKnownAs, ...rest } = value;
  content = rest;
}

process.stdout.write(kappa("sha256", sha256hex(jcs(content))));
