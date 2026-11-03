"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const handler = require("../status");

test("driftssjekk viser bare om proxyen er konfigurert", async () => {
  process.env.MIDDAGSKOS_ADMIN_KEY = "server-hemmelighet";
  process.env.MIDDAGSKOS_ADMIN_API = "https://x.azurewebsites.net/api/abonnement-admin";
  process.env.MIDDAGSKOS_ADMIN_GITHUB = "webmaxru";
  const context = {};
  await handler(context, {});
  assert.equal(context.res.status, 200);
  assert.equal(context.res.body.konfigurert, true);
  assert.ok(!JSON.stringify(context.res.body).includes("hemmelighet"));
  delete process.env.MIDDAGSKOS_ADMIN_KEY;
  await handler(context, {});
  assert.equal(context.res.body.konfigurert, false);
});

test("ingen administrerte funksjonsruter starter med det reserverte «admin»", () => {
  const fs = require("node:fs");
  const path = require("node:path");
  const rot = path.join(__dirname, "..");
  for (const mappe of fs.readdirSync(rot)) {
    const fil = path.join(rot, mappe, "function.json");
    if (!fs.existsSync(fil)) continue;
    for (const b of JSON.parse(fs.readFileSync(fil, "utf8")).bindings) {
      if (b.route) assert.ok(!/^admin/i.test(b.route), `${mappe}: ${b.route}`);
    }
  }
});
