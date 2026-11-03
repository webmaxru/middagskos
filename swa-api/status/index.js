"use strict";

// Driftssjekk uten innlogging: viser bare om proxyen kjører og er konfigurert, aldri verdier eller data.
module.exports = async function (context) {
  context.res = {
    status: 200,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
    body: {
      status: "ok",
      node: process.versions.node.split(".")[0],
      fetch: typeof fetch === "function",
      konfigurert: Boolean(process.env.MIDDAGSKOS_ADMIN_API && process.env.MIDDAGSKOS_ADMIN_KEY &&
        process.env.MIDDAGSKOS_ADMIN_GITHUB)
    }
  };
};
