import { env } from "cloudflare:workers";

const encode = new TextEncoder();
const random = () => crypto.randomUUID().replaceAll("-", "");
const bytes = (hex: string) => Uint8Array.from(hex.match(/../g) || [], (x) => parseInt(x, 16));
const hex = (data: Uint8Array) => Array.from(data, (x) => x.toString(16).padStart(2, "0")).join("");
const tokenPattern = /^[0-9a-f]{64}$/;
const idPattern = /^[0-9a-f]{32}$/;

async function ticketDigest(password: string) {
  return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", encode.encode(password))));
}

// SDP는 SCTP 연결 하나만 허용해요. 실제 채널 수와 소유자 서명은 기기에서 확인해요.
function dataOnly(sdp: unknown): sdp is string {
  if (typeof sdp !== "string" || sdp.length > 44000 || !/^v=0\r?\n/.test(sdp)) return false;
  const lines = sdp.trimEnd().split(/\r?\n/);
  if (lines.some((line) => !/^[a-z]=[\x20-\x7e]*$/.test(line) || /^a=dc(map|sa):/i.test(line)))
    return false;
  const media = lines.filter((line) => line.startsWith("m="));
  const ports = lines.filter((line) => line.startsWith("a=sctp-port:"));
  if (media.length !== 1 || ports.length !== 1) return false;
  const transport = /^m=application ([1-9]\d{0,4}) UDP\/DTLS\/SCTP webrtc-datachannel$/.exec(media[0]);
  const port = /^a=sctp-port:([1-9]\d{0,4})$/.exec(ports[0]);
  return !!transport && !!port && Number(transport[1]) <= 65535 && Number(port[1]) <= 65535;
}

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
  const authorization = req.headers.get("authorization") || "";
  const auth = authorization.replace(/^Bearer /, "");
  if (action.startsWith("ssh-") && !/^Bearer [0-9a-f]{64}$/.test(authorization)) return result({}, 401);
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

  const count = (bucket: string) =>
    db
      .prepare(
        "INSERT INTO mailbox (key,value,expires) VALUES (?,'1',?) ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1 RETURNING value",
      )
      .bind(bucket, now + 65)
      .first<string>("value");

  if (action === "challenge" || action === "login") {
    await db.prepare("DELETE FROM mailbox WHERE expires<=?").bind(now).run();
    const limit = action === "login" ? 10 : 20;
    const bucket =
      action + ":" + Math.floor(now / 60) + ":" + (req.headers.get("cf-connecting-ip") || "local");
    const n = await count(bucket);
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

  // 한 번 발급한 연결 정보는 한 행에서만 관리하고, 단계와 기한을 같은 SQL에서 확인해요.
  if (action === "ssh-claim" || action === "ssh-answer") {
    if (!(await same(auth, env.DEVICE_TOKEN))) return result({}, 403);
    if (action === "ssh-claim") {
      const offer = await db
        .prepare(
          `UPDATE mailbox SET value=json_set(value,'$.stage','claimed'),
             expires=min(?,json_extract(value,'$.limit'))
           WHERE key=(SELECT key FROM mailbox WHERE key GLOB 'ssh:*' AND expires>?
             AND json_extract(value,'$.stage')='pending' ORDER BY expires,key LIMIT 1)
           RETURNING json_extract(value,'$.offer') AS offer`,
        )
        .bind(now + 45, now)
        .first<string>("offer");
      return result(offer ? JSON.parse(offer) : { waiting: true });
    }
    if (typeof id !== "string" || !idPattern.test(id) || !dataOnly(sdp)) return result({}, 400);
    const answered = await db
      .prepare(
        `UPDATE mailbox SET value=json_set(json_remove(value,'$.offer'),'$.stage','answered','$.sdp',?),
           expires=min(?,json_extract(value,'$.limit'))
         WHERE key GLOB ? AND expires>? AND json_extract(value,'$.stage')='claimed' RETURNING key`,
      )
      .bind(sdp, now + 45, "ssh:*:" + id, now)
      .first<string>("key");
    return answered ? result({ ok: true }) : result({}, 403);
  }

  if (action === "ssh-offer" || action === "ssh-poll") {
    if (typeof id !== "string" || !idPattern.test(id)) return result({}, 400);
    const key = "ssh:*:" + id;
    const digest = await ticketDigest(auth);
    if (action === "ssh-offer") {
      const { stamp, signature } = body;
      if (
        !dataOnly(sdp) ||
        !Number.isSafeInteger(stamp) ||
        Math.abs(stamp - now) > 60 ||
        typeof signature !== "string" ||
        !/^[0-9a-f]{128}$/.test(signature)
      )
        return result({}, 400);
      const accepted = await db
        .prepare(
          `UPDATE mailbox SET value=json_set(value,'$.stage','pending','$.offer',json(?)),
             expires=min(?,json_extract(value,'$.limit'))
           WHERE key GLOB ? AND expires>? AND json_extract(value,'$.digest')=?
             AND json_extract(value,'$.stage')='issued' RETURNING key`,
        )
        .bind(JSON.stringify({ id, sdp, stamp, signature }), now + 60, key, now, digest)
        .first<string>("key");
      return accepted ? result({ ok: true }) : result({}, 403);
    }
    const answer = await db
      .prepare(
        `DELETE FROM mailbox WHERE key GLOB ? AND expires>? AND json_extract(value,'$.digest')=?
           AND json_extract(value,'$.stage')='answered' RETURNING json_extract(value,'$.sdp') AS sdp`,
      )
      .bind(key, now, digest)
      .first<string>("sdp");
    if (answer) return result({ sdp: answer });
    // 삭제 시도 직후 도착한 응답은 다음 조회에서 한 번만 가져가요.
    const pending = await db
      .prepare(
        `SELECT key FROM mailbox WHERE key GLOB ? AND expires>? AND json_extract(value,'$.digest')=?
           AND json_extract(value,'$.stage') IN ('pending','claimed','answered')`,
      )
      .bind(key, now, digest)
      .first<string>("key");
    return pending ? result({ sdp: null }) : result({}, 403);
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
    await db.batch([
      db.prepare("DELETE FROM mailbox WHERE key=?").bind("helper:" + auth),
      db.prepare("DELETE FROM mailbox WHERE key GLOB ?").bind("ssh:" + session + ":*"),
    ]);
    return result({ ok: true });
  }
  if (action === "ssh-issue") {
    if (Number(await count("ssh-issue:" + Math.floor(now / 60))) > 6) return result({}, 429);
    const ticket = random();
    const password = hex(crypto.getRandomValues(new Uint8Array(32)));
    const created = await db
      .prepare(
        `INSERT INTO mailbox (key,value,expires)
         SELECT ?,json_object('stage','issued','digest',?,'limit',expires),min(?,expires)
         FROM mailbox WHERE key=? AND value=? AND expires>? RETURNING expires`,
      )
      .bind(
        "ssh:" + session + ":" + ticket,
        await ticketDigest(password),
        now + 180,
        "helper:" + auth,
        session,
        now,
      )
      .first<number>("expires");
    return created ? result({ id: ticket, password, ttl: created - now }) : result({}, 401);
  }
  if (action === "ssh-cancel") {
    if (typeof id !== "string" || !idPattern.test(id)) return result({}, 400);
    const cancelled = await take("ssh:" + session + ":" + id);
    return cancelled ? result({ ok: true }) : result({}, 403);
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
