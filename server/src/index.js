// PokeRoam Friend Sync Worker (Cloudflare Workers + D1)
// Lightweight, privacy-first party profile sync via 6-char Friend Codes.

const CODE_RE = /^[A-Z0-9]{6}$/;
const MAX_PAYLOAD_BYTES = 6144;
const MAX_BATCH_CODES = 20;

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, PUT, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
};

function jsonResp(data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      ...CORS_HEADERS,
      ...extraHeaders,
    },
  });
}

async function sha256Hex(text) {
  const buf = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", buf);
  return [...new Uint8Array(digest)]
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function normalizeCode(raw) {
  return String(raw || "")
    .trim()
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, "");
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }

    const url = new URL(request.url);
    const path = url.pathname;

    if (request.method === "GET" && (path === "/" || path === "/health")) {
      return jsonResp({ ok: true, service: "pokeroam-sync", version: 1 });
    }

    // Batch fetch: GET /api/profiles?codes=ABC123,DEF456
    if (request.method === "GET" && path === "/api/profiles") {
      const rawCodes = (url.searchParams.get("codes") || "").split(",");
      const codes = [...new Set(rawCodes.map(normalizeCode).filter((c) => CODE_RE.test(c)))].slice(
        0,
        MAX_BATCH_CODES
      );
      if (codes.length === 0) {
        return jsonResp({ profiles: {} });
      }
      const placeholders = codes.map(() => "?").join(",");
      const stmt = env.DB.prepare(
        `SELECT code, payload FROM profiles WHERE code IN (${placeholders})`
      ).bind(...codes);
      const { results } = await stmt.all();
      const profiles = {};
      for (const row of results || []) {
        try {
          profiles[row.code] = JSON.parse(row.payload);
        } catch {
          // ignore malformed row
        }
      }
      return jsonResp({ profiles }, 200, { "Cache-Control": "public, max-age=15" });
    }

    // Single profile: GET or PUT /api/profile/:code
    const match = path.match(/^\/api\/profile\/([A-Za-z0-9-]+)$/);
    if (match) {
      const code = normalizeCode(match[1]);
      if (!CODE_RE.test(code)) {
        return jsonResp({ error: "Invalid friend code format (expected 6 chars)" }, 400);
      }

      if (request.method === "GET") {
        const row = await env.DB.prepare("SELECT payload FROM profiles WHERE code = ?")
          .bind(code)
          .first();
        if (!row) {
          return jsonResp({ error: "Friend code not found" }, 404);
        }
        return new Response(row.payload, {
          status: 200,
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "public, max-age=15",
            ...CORS_HEADERS,
          },
        });
      }

      if (request.method === "PUT") {
        const auth = request.headers.get("Authorization") || "";
        const secret = auth.startsWith("Bearer ") ? auth.slice(7).trim() : "";
        if (secret.length < 16 || secret.length > 128) {
          return jsonResp({ error: "Missing or invalid Bearer device secret" }, 401);
        }

        const rawBody = await request.text();
        if (rawBody.length === 0 || rawBody.length > MAX_PAYLOAD_BYTES) {
          return jsonResp({ error: "Payload empty or exceeds 6KB limit" }, 413);
        }

        let parsed;
        try {
          parsed = JSON.parse(rawBody);
        } catch {
          return jsonResp({ error: "Invalid JSON payload" }, 400);
        }
        if (
          !parsed ||
          typeof parsed !== "object" ||
          typeof parsed.nickname !== "string" ||
          !Array.isArray(parsed.roaming)
        ) {
          return jsonResp({ error: "Invalid PokeRoam profile schema" }, 400);
        }

        // Sanitize & bound payload size
        parsed.nickname = parsed.nickname.trim().slice(0, 24) || "Trainer";
        parsed.roaming = parsed.roaming.slice(0, 12);
        const now = Math.floor(Date.now() / 1000);
        parsed.updatedAt = now;
        const cleanJson = JSON.stringify(parsed);

        const secretHash = await sha256Hex(secret);
        const existing = await env.DB.prepare("SELECT secret_hash FROM profiles WHERE code = ?")
          .bind(code)
          .first();

        if (existing) {
          if (existing.secret_hash !== secretHash) {
            return jsonResp({ error: "Friend code already claimed by another device" }, 403);
          }
          await env.DB.prepare(
            "UPDATE profiles SET payload = ?, updated_at = ? WHERE code = ?"
          )
            .bind(cleanJson, now, code)
            .run();
        } else {
          await env.DB.prepare(
            "INSERT INTO profiles (code, secret_hash, payload, updated_at) VALUES (?, ?, ?, ?)"
          )
            .bind(code, secretHash, cleanJson, now)
            .run();
        }

        return jsonResp({ ok: true, code, updatedAt: now });
      }
    }

    return jsonResp({ error: "Not found" }, 404);
  },
};
