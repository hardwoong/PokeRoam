// PokeRoam Friend Sync Worker (Cloudflare Workers + D1)
// Lightweight, privacy-first party profile sync via 6-char Friend Codes.

const CODE_RE = /^[A-Z0-9]{6}$/;
const MAX_PAYLOAD_BYTES = 6144;
const MAX_BATCH_CODES = 20;

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, PUT, POST, OPTIONS",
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

// Trades. A Pokémon must never get lost or doubled, so every change of a trade is one conditional UPDATE, the answer
// is read back from the table, and any request may be sent again after a lost answer.

const TRADE_ID_RE = /^[a-f0-9-]{36}$/;
const TRADE_SECONDS = 7 * 86400;
const KEEP_SECONDS = 90 * 86400;
const MAX_OFFERS_SENT = 5;
const MAX_OFFERS_RECEIVED = 20;
const MAX_PET_CHARS = 1500;

/** `reason` tells the app that the answer is final. Without it, the app tries again later. */
const refuse = (reason, status) => jsonResp({ error: "Trade refused", reason }, status);

function validPet(pet) {
  return Boolean(
    pet &&
      typeof pet === "object" &&
      Number.isInteger(pet.speciesId) &&
      pet.speciesId > 0 &&
      typeof pet.isShiny === "boolean" &&
      ["male", "female", "genderless"].includes(pet.gender) &&
      Number.isInteger(pet.level) &&
      pet.level >= 1 &&
      pet.level <= 100 &&
      JSON.stringify(pet).length <= MAX_PET_CHARS
  );
}

/** The Pokémon given must be the one asked for. It may have grown meanwhile. */
function matches(pet, want) {
  return (
    pet.speciesId === want.speciesId &&
    pet.isShiny === want.isShiny &&
    pet.gender === want.gender &&
    pet.level >= want.level &&
    (!want.activeFormId || (Array.isArray(pet.unlockedFormIds) && pet.unlockedFormIds.includes(want.activeFormId)))
  );
}

/** Whether the request comes from the owner of this friend code. */
async function isOwner(request, env, code) {
  const auth = request.headers.get("Authorization") || "";
  const secret = auth.startsWith("Bearer ") ? auth.slice(7).trim() : "";
  if (!CODE_RE.test(code) || secret.length < 16 || secret.length > 128) return false;
  const row = await env.DB.prepare("SELECT secret_hash FROM profiles WHERE code = ?").bind(code).first();
  return Boolean(row) && row.secret_hash === (await sha256Hex(secret));
}

async function listTrades(env, code, now) {
  await env.DB.prepare(
    "UPDATE trades SET status = 'expired', updated_at = ? WHERE status = 'offered' AND created_at < ? AND (from_code = ? OR to_code = ?)"
  )
    .bind(now, now - TRADE_SECONDS, code, code)
    .run();
  const sent = await env.DB.prepare(
    "SELECT id, status, reply FROM trades WHERE from_code = ? AND from_done = 0 AND status != 'cancelled' ORDER BY created_at DESC LIMIT 40"
  )
    .bind(code)
    .all();
  const received = await env.DB.prepare(
    "SELECT id, from_code, give, want, created_at FROM trades WHERE to_code = ? AND status = 'offered' ORDER BY created_at LIMIT 40"
  )
    .bind(code)
    .all();
  return {
    sent: (sent.results || []).map((r) => ({ id: r.id, status: r.status, pet: r.reply ? JSON.parse(r.reply) : null })),
    received: (received.results || []).map((r) => ({
      id: r.id,
      from: r.from_code,
      give: JSON.parse(r.give),
      want: JSON.parse(r.want),
      createdAt: r.created_at,
    })),
  };
}

async function changeTrade(env, id, action, code, body, now) {
  const read = () => env.DB.prepare("SELECT * FROM trades WHERE id = ?").bind(id).first();
  const run = (sql, ...args) => env.DB.prepare(sql).bind(...args).run();
  let row = await read();

  if (action === "offer") {
    if (!row) {
      const to = normalizeCode(body.to);
      if (!validPet(body.give) || !validPet(body.want) || to === code) return refuse("invalid", 400);
      if (!(await env.DB.prepare("SELECT code FROM profiles WHERE code = ?").bind(to).first())) return refuse("no_friend", 404);
      const open = await env.DB.prepare(
        "SELECT SUM(from_code = ?) AS sent, SUM(to_code = ?) AS received FROM trades WHERE status = 'offered' AND created_at >= ? AND (from_code = ? OR to_code = ?)"
      )
        .bind(code, to, now - TRADE_SECONDS, code, to)
        .first();
      if ((open?.sent || 0) >= MAX_OFFERS_SENT) return refuse("too_many", 429);
      if ((open?.received || 0) >= MAX_OFFERS_RECEIVED) return refuse("friend_busy", 429);
      await run("DELETE FROM trades WHERE updated_at < ? AND (from_done = 1 OR status IN ('cancelled', 'declined', 'expired'))", now - KEEP_SECONDS);
      await run(
        "INSERT OR IGNORE INTO trades (id, from_code, to_code, give, want, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'offered', ?, ?)",
        id, code, to, JSON.stringify(body.give), JSON.stringify(body.want), now, now
      );
    }
  } else if (action === "cancel") {
    // Without an offer the row still goes in, so an offer that arrives late finds it cancelled
    await run(
      "INSERT OR IGNORE INTO trades (id, from_code, to_code, give, want, status, created_at, updated_at) VALUES (?, ?, '', '{}', '{}', 'cancelled', ?, ?)",
      id, code, now, now
    );
    await run("UPDATE trades SET status = 'cancelled', updated_at = ? WHERE id = ? AND from_code = ? AND status = 'offered'", now, id, code);
  } else if (action === "done") {
    await run("UPDATE trades SET from_done = 1, updated_at = ? WHERE id = ? AND from_code = ? AND status != 'offered'", now, id, code);
  } else if (action === "decline") {
    await run("UPDATE trades SET status = 'declined', updated_at = ? WHERE id = ? AND to_code = ? AND status = 'offered'", now, id, code);
  } else if (action === "accept") {
    if (!row || row.to_code !== code) return refuse("gone", 409);
    if (!validPet(body.pet) || typeof body.pet.id !== "string" || !matches(body.pet, JSON.parse(row.want))) return refuse("invalid", 400);
    await run(
      "UPDATE trades SET status = 'accepted', reply = ?, updated_at = ? WHERE id = ? AND to_code = ? AND status = 'offered' AND created_at >= ?",
      JSON.stringify(body.pet), now, id, code, now - TRADE_SECONDS
    );
    row = await read();
    // The same Pokémon again: the first answer got lost on its way
    if (row.status !== "accepted" || JSON.parse(row.reply).id !== body.pet.id) return refuse("gone", 409);
    return jsonResp({ status: "accepted", pet: JSON.parse(row.give) });
  } else {
    return jsonResp({ error: "Not found" }, 404);
  }

  row = await read();
  if (row && row.from_code !== code && row.to_code !== code) return refuse("invalid", 403);
  return jsonResp({ status: row ? row.status : "gone", pet: row?.reply && row.from_code === code ? JSON.parse(row.reply) : null });
}

async function handleTrades(request, env, path) {
  const now = Math.floor(Date.now() / 1000);
  const list = path.match(/^\/api\/trades\/([A-Za-z0-9-]+)$/);
  if (list && request.method === "GET") {
    const code = normalizeCode(list[1]);
    if (!(await isOwner(request, env, code))) return refuse("auth", 403);
    return jsonResp(await listTrades(env, code, now), 200, { "Cache-Control": "no-store" });
  }
  const change = path.match(/^\/api\/trade\/([^/]+)\/([a-z]+)$/);
  if (change && request.method === "POST" && TRADE_ID_RE.test(change[1])) {
    const text = await request.text();
    let body = null;
    try {
      if (text.length <= MAX_PAYLOAD_BYTES) body = JSON.parse(text);
    } catch {
      // answered below
    }
    if (!body || typeof body !== "object") return refuse("invalid", 400);
    const code = normalizeCode(body.code);
    if (!(await isOwner(request, env, code))) return refuse("auth", 403);
    return changeTrade(env, change[1], change[2], code, body, now);
  }
  return jsonResp({ error: "Not found" }, 404);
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

    if (path.startsWith("/api/trade")) return handleTrades(request, env, path);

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
