import assert from "node:assert/strict";
import { createHmac, randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { DatabaseSync } from "node:sqlite";
import { afterEach, beforeEach, test } from "node:test";

// 실제 Workers 계정 대신 같은 SQLite 스키마와 일회용 키로 라우트를 호출해요.
const bindings = "data:text/javascript,export const env = {}";
const { env } = await import(bindings);
const hooks = registerHooks({
  resolve(name, context, next) {
    if (name === "cloudflare:workers") return { url: bindings, shortCircuit: true };
    return next(name, context);
  },
});
const { POST } = await import("../app/api/link/route.ts");
hooks.deregister();

const secret = () => randomBytes(32).toString("hex");
const sdp = "v=0\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\na=sctp-port:5000\r\n";
const answer = sdp.replace("application 9", "application 12345");
const stamp = () => Math.floor(Date.now() / 1000);
let sql;

beforeEach((t) => {
  t.mock.timers.enable({ apis: ["Date"], now: 1800000000000 });
  sql = new DatabaseSync(":memory:");
  sql.exec(readFileSync(new URL("../drizzle/0000_spotty_cargill.sql", import.meta.url), "utf8"));
  env.LOGIN_VERIFIER = secret();
  env.LOGIN_SALT = secret();
  env.DEVICE_TOKEN = secret();
  env.DB = {
    prepare(query) {
      const statement = sql.prepare(query);
      return {
        bind(...values) {
          return {
            first: (name) => statement.get(...values)?.[name] ?? null,
            run: () => statement.run(...values),
          };
        },
      };
    },
    batch(statements) {
      sql.exec("BEGIN");
      try {
        const results = statements.map((s) => s.run());
        sql.exec("COMMIT");
        return results;
      } catch (error) {
        sql.exec("ROLLBACK");
        throw error;
      }
    },
  };
});
afterEach(() => sql.close());

async function call(action, auth, fields = {}, status = 200) {
  const response = await POST(
    new Request("https://example.invalid/api/link", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        ...(auth ? { authorization: "Bearer " + auth } : {}),
      },
      body: JSON.stringify({ action, ...fields }),
    }),
  );
  assert.equal(response.headers.get("cache-control"), "no-store");
  if (status === null) return response.status;
  assert.equal(response.status, status, action);
  return response.json();
}

async function login() {
  const { nonce } = await call("challenge");
  const proof = createHmac("sha256", Buffer.from(env.LOGIN_VERIFIER, "hex")).update(nonce).digest("hex");
  return (await call("login", null, { nonce, proof })).token;
}

function offer({ id }) {
  return { id, sdp, stamp: stamp(), signature: secret() + secret() };
}

async function prepare(helper, stage) {
  const ticket = await call("ssh-issue", helper);
  if (stage === "issued") return ticket;
  await call("ssh-offer", ticket.password, offer(ticket));
  if (stage === "pending") return ticket;
  assert.equal((await call("ssh-claim", env.DEVICE_TOKEN)).id, ticket.id);
  if (stage === "claimed") return ticket;
  await call("ssh-answer", env.DEVICE_TOKEN, { id: ticket.id, sdp: answer });
  return ticket;
}

test("a pairing ticket is single-use, digest-only and separate from camera support", async () => {
  const helper = await login();
  const device = env.DEVICE_TOKEN;
  await call("ssh-issue", null, {}, 401);
  await call("ssh-issue", device, {}, 401);
  const ticket = await call("ssh-issue", helper);
  const { id, password } = ticket;
  assert.match(id, /^[0-9a-f]{32}$/);
  assert.match(password, /^[0-9a-f]{64}$/);
  assert.equal(ticket.ttl, 180);
  assert.ok(!JSON.stringify(sql.prepare("SELECT * FROM mailbox").all()).includes(password));
  const data = offer(ticket);
  const camera = await call("offer", helper, { sdp: "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96" });
  await call("ssh-offer", helper, data, 403);
  await call("ssh-offer", password, data);
  await call("ssh-offer", password, data, 403);
  await call("ssh-answer", device, { id, sdp: answer }, 403);
  await call("ssh-claim", password, {}, 403);
  assert.deepEqual(await call("ssh-poll", password, { id }), { sdp: null });
  assert.equal((await call("claim", device)).id, camera.id);
  assert.deepEqual(await call("ssh-claim", device), data);
  assert.deepEqual(await call("ssh-claim", device), { waiting: true });
  await call("ssh-answer", helper, { id, sdp: answer }, 403);
  await call("ssh-answer", device, { id, sdp: answer });
  await call("ssh-answer", device, { id, sdp: answer }, 403);
  await call("ssh-poll", secret(), { id }, 403);
  assert.deepEqual(await call("ssh-poll", password, { id }), { sdp: answer });
  await call("ssh-poll", password, { id }, 403);
  await call("ssh-offer", password, data, 403);
  await call("answer", device, { id: camera.id, sdp: "v=0" });
  assert.deepEqual(await call("poll", helper, { id: camera.id }), { sdp: "v=0" });
});

test("only one concurrent offer, device claim, answer and poll can succeed", async () => {
  const ticket = await call("ssh-issue", await login());
  const { id, password } = ticket;
  const device = env.DEVICE_TOKEN;
  const twice = (fn) => Promise.all([fn(), fn()]);
  const attempts = async (name, token, fields) => {
    const statuses = await twice(() => call(name, token, fields, null));
    assert.deepEqual(statuses.sort(), [200, 403]);
  };
  await attempts("ssh-offer", password, offer(ticket));
  const claims = await twice(() => call("ssh-claim", device));
  assert.equal(claims.filter((x) => x.id === id).length, 1);
  assert.equal(claims.filter((x) => x.waiting === true).length, 1);
  await attempts("ssh-answer", device, { id, sdp: answer });
  await attempts("ssh-poll", password, { id });
});

test("malformed signatures, timestamps and mixed or multiple media never consume a ticket", async () => {
  const ticket = await call("ssh-issue", await login());
  const data = offer(ticket);
  for (const fields of [
    { stamp: stamp() - 61 },
    { stamp: stamp() + 61 },
    { stamp: String(stamp()) },
    { signature: "A".repeat(128) },
    { signature: "a".repeat(127) },
    { id: [ticket.id] },
    { sdp: sdp + "m=audio 123 UDP/TLS/RTP/SAVPF 0\r\n" },
    { sdp: sdp + "m=video 123 UDP/TLS/RTP/SAVPF 96\r\n" },
    { sdp: sdp + "a=dcmap:1 label=extra\r\n" },
    { sdp: sdp + "a=x:" + "x".repeat(44000) },
    { sdp: sdp + "a=sctp-port:6000\r\n" },
    { sdp: sdp + sdp },
    { sdp: sdp.replace("application 9", "application 0") },
    { sdp: sdp.replace("5000", "65536") },
  ]) {
    await call("ssh-offer", ticket.password, { ...data, ...fields }, 400);
  }
  await call("ssh-offer", ticket.password, data);
  await call("ssh-claim", env.DEVICE_TOKEN);
  await call("ssh-answer", env.DEVICE_TOKEN, { id: ticket.id, sdp: sdp + sdp }, 400);
  await call("ssh-answer", env.DEVICE_TOKEN, { id: ticket.id, sdp: answer });
});

for (const stage of ["issued", "pending", "claimed", "answered"]) {
  test("only the issuing session can cancel a ticket in stage " + stage, async () => {
    const helper = await login();
    const other = await login();
    const ticket = await prepare(helper, stage);
    const { id } = ticket;
    await call("ssh-cancel", other, { id }, 403);
    await call("ssh-cancel", helper, { id });
    await call("ssh-offer", ticket.password, offer(ticket), 403);
    assert.deepEqual(await call("ssh-claim", env.DEVICE_TOKEN), { waiting: true });
    await call("ssh-answer", env.DEVICE_TOKEN, { id, sdp: answer }, 403);
    await call("ssh-poll", ticket.password, { id }, 403);
  });
}

test("logout invalidates all outstanding stages of just that browser session", async () => {
  const helper = await login();
  const other = await login();
  const ready = await prepare(helper, "answered");
  const claimed = await prepare(helper, "claimed");
  const waiting = await prepare(helper, "pending");
  const fresh = await prepare(helper, "issued");
  const retained = await prepare(other, "issued");
  await call("logout", helper);
  await call("ssh-issue", helper, {}, 401);
  await call("ssh-offer", fresh.password, offer(fresh), 403);
  assert.deepEqual(await call("ssh-claim", env.DEVICE_TOKEN), { waiting: true });
  await call("ssh-poll", waiting.password, { id: waiting.id }, 403);
  await call("ssh-answer", env.DEVICE_TOKEN, { id: claimed.id, sdp: answer }, 403);
  await call("ssh-poll", ready.password, { id: ready.id }, 403);
  await call("ssh-offer", retained.password, offer(retained));
});

test("ticket, offer, claim and answer have independent expiration deadlines", async (t) => {
  const helper = await login();
  const issued = await prepare(helper, "issued");
  t.mock.timers.tick(180000);
  await call("ssh-offer", issued.password, offer(issued), 403);
  await prepare(helper, "pending");
  t.mock.timers.tick(60000);
  assert.deepEqual(await call("ssh-claim", env.DEVICE_TOKEN), { waiting: true });
  const claimed = await prepare(helper, "claimed");
  t.mock.timers.tick(45000);
  await call("ssh-answer", env.DEVICE_TOKEN, { id: claimed.id, sdp: answer }, 403);
  const ready = await prepare(helper, "answered");
  t.mock.timers.tick(45000);
  await call("ssh-poll", ready.password, { id: ready.id }, 403);
});

test("a late ticket cannot outlive the helper session", async (t) => {
  const helper = await login();
  t.mock.timers.tick(1799000);
  const ticket = await prepare(helper, "answered");
  assert.equal(ticket.ttl, 1);
  t.mock.timers.tick(1000);
  await call("ssh-poll", ticket.password, { id: ticket.id }, 403);
});

test("issuance is limited to six tickets per device per minute", async (t) => {
  const helper = await login();
  for (let i = 0; i < 6; i++) await call("ssh-issue", helper);
  await call("ssh-issue", await login(), {}, 429);
  t.mock.timers.tick(60000);
  await call("ssh-issue", helper);
});
