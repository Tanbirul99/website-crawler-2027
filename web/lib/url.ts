/** Client-side URL check and normalization; the API checks again (and does SSRF checks). */

export type UrlCheck = { ok: true; url: string } | { ok: false; error: string };

export function checkUrl(raw: string): UrlCheck {
  const value = raw.trim();
  if (!value) return { ok: false, error: "Enter a website address." };
  if (/\s/.test(value)) return { ok: false, error: "A web address cannot contain spaces." };
  const candidate = /^[a-z][a-z0-9+.-]*:\/\//i.test(value) ? value : `https://${value}`;
  let parsed: URL;
  try {
    parsed = new URL(candidate);
  } catch {
    return { ok: false, error: "That does not look like a web address." };
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return { ok: false, error: "Only http and https addresses are supported." };
  }
  if (parsed.username || parsed.password) {
    return { ok: false, error: "Addresses with a user name or password are not supported." };
  }
  const host = parsed.hostname;
  if (!host.includes(".") && !host.startsWith("[")) {
    return { ok: false, error: "Include the domain ending, e.g. example.com." };
  }
  return { ok: true, url: parsed.toString() };
}
