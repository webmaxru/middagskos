"use strict";

// SWA setter identitetshodet; den administrerte API-en kan ikke nås utenom SWA.
module.exports = async function (context, req) {
  const svar = (status, body) => {
    context.res = { status, headers: { "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" }, body };
  };
  let bruker;
  try {
    bruker = JSON.parse(Buffer.from(req.headers["x-ms-client-principal"] || "", "base64").toString("utf8"));
  } catch {
    return svar(401, { feil: "Logg inn med GitHub for å fortsette." });
  }
  const admin = process.env.MIDDAGSKOS_ADMIN_GITHUB;
  if (!admin) return svar(503, { feil: "Administratortilgangen er ikke konfigurert." });
  if (!bruker || bruker.identityProvider !== "github" || !bruker.userId ||
      !Array.isArray(bruker.userRoles) || !bruker.userRoles.includes("authenticated") ||
      typeof bruker.userDetails !== "string" ||
      bruker.userDetails.toLowerCase() !== admin.toLowerCase()) {
    return svar(403, { feil: "GitHub-kontoen din har ikke administratortilgang." });
  }
  const endpoint = process.env.MIDDAGSKOS_ADMIN_API;
  const key = process.env.MIDDAGSKOS_ADMIN_KEY;
  if (!key || !/^https:\/\/[a-z0-9-]+\.azurewebsites\.net\/api\/abonnement-admin$/.test(endpoint || "")) {
    return svar(503, { feil: "Abonnementsoversikten er ikke konfigurert." });
  }
  const url = new URL(endpoint);
  for (const navn of ["sok", "status", "side"]) {
    if (typeof req.query?.[navn] === "string") url.searchParams.set(navn, req.query[navn]);
  }
  try {
    const response = await fetch(url, { headers: { "x-functions-key": key },
      signal: AbortSignal.timeout(40000), redirect: "error" });
    if (!response.ok) {
      return svar(response.status === 400 ? 400 : 503,
        { feil: response.status === 400 ? "Ugyldig søk eller sidenummer." : "Kunne ikke hente abonnementer. Prøv igjen senere." });
    }
    return svar(200, await response.json());
  } catch {
    context.log.error("Abonnementsoversikten svarte ikke; personopplysninger logges ikke.");
    return svar(503, { feil: "Kunne ikke kontakte abonnementstjenesten. Prøv igjen senere." });
  }
};
