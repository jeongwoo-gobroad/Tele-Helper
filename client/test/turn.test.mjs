// Run with Node 24 from client/ using node --test test/turn.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { turnConfig } from "../app/turn.ts";

const udp = "turn:relay.example.org:3478?transport=udp";
const tcp = "turn:relay.example.org:3478?transport=tcp";
const tls = "turns:relay.example.org:5349?transport=tcp";
const auth = { username: "temporary:user", credential: "demo+/=" };

test("uses a single UDP allocation when the file lists multiple transports", () => {
  const urls = ["stun:relay.example.org", tcp, tls, udp];
  const result = turnConfig({ ...auth, urls, ignored: true });
  assert.deepEqual(result, { ...auth, urls: udp });
  assert.equal(urls.length, 4);
  assert.equal(turnConfig({ ...auth, urls: [tcp.toUpperCase(), udp] }).urls, udp);
});

test("accepts a single TURN URI and keeps a TLS-only provider usable", () => {
  for (const urls of [udp, tcp, tls, "turn:relay.example.org"]) {
    assert.deepEqual(turnConfig({ ...auth, urls }), { ...auth, urls });
  }
  assert.equal(turnConfig({ ...auth, urls: [tls, tcp] }).urls, tls);
});

test("rejects absent, malformed and ambiguous relay endpoints", () => {
  for (const urls of [
    undefined,
    [],
    ["stun:relay.example.org"],
    [udp, "turn:another.example.org"],
    "https://relay.example.org",
    "turn:someone@relay.example.org",
    "turn:relay.example.org:0",
    "turn:relay.example.org:65536",
    "turn:relay.example.org#fragment",
    "turn:relay.example.org\n",
    "turns:relay.example.org?transport=udp",
    "turn:relay.local",
    "turn:relay.localhost",
    "turn:relay..example.org",
    "turn:relay.-example.org",
    "turn:relay-.example.org",
    "turn:" + "a".repeat(64) + ".org",
    "turn:relay.internal",
    "turn:127.0.0.1",
    "turn:[::1]",
  ]) {
    assert.throws(() => turnConfig({ ...auth, urls }), /TURN/);
  }
});

test("rejects invalid authentication without echoing its values", () => {
  for (const input of [null, 5, "x", {}, { urls: udp }]) {
    assert.throws(() => turnConfig(input), /TURN/);
  }
  for (const field of ["username", "credential"]) {
    for (const value of [null, [], 2, "", "a b", "bad\x00data", "x".repeat(1025)]) {
      assert.throws(
        () => turnConfig({ ...auth, urls: udp, [field]: value }),
        (error) => error.message.includes("TURN") && !error.message.includes("bad"),
      );
    }
  }
});
