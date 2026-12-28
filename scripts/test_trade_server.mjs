// Checks the trade rules of the friend server. Start scripts/sync_test_server.mjs first, anew for every run.
//   node scripts/test_trade_server.mjs http://127.0.0.1:8799
const base = process.argv[2] ?? "http://127.0.0.1:8799";
if (!base.startsWith("http://127.0.0.1:")) throw new Error("only against the local test server");
let checks = 0;
const check = (ok, what) => { checks += 1; if (!ok) { console.log("[FAIL]", what); process.exitCode = 1; } };
const secret = (code) => `secret-of-${code}-0123456789`;
const call = async (code, path, body, key = secret(code)) => {
  const res = await fetch(base + path, {
    method: body ? "POST" : "GET", headers: { Authorization: `Bearer ${key}` }, body: body && JSON.stringify({ code, ...body }),
  });
  return { http: res.status, ...(await res.json()) };
};
const join = (code) => fetch(`${base}/api/profile/${code}`, {
  method: "PUT", headers: { Authorization: `Bearer ${secret(code)}` }, body: JSON.stringify({ nickname: code, roaming: [] }),
});
const pet = (speciesId, more = {}) =>
  ({ id: crypto.randomUUID(), speciesId, isShiny: false, gender: "male", level: 20, unlockedFormIds: [], ...more });
const offer = (id, from, to, give, want) => call(from, `/api/trade/${id}/offer`, { to, give, want });
const act = (id, code, action, more = {}) => call(code, `/api/trade/${id}/${action}`, more);
const list = (code) => call(code, `/api/trades/${code}`);

for (const code of ["AAAAAA", "BBBBBB", "CCCCCC"]) await join(code);
const mine = pet(64), theirs = pet(94, { level: 31 }), want = { speciesId: 94, isShiny: false, gender: "male", level: 30 };

let id = crypto.randomUUID();
check((await offer(id, "AAAAAA", "BBBBBB", mine, want)).status === "offered", "an offer arrives");
check((await offer(id, "AAAAAA", "BBBBBB", mine, want)).status === "offered", "and may be sent twice");
check((await list("BBBBBB")).received.length === 1, "the friend sees it once");
check((await list("CCCCCC")).received.length === 0, "nobody else does");
check((await call("BBBBBB", "/api/trades/BBBBBB", null, secret("CCCCCC"))).reason === "auth", "a list needs its own secret");
check((await call("AAAAAA", `/api/trade/${id}/accept`, { code: "BBBBBB", pet: theirs })).reason === "auth", "nobody accepts for someone else");
check((await act(id, "CCCCCC", "accept", { pet: theirs })).reason === "gone", "a third trainer cannot accept");
check((await act(id, "AAAAAA", "accept", { pet: theirs })).reason === "gone", "nor the sender");
for (const [other, what] of [[{ speciesId: 129 }, "species"], [{ isShiny: true }, "colour"], [{ level: 29 }, "level"], [{ gender: "female" }, "gender"]]) {
  check((await act(id, "BBBBBB", "accept", { pet: { ...theirs, ...other } })).reason === "invalid", `another ${what} is refused`);
}
let got = await act(id, "BBBBBB", "accept", { pet: theirs });
check(got.status === "accepted" && got.pet.id === mine.id, "accepting brings the offered Pokémon");
got = await act(id, "BBBBBB", "accept", { pet: theirs });
check(got.status === "accepted" && got.pet.id === mine.id, "again after a lost answer");
check((await act(id, "BBBBBB", "accept", { pet: pet(94, { level: 40 }) })).reason === "gone", "a second Pokémon is not taken");
got = await act(id, "AAAAAA", "cancel");
check(got.status === "accepted" && got.pet.id === theirs.id, "too late to cancel: the sender gets the Pokémon");
got = (await list("AAAAAA")).sent;
check(got.length === 1 && got[0].status === "accepted" && got[0].pet.id === theirs.id, "the sender finds it in the list");
check((await act(id, "BBBBBB", "done")).status === "accepted" && (await list("AAAAAA")).sent.length === 1, "only the sender closes it");
await act(id, "AAAAAA", "done");
check((await list("AAAAAA")).sent.length === 0, "then it is gone from the list");
check((await act(id, "BBBBBB", "accept", { pet: theirs })).status === "accepted", "the friend may still ask again");

id = crypto.randomUUID();
check((await act(id, "AAAAAA", "cancel")).status === "cancelled", "a cancel may overtake its offer");
check((await offer(id, "AAAAAA", "BBBBBB", mine, want)).status === "cancelled", "which then stays cancelled");
check((await list("BBBBBB")).received.length === 0, "and is never shown");

id = crypto.randomUUID();
await offer(id, "AAAAAA", "BBBBBB", mine, want);
check((await act(id, "BBBBBB", "decline")).status === "declined", "declining");
check((await act(id, "BBBBBB", "accept", { pet: theirs })).reason === "gone", "no way back after that");
check((await list("AAAAAA")).sent.some((t) => t.id === id && t.status === "declined"), "the sender hears of it");
await act(id, "AAAAAA", "done");

id = crypto.randomUUID();
await offer(id, "AAAAAA", "BBBBBB", mine, want);
await fetch(`${base}/__age?days=8`);
check((await act(id, "BBBBBB", "accept", { pet: theirs })).reason === "gone", "an old offer cannot be accepted");
check((await list("AAAAAA")).sent.some((t) => t.id === id && t.status === "expired"), "and ends by itself");
check((await act(id, "AAAAAA", "cancel")).status === "expired", "cancelling it is harmless");
await act(id, "AAAAAA", "done");

// Pressed at the same moment on both sides: exactly one of the two counts
let accepted = 0;
await Promise.all(Array.from({ length: 60 }, async (_, i) => {
  const [a, b] = [`X${String(i).padStart(5, "0")}`, `Y${String(i).padStart(5, "0")}`];
  await Promise.all([join(a), join(b)]);
  const trade = crypto.randomUUID(), given = pet(64), back = pet(94, { level: 31 });
  await offer(trade, a, b, given, want);
  const cancel = () => act(trade, a, "cancel");
  const requests = [cancel, () => act(trade, b, "accept", { pet: back }), () => act(trade, b, "accept", { pet: pet(94, { level: 50 }) })];
  if (i % 2) requests.reverse();
  // Cancelling takes the server one step more, so now and then it gets a small head start
  const answers = await Promise.all(requests.map(async (send) => {
    if (send !== cancel && i % 2 === 0) await new Promise((done) => setTimeout(done, (i % 6) * 20));
    return send();
  }));
  if (i % 2) answers.reverse();
  const winners = answers.slice(1).filter((r) => r.status === "accepted");
  accepted += winners.length;
  check(winners.length === (answers[0].status === "accepted" ? 1 : 0), "cancel and accept at once agree");
}));
check(accepted > 0 && accepted < 60, `both outcomes were tried (${accepted} of 60 accepted)`);

for (let i = 0; i < 5; i++) await offer(crypto.randomUUID(), "CCCCCC", "BBBBBB", mine, want);
check((await offer(crypto.randomUUID(), "CCCCCC", "BBBBBB", mine, want)).reason === "too_many", "five open offers at most");
check((await offer(crypto.randomUUID(), "AAAAAA", "ZZZZZZ", mine, want)).reason === "no_friend", "an unknown code");
check((await offer(crypto.randomUUID(), "AAAAAA", "AAAAAA", mine, want)).reason === "invalid", "not with oneself");
check((await offer(crypto.randomUUID(), "AAAAAA", "BBBBBB", { ...mine, note: "x".repeat(2000) }, want)).reason === "invalid", "no long texts");
check((await call("AAAAAA", "/api/trade/not-an-id/offer", {})).http === 404, "ids have one shape");
console.log(process.exitCode ? "[FAIL]" : "[PASS]", checks, "checks");
