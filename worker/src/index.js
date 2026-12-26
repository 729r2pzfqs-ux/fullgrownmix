/* Owner submissions for fullgrownmix.com.

   POST /api/dogs        add a dog (waits for approval)
   POST /api/delete      delete a dog with its private key
   GET  /api/dogs.json   approved dogs, read by the nightly site build
   GET  /photo/<id>.jpg  photo of an approved dog
   /admin                approval page, password in the ADMIN_PASSWORD secret

   Secrets: ADMIN_PASSWORD, TURNSTILE_SECRET, SALT. */

const MIXES = [
  "cavapoo", "bernedoodle", "maltipoo", "cockapoo", "mini-goldendoodle",
  "aussiedoodle", "pomsky", "chiweenie", "sheepadoodle", "german-shepherd-husky-mix",
  "goldendoodle", "labradoodle", "morkie", "shorkie", "shih-poo",
  "yorkipoo", "pomchi", "schnoodle", "puggle", "cavachon",
  "shichon", "whoodle", "pomapoo", "havapoo", "german-shepherd-lab-mix"];
const GENERATIONS = ["", "F1", "F1B", "F1BB", "F2", "F2B", "Multigen"];
const MAX_PHOTO = 3 * 1024 * 1024;
const MAX_WEIGHTS = 20;
const PER_DAY = 5;

class Bad extends Error {
  constructor(message, status = 400) { super(message); this.status = status; }
}

const today = () => new Date().toISOString().slice(0, 10);
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
const sha = async (s) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
const random = (n) => hex(crypto.getRandomValues(new Uint8Array(n)));
const escapeHtml = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/* Compares hashes, so the time taken says nothing about the secret. */
async function same(a, b) {
  const [x, y] = await Promise.all([sha(a), sha(b)]);
  let d = 0;
  for (let i = 0; i < x.length; i++) d |= x.charCodeAt(i) ^ y.charCodeAt(i);
  return d === 0;
}

/* Copies a JPEG without its metadata segments (EXIF with location, XMP,
   comments). Throws if the file is not a well-formed JPEG. */
export function cleanJpeg(bytes) {
  const fail = () => { throw new Bad("The photo is not a JPEG image."); };
  if (bytes.length < 4 || bytes[0] !== 0xff || bytes[1] !== 0xd8) fail();
  const parts = [bytes.subarray(0, 2)];
  let i = 2;
  for (;;) {
    if (i + 4 > bytes.length || bytes[i] !== 0xff) fail();
    const marker = bytes[i + 1], len = (bytes[i + 2] << 8) | bytes[i + 3];
    if (len < 2 || i + 2 + len > bytes.length) fail();
    if (marker === 0xda) { parts.push(bytes.subarray(i)); break; }
    const metadata = (marker >= 0xe1 && marker <= 0xef && marker !== 0xee) || marker === 0xfe;
    if (!metadata) parts.push(bytes.subarray(i, i + 2 + len));
    i += 2 + len;
  }
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}

function readWeights(raw) {
  let list;
  try { list = JSON.parse(raw); } catch { throw new Bad("The weights could not be read."); }
  if (!Array.isArray(list) || !list.length) throw new Bad("Add at least one weight.");
  if (list.length > MAX_WEIGHTS) throw new Bad(`Add at most ${MAX_WEIGHTS} weights.`);
  return list.map((w) => {
    const weeks = Number(w && w.weeks), lb = Number(w && w.lb);
    if (!(weeks >= 3 && weeks <= 1040)) throw new Bad("Ages must be between 3 weeks and 20 years.");
    if (!(lb >= 0.5 && lb <= 250)) throw new Bad("Weights must be between 0.5 and 250 pounds.");
    return { weeks: Math.round(weeks * 10) / 10, lb: Math.round(lb * 100) / 100 };
  }).sort((a, b) => a.weeks - b.weeks);
}

async function human(env, token, ip) {
  if (!token) throw new Bad("Please complete the check that you are a person.", 403);
  const r = await fetch(env.TURNSTILE_URL || "https://challenges.cloudflare.com/turnstile/v0/siteverify", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ secret: env.TURNSTILE_SECRET, response: token, remoteip: ip }),
  });
  const j = await r.json();
  if (!j.success) throw new Bad("The check that you are a person failed. Reload the page and try again.", 403);
}

async function limit(env, ip) {
  const who = await sha(`${env.SALT}|${today()}|${ip}`);
  const row = await env.DB.prepare(
    "INSERT INTO hits (who, day, n) VALUES (?, ?, 1) ON CONFLICT (who, day) DO UPDATE SET n = n + 1 RETURNING n")
    .bind(who, today()).first();
  if (row.n > PER_DAY) throw new Bad("That is enough dogs for one day. Please come back tomorrow.", 429);
}

async function addDog(req, env) {
  if (Number(req.headers.get("content-length") || 0) > MAX_PHOTO + 100000) throw new Bad("The photo is too large.", 413);
  const ip = req.headers.get("cf-connecting-ip") || "";
  const f = await req.formData();
  const text = (k) => { const v = f.get(k); return typeof v === "string" ? v.trim() : ""; };
  const dog = { mix: text("mix"), generation: text("generation"), sex: text("sex"), name: text("name") };
  if (!MIXES.includes(dog.mix)) throw new Bad("Choose a mix from the list.");
  if (!GENERATIONS.includes(dog.generation)) throw new Bad("Choose a generation from the list.");
  if (!["f", "m"].includes(dog.sex)) throw new Bad("Choose the sex of the dog.");
  if (dog.name.length > 30 || !/^[\p{L}\p{M}\p{N} .'’-]*$/u.test(dog.name)) {
    throw new Bad("Use at most 30 letters in the name.");
  }
  if (text("consent") !== "yes") throw new Bad("Please confirm that the dog is yours and may be published.");
  const weights = readWeights(text("weights"));
  let photo = null;
  const file = f.get("photo");
  if (file && typeof file !== "string" && file.size) {
    if (file.size > MAX_PHOTO) throw new Bad("The photo is too large.", 413);
    photo = cleanJpeg(new Uint8Array(await file.arrayBuffer()));
  }
  await human(env, text("cf-turnstile-response"), ip);
  await limit(env, ip);

  const id = random(8), key = random(16);
  if (photo) await env.PHOTOS.put(`${id}.jpg`, photo);
  await env.DB.batch([
    env.DB.prepare("INSERT INTO dogs (id, key_hash, mix, generation, sex, name, photo, created) VALUES (?,?,?,?,?,?,?,?)")
      .bind(id, await sha(key), dog.mix, dog.generation, dog.sex, dog.name, photo ? 1 : 0, today()),
    ...weights.map((w) => env.DB.prepare("INSERT INTO weights (dog_id, weeks, lb) VALUES (?,?,?)").bind(id, w.weeks, w.lb)),
  ]);
  return { id, key };
}

async function removeDog(env, id) {
  await env.PHOTOS.delete(`${id}.jpg`);
  await env.DB.batch([
    env.DB.prepare("DELETE FROM weights WHERE dog_id = ?").bind(id),
    env.DB.prepare("DELETE FROM dogs WHERE id = ?").bind(id),
  ]);
}

async function deleteOwn(req, env) {
  const { id, key } = await req.json().catch(() => ({}));
  const row = typeof id === "string" && typeof key === "string"
    && await env.DB.prepare("SELECT key_hash FROM dogs WHERE id = ?").bind(id).first();
  if (!row || row.key_hash !== await sha(key)) throw new Bad("No dog matches this link. It may already be deleted.", 404);
  await removeDog(env, id);
  return { deleted: true };
}

async function dogs(env, status) {
  const [d, w] = await env.DB.batch([
    env.DB.prepare("SELECT id, mix, generation, sex, name, photo, created FROM dogs WHERE status = ? ORDER BY created DESC, id").bind(status),
    env.DB.prepare("SELECT dog_id, weeks, lb FROM weights JOIN dogs ON dogs.id = dog_id WHERE status = ? ORDER BY weeks").bind(status),
  ]);
  const by = {};
  for (const r of w.results) (by[r.dog_id] ||= []).push({ weeks: r.weeks, lb: r.lb });
  return d.results.map((r) => ({ ...r, weights: by[r.id] || [] }));
}

async function photo(env, id, status) {
  const row = await env.DB.prepare("SELECT status FROM dogs WHERE id = ? AND photo = 1").bind(id).first();
  const obj = row && (!status || row.status === status) && await env.PHOTOS.get(`${id}.jpg`, "stream");
  if (!obj) return new Response("Not found", { status: 404 });
  return new Response(obj, { headers: {
    "content-type": "image/jpeg", "x-content-type-options": "nosniff",
    "cache-control": status ? "public, max-age=3600" : "private, no-store" } });
}

async function admin(req, env, url) {
  const [, pass] = (() => {
    try { return atob((req.headers.get("authorization") || "").replace(/^Basic /, "")).split(/:(.*)/s); } catch { return []; }
  })();
  if (!env.ADMIN_PASSWORD || !pass || !await same(pass, env.ADMIN_PASSWORD)) {
    return new Response("Sign in", { status: 401, headers: { "www-authenticate": 'Basic realm="fullgrownmix"' } });
  }
  const pic = url.pathname.match(/^\/admin\/photo\/([0-9a-f]{16})$/);
  if (pic) return photo(env, pic[1], "");
  if (req.method === "POST") {
    if (req.headers.get("origin") !== url.origin) return new Response("Wrong origin", { status: 403 });
    const f = await req.formData(), id = String(f.get("id"));
    if (f.get("do") === "approve") await env.DB.prepare("UPDATE dogs SET status = 'approved' WHERE id = ?").bind(id).run();
    if (f.get("do") === "delete") await removeDog(env, id);
    return Response.redirect(`${url.origin}/admin`, 303);
  }
  const card = (d, pending) => `<article>${d.photo ? `<img src="/admin/photo/${d.id}" alt="">` : "<p>No photo</p>"}
<h3>${escapeHtml(d.name || "No name")} <small>${escapeHtml(d.mix)} ${escapeHtml(d.generation)} ${d.sex === "f" ? "female" : "male"}, ${d.created}</small></h3>
<p>${d.weights.map((w) => `${w.weeks < 30 ? `${w.weeks} wk` : `${(w.weeks / 4.345).toFixed(0)} mo`}: <b>${w.lb} lb</b>`).join("<br>")}</p>
<form method="post" action="/admin"><input type="hidden" name="id" value="${d.id}">
${pending ? '<button name="do" value="approve">Approve</button> ' : ""}<button name="do" value="delete">Delete</button></form></article>`;
  const [wait, live] = [await dogs(env, "pending"), await dogs(env, "approved")];
  return new Response(`<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="robots" content="noindex">
<title>Dogs waiting: ${wait.length}</title><style>body{font:16px/1.5 system-ui;margin:20px;max-width:1100px}section{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:16px}
article{border:1px solid #ccd;border-radius:10px;padding:12px}img{width:100%;border-radius:6px}h3{margin:8px 0}small{font-weight:400;color:#556}button{font:inherit;padding:8px 14px}</style>
<h1>Waiting for approval (${wait.length})</h1><section>${wait.map((d) => card(d, true)).join("") || "<p>Nothing is waiting.</p>"}</section>
<h1>On the site (${live.length})</h1><section>${live.map((d) => card(d, false)).join("")}</section>`, {
    headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-frame-options": "DENY",
      "content-security-policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'" } });
}

async function route(req, env) {
  const url = new URL(req.url), at = `${req.method} ${url.pathname}`;
  if (url.pathname === "/admin" || url.pathname.startsWith("/admin/")) return admin(req, env, url);
  const pic = at.match(/^GET \/photo\/([0-9a-f]{16})\.jpg$/);
  if (pic) return photo(env, pic[1], "approved");

  const cors = { "access-control-allow-origin": env.SITE, vary: "origin" };
  if (req.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: { ...cors, "access-control-allow-methods": "POST", "access-control-allow-headers": "content-type" } });
  }
  try {
    if (at === "POST /api/dogs") return Response.json(await addDog(req, env), { status: 201, headers: cors });
    if (at === "POST /api/delete") return Response.json(await deleteOwn(req, env), { headers: cors });
    if (at === "GET /api/dogs.json") {
      return Response.json((await dogs(env, "approved")).map(({ created, photo: has, ...d }) =>
        ({ ...d, photo: has ? `${env.API || url.origin}/photo/${d.id}.jpg` : "" })));
    }
    throw new Bad("Not found", 404);
  } catch (e) {
    if (!(e instanceof Bad)) console.error(e);
    const known = e instanceof Bad;
    return Response.json({ error: known ? e.message : "Something went wrong. Please try again later." },
      { status: known ? e.status : 500, headers: cors });
  }
}

export default {
  fetch: route,
  async scheduled(_event, env) {
    await env.DB.prepare("DELETE FROM hits WHERE day < ?").bind(today()).run();
  },
};
