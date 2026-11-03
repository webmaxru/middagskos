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
