"use strict";
const { test, afterEach } = require("node:test");
const assert = require("node:assert/strict");
const handler = require("../abonnement");
const originalFetch = global.fetch;
afterEach(() => {
  global.fetch = originalFetch;
  for (const navn of ["MIDDAGSKOS_ADMIN_GITHUB", "MIDDAGSKOS_ADMIN_API", "MIDDAGSKOS_ADMIN_KEY"]) delete process.env[navn];
});
const principal = (extra = {}) => Buffer.from(JSON.stringify({
  identityProvider: "github", userId: "swa-id", userDetails: "webmaxru",
  userRoles: ["anonymous", "authenticated"], ...extra
})).toString("base64");
async function kall(header, query = {}) {
  const context = { log: { error() {} } };
  await handler(context, { headers: { "x-ms-client-principal": header }, query });
  return context.res;
}
function config() {
  process.env.MIDDAGSKOS_ADMIN_GITHUB = "webmaxru";
  process.env.MIDDAGSKOS_ADMIN_API = "https://middagskos-prod-api-uhu77n.azurewebsites.net/api/abonnement-admin";
  process.env.MIDDAGSKOS_ADMIN_KEY = "server-hemmelighet";
}
test("avviser manglende eller ugyldig identitet uten backendkall", async () => {
  config(); global.fetch = () => assert.fail("Uautorisert backendkall");
  assert.equal((await kall("")).status, 401);
  assert.equal((await kall("ikke-json")).status, 401);
});
test("avviser andre brukere, tilbydere og manglende rolle", async () => {
  config(); global.fetch = () => assert.fail("Uautorisert backendkall");
  for (const extra of [{ userDetails: "annen" }, { identityProvider: "aad" },
    { userRoles: ["anonymous"] }, { userId: "" }, { userDetails: null }]) {
    assert.equal((await kall(principal(extra))).status, 403);
  }
});
test("nekter tilgang når administrator eller serveroppsett mangler", async () => {
  assert.equal((await kall(principal())).status, 503);
  process.env.MIDDAGSKOS_ADMIN_GITHUB = "webmaxru";
  assert.equal((await kall(principal())).status, 503);
});
test("sender bare godkjente søkefelt og servernøkkel for eier", async () => {
  config();
  global.fetch = async (url, options) => {
    assert.equal(url.origin, "https://middagskos-prod-api-uhu77n.azurewebsites.net");
    assert.equal(url.searchParams.get("sok"), "a+b@example.com");
    assert.equal(url.searchParams.get("side"), "2");
    assert.equal(url.searchParams.has("code"), false);
    assert.equal(options.headers["x-functions-key"], "server-hemmelighet");
    assert.equal(options.redirect, "error");
    return { ok: true, json: async () => ({ antall: 1 }) };
  };
  const res = await kall(principal({ userDetails: "WEBMAXRU" }), { sok: "a+b@example.com", side: "2", code: "klient" });
  assert.equal(res.status, 200);
  assert.equal(res.headers["Cache-Control"], "no-store");
  assert.deepEqual(res.body, { antall: 1 });
  assert.ok(!JSON.stringify(res).includes("server-hemmelighet"));
});
test("viser ikke backendfeil eller nøkler til klienten", async () => {
  config();
  global.fetch = async () => ({ ok: false, status: 500, json: () => assert.fail("Skal ikke lese feilinnhold") });
  assert.equal((await kall(principal())).status, 503);
  global.fetch = async () => { throw new Error("server-hemmelighet"); };
  const res = await kall(principal());
  assert.equal(res.status, 503);
  assert.ok(!JSON.stringify(res).includes("server-hemmelighet"));
});
test("avviser omdirigert eller uventet backendadresse", async () => {
  config(); process.env.MIDDAGSKOS_ADMIN_API = "https://example.org/api/abonnement-admin";
  global.fetch = () => assert.fail("Ugyldig backend");
  assert.equal((await kall(principal())).status, 503);
});
