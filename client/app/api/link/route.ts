import { env } from "cloudflare:workers";

const encode = new TextEncoder();
const random = () => crypto.randomUUID().replaceAll("-", "");
const bytes = (hex: string) => Uint8Array.from(hex.match(/../g) || [], (x) => parseInt(x, 16));
const tokenPattern = /^[0-9a-f]{64}$/;
const idPattern = /^[0-9a-f]{32}$/;

function result(data: object = {}, status = 200) {
  return Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
}

async function same(a: string, b: string) {
  if (!tokenPattern.test(a) || !tokenPattern.test(b)) return false;
  const key = await crypto.subtle.importKey("raw", bytes(b), { name: "HMAC", hash: "SHA-256" }, false, [
    "sign",
    "verify",
  ]);
  const message = encode.encode("device");
  const k = await crypto.subtle.importKey("raw", bytes(a), { name: "HMAC", hash: "SHA-256" }, false, [
    "sign",
  ]);
  return crypto.subtle.verify("HMAC", key, await crypto.subtle.sign("HMAC", k, message), message);
}

export async function POST(req: Request) {
  const db = env.DB;
  if (!db || !env.LOGIN_VERIFIER || !env.LOGIN_SALT || !env.DEVICE_TOKEN) return result({}, 503);
  if (!req.headers.get("content-type")?.startsWith("application/json")) return result({}, 415);
  if (Number(req.headers.get("content-length")) > 48000) return result({}, 413);
  const raw = await req.text();
  if (raw.length > 48000) return result({}, 413);
  let body;
  try {
    body = JSON.parse(raw);
  } catch {
    return result({}, 400);
  }
  if (!body || typeof body.action !== "string") return result({}, 400);
  const { action, id, sdp } = body;
  const now = Math.floor(Date.now() / 1000);
  const auth = req.headers.get("authorization")?.replace(/^Bearer /, "") || "";
  const read = (key: string) =>
    db
      .prepare("SELECT value FROM mailbox WHERE key=? AND expires>?")
      .bind(key, now)
      .first<string>("value");
  const take = (key: string) =>
    db
      .prepare("DELETE FROM mailbox WHERE key=? AND expires>? RETURNING value")
      .bind(key, now)
      .first<string>("value");
  const put = (key: string, value: string, ttl: number) =>
    db
      .prepare("INSERT OR REPLACE INTO mailbox (key,value,expires) VALUES (?,?,?)")
      .bind(key, value, now + ttl)
      .run();

  if (action === "challenge" || action === "login") {
    await db.prepare("DELETE FROM mailbox WHERE expires<=?").bind(now).run();
    const limit = action === "login" ? 10 : 20;
    const bucket =
      action + ":" + Math.floor(now / 60) + ":" + (req.headers.get("cf-connecting-ip") || "local");
    const n = await db
      .prepare(
        "INSERT INTO mailbox (key,value,expires) VALUES (?,'1',?) ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1 RETURNING value",
      )
      .bind(bucket, now + 65)
      .first<string>("value");
    if (Number(n) > limit) return result({}, 429);
    if (action === "challenge") {
      const nonce = random();
      await put("nonce:" + nonce, "pending", 60);
      return result({ nonce, salt: env.LOGIN_SALT });
    }
    if (
      !idPattern.test(body.nonce) ||
      !tokenPattern.test(body.proof) ||
      !(await take("nonce:" + body.nonce))
    )
      return result({}, 401);
    const key = await crypto.subtle.importKey(
      "raw",
      bytes(env.LOGIN_VERIFIER),
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["verify"],
    );
    if (!(await crypto.subtle.verify("HMAC", key, bytes(body.proof), encode.encode(body.nonce))))
      return result({}, 401);
    const token = random() + random();
    await put("helper:" + token, random(), 1800);
    return result({ token });
  }

  if (action === "claim" || action === "answer") {
    if (!(await same(auth, env.DEVICE_TOKEN))) return result({}, 403);
    if (action === "claim") {
      const offer = await take("offer");
      if (!offer) return result({ waiting: true });
      const parsed = JSON.parse(offer);
      await put("claimed:" + parsed.id, "1", 35);
      return result(parsed);
    }
    if (
      !idPattern.test(id) ||
      typeof sdp !== "string" ||
      !sdp.startsWith("v=0") ||
      !(await take("claimed:" + id))
    )
      return result({}, 400);
    await put("answer:" + id, sdp, 35);
    return result({ ok: true });
  }

  const session = tokenPattern.test(auth) && (await read("helper:" + auth));
  if (!session) return result({}, 401);
  if (action === "logout") {
    await take("helper:" + auth);
    return result({ ok: true });
  }
  if (action === "offer") {
    if (typeof sdp !== "string" || !sdp.startsWith("v=0")) return result({}, 400);
    const key = random();
    await put("owner:" + key, session, 85);
    await put("offer", JSON.stringify({ id: key, sdp }), 45);
    return result({ id: key });
  }
  if (!idPattern.test(id) || (await read("owner:" + id)) !== session) return result({}, 403);
  if (action === "cancel") {
    await db.batch([
      db.prepare("DELETE FROM mailbox WHERE key='offer' AND json_extract(value,'$.id')=?").bind(id),
      db
        .prepare("DELETE FROM mailbox WHERE key IN (?,?,?)")
        .bind("owner:" + id, "claimed:" + id, "answer:" + id),
    ]);
    return result({ ok: true });
  }
  if (action === "poll") {
    const answer = await take("answer:" + id);
    if (answer) await take("owner:" + id);
    return result({ sdp: answer });
  }
  return result({}, 400);
}
