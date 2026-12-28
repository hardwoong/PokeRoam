// Runs the real friend server code (server/src/index.js) on this computer with an empty in-memory database.
//   node scripts/sync_test_server.mjs [port]
//   POKEROAM_SYNC_URL=http://127.0.0.1:8799 MINIGAME_TEST_PART=share bash scripts/run_dev.sh --minigame-test
// Extra paths for tests: /__log lists the uploads so far, /__mode?fail=1&delay=500 makes the next uploads fail or wait.
// For trades, /__mode?trade=fail stops the requests before the server, /__mode?trade=lose loses only the answers,
// /__trades lists the table and /__age?days=8 makes all trades older.
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";

const root = new URL("../server/", import.meta.url);
const code = readFileSync(new URL("src/index.js", root), "utf8");
const worker = (await import(`data:text/javascript;base64,${Buffer.from(code).toString("base64")}`)).default;
const sqlite = new DatabaseSync(":memory:");
sqlite.exec(readFileSync(new URL("schema.sql", root), "utf8"));

const statement = (sql, args = []) => ({
  bind: (...values) => statement(sql, values),
  first: async () => sqlite.prepare(sql).get(...args) ?? null,
  all: async () => ({ results: sqlite.prepare(sql).all(...args) }),
  run: async () => sqlite.prepare(sql).run(...args),
});
const env = { DB: { prepare: (sql) => statement(sql) } };
let uploads = [];
let mode = { fail: 0, delay: 0, trade: "" };

createServer(async (req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  if (url.pathname === "/__log") return res.end(JSON.stringify(uploads));
  if (url.pathname === "/__mode") {
    mode = { fail: Number(url.searchParams.get("fail") ?? 0), delay: Number(url.searchParams.get("delay") ?? 0),
      trade: url.searchParams.get("trade") ?? "" };
    if (url.searchParams.has("reset")) uploads = [];
    return res.end("ok");
  }
  if (url.pathname === "/__trades") return res.end(JSON.stringify(sqlite.prepare("SELECT * FROM trades").all()));
  if (url.pathname === "/__age") {
    sqlite.prepare("UPDATE trades SET created_at = created_at - ?").run(Number(url.searchParams.get("days")) * 86400);
    return res.end("ok");
  }
  const isTrade = url.pathname.startsWith("/api/trade");
  if (isTrade && mode.trade === "fail") return res.writeHead(500).end("{}");
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const body = Buffer.concat(chunks).toString();
  let status = 500;
  let text = "{}";
  if (req.method === "PUT") await new Promise((done) => setTimeout(done, mode.delay));
  if (req.method !== "PUT" || !mode.fail) {
    const answer = await worker.fetch(
      new Request(url, { method: req.method, headers: req.headers, body: body || undefined }), env);
    status = answer.status;
    text = await answer.text();
  }
  if (isTrade && mode.trade === "lose") return res.writeHead(500).end("{}");
  if (req.method === "PUT") uploads.push({ code: url.pathname.split("/").pop(), status, profile: JSON.parse(body) });
  res.writeHead(status, { "Content-Type": "application/json" }).end(text);
}).listen(Number(process.argv[2] ?? 8799), "127.0.0.1", () => console.log("ready"));
