// @ts-nocheck
// Raised · the directory API, a Supabase Edge Function: startups raising now and investors looking for startups.
// GET  .../functions/v1/raised-startups            -> public listings: {startups, investors}
// POST .../functions/v1/raised-startups {op: ...}   -> create | get | update | delete | report | admin
//      with kind: 'investor' the operation applies to an investor profile; without it, to a startup listing.
//      with kind: 'request': send | mine | inbox | decide. A startup asks an investor for contact; the investor accepts or declines.
//      An investor's contact details are never in the public listing: a startup receives them only once its request is accepted.
// Bodies are text/plain JSON so browsers make a simple request (no preflight).
// Data lives in its own schema, raised, which the project's public API does not expose; only this function reads or writes it.
import postgres from 'npm:postgres@3.4.5';
import { createHash, randomBytes, timingSafeEqual } from 'node:crypto';
import { Buffer } from 'node:buffer';

const sql = postgres(Deno.env.get('SUPABASE_DB_URL'), { prepare: false, max: 2, idle_timeout: 20, connect_timeout: 10 });
const SECTORS = ['AI & data', 'B2B software', 'Fintech', 'Health & medtech', 'Biotech & pharma', 'Energy & climate', 'Mobility & logistics',
  'Defence & security', 'Cybersecurity', 'Space', 'Quantum & semiconductors', 'Robotics & hardware', 'Agrifood', 'Proptech & construction',
  'Consumer & commerce', 'Edtech & HR', 'Legal & govtech', 'Industrial & materials', 'Other'];
const STAGES = ['Pre-seed', 'Seed', 'Series A', 'Series B', 'Series C+', 'Bridge'];
// every country, as named in pipeline/world.json (English names)
const COUNTRIES = [
  "Afghanistan", "Åland Islands", "Albania", "Algeria", "American Samoa", "Andorra", "Angola", "Anguilla", "Antigua and Barbuda", "Argentina",
  "Armenia", "Aruba", "Australia", "Austria", "Azerbaijan", "Bahamas", "Bahrain", "Bangladesh", "Barbados", "Belarus", "Belgium", "Belize", "Benin",
  "Bermuda", "Bhutan", "Bolivia", "Bosnia and Herzegovina", "Botswana", "Brazil", "British Virgin Islands", "Brunei", "Bulgaria", "Burkina Faso",
  "Burundi", "Cambodia", "Cameroon", "Canada", "Cape Verde", "Caribbean Netherlands", "Cayman Islands", "Central African Republic", "Chad", "Chile",
  "China", "Colombia", "Comoros", "Cook Islands", "Costa Rica", "Côte d'Ivoire", "Croatia", "Cuba", "Curaçao", "Cyprus", "Czechia", "Denmark",
  "Djibouti", "Dominica", "Dominican Republic", "DR Congo", "Ecuador", "Egypt", "El Salvador", "Equatorial Guinea", "Eritrea", "Estonia", "Eswatini",
  "Ethiopia", "Falkland Islands", "Faroe Islands", "Fiji", "Finland", "France", "French Guiana", "French Polynesia", "Gabon", "Gambia", "Georgia",
  "Germany", "Ghana", "Gibraltar", "Greece", "Greenland", "Grenada", "Guadeloupe", "Guam", "Guatemala", "Guernsey", "Guinea", "Guinea-Bissau",
  "Guyana", "Haiti", "Honduras", "Hong Kong", "Hungary", "Iceland", "India", "Indonesia", "Iran", "Iraq", "Ireland", "Isle of Man", "Israel", "Italy",
  "Jamaica", "Japan", "Jersey", "Jordan", "Kazakhstan", "Kenya", "Kiribati", "Kosovo", "Kuwait", "Kyrgyzstan", "Laos", "Latvia", "Lebanon", "Lesotho",
  "Liberia", "Libya", "Liechtenstein", "Lithuania", "Luxembourg", "Macau", "Madagascar", "Malawi", "Malaysia", "Maldives", "Mali", "Malta",
  "Marshall Islands", "Martinique", "Mauritania", "Mauritius", "Mayotte", "Mexico", "Micronesia", "Moldova", "Monaco", "Mongolia", "Montenegro",
  "Montserrat", "Morocco", "Mozambique", "Myanmar", "Namibia", "Nauru", "Nepal", "Netherlands", "New Caledonia", "New Zealand", "Nicaragua", "Niger",
  "Nigeria", "Niue", "Norfolk Island", "North Korea", "North Macedonia", "Northern Mariana Islands", "Norway", "Oman", "Pakistan", "Palau",
  "Palestine", "Panama", "Papua New Guinea", "Paraguay", "Peru", "Philippines", "Poland", "Portugal", "Puerto Rico", "Qatar", "Republic of the Congo",
  "Réunion", "Romania", "Russia", "Rwanda", "Saint Barthélemy", "Saint Helena", "Saint Kitts and Nevis", "Saint Lucia", "Saint Martin",
  "Saint Pierre and Miquelon", "Saint Vincent and the Grenadines", "Samoa", "San Marino", "São Tomé and Príncipe", "Saudi Arabia", "Senegal", "Serbia",
  "Seychelles", "Sierra Leone", "Singapore", "Sint Maarten", "Slovakia", "Slovenia", "Solomon Islands", "Somalia", "South Africa", "South Korea",
  "South Sudan", "Spain", "Sri Lanka", "Sudan", "Suriname", "Sweden", "Switzerland", "Syria", "Taiwan", "Tajikistan", "Tanzania", "Thailand",
  "Timor-Leste", "Togo", "Tokelau", "Tonga", "Trinidad and Tobago", "Tunisia", "Turkey", "Turkmenistan", "Turks and Caicos Islands", "Tuvalu",
  "Uganda", "Ukraine", "United Arab Emirates", "United Kingdom", "United States", "Uruguay", "US Virgin Islands", "Uzbekistan", "Vanuatu",
  "Vatican City", "Venezuela", "Vietnam", "Wallis and Futuna", "Western Sahara", "Yemen", "Zambia", "Zimbabwe"];
const LANGS = ['en', 'es', 'fr', 'de', 'it', 'pt'];
const REGIONS = ['EU', 'NA', 'LA', 'AS', 'ME', 'AF', 'OC'];
const ITYPES = ['VC', 'Angel', 'CVC', 'Family office', 'Accelerator', 'Other'];
const BY_REGION = {
  AS: ["Afghanistan", "Bangladesh", "Bhutan", "Brunei", "Cambodia", "China", "Hong Kong", "India", "Indonesia", "Japan", "Kazakhstan", "Kyrgyzstan", "Laos", "Macau", "Malaysia", "Maldives", "Mongolia", "Myanmar", "Nepal", "North Korea", "Pakistan", "Philippines", "Singapore", "South Korea", "Sri Lanka", "Taiwan", "Tajikistan", "Thailand", "Timor-Leste", "Turkmenistan", "Uzbekistan", "Vietnam"],
  EU: ["Åland Islands", "Albania", "Andorra", "Armenia", "Austria", "Azerbaijan", "Belarus", "Belgium", "Bosnia and Herzegovina", "Bulgaria", "Croatia", "Cyprus", "Czechia", "Denmark", "Estonia", "Faroe Islands", "Finland", "France", "Georgia", "Germany", "Gibraltar", "Greece", "Guernsey", "Hungary", "Iceland", "Ireland", "Isle of Man", "Italy", "Jersey", "Kosovo", "Latvia", "Liechtenstein", "Lithuania", "Luxembourg", "Malta", "Moldova", "Monaco", "Montenegro", "Netherlands", "North Macedonia", "Norway", "Poland", "Portugal", "Romania", "Russia", "San Marino", "Serbia", "Slovakia", "Slovenia", "Spain", "Sweden", "Switzerland", "Turkey", "Ukraine", "United Kingdom", "Vatican City"],
  AF: ["Algeria", "Angola", "Benin", "Botswana", "Burkina Faso", "Burundi", "Cameroon", "Cape Verde", "Central African Republic", "Chad", "Comoros", "Côte d'Ivoire", "Djibouti", "DR Congo", "Egypt", "Equatorial Guinea", "Eritrea", "Eswatini", "Ethiopia", "Gabon", "Gambia", "Ghana", "Guinea", "Guinea-Bissau", "Kenya", "Lesotho", "Liberia", "Libya", "Madagascar", "Malawi", "Mali", "Mauritania", "Mauritius", "Mayotte", "Morocco", "Mozambique", "Namibia", "Niger", "Nigeria", "Republic of the Congo", "Réunion", "Rwanda", "Saint Helena", "São Tomé and Príncipe", "Senegal", "Seychelles", "Sierra Leone", "Somalia", "South Africa", "South Sudan", "Sudan", "Tanzania", "Togo", "Tunisia", "Uganda", "Western Sahara", "Zambia", "Zimbabwe"],
  OC: ["American Samoa", "Australia", "Cook Islands", "Fiji", "French Polynesia", "Guam", "Kiribati", "Marshall Islands", "Micronesia", "Nauru", "New Caledonia", "New Zealand", "Niue", "Norfolk Island", "Northern Mariana Islands", "Palau", "Papua New Guinea", "Samoa", "Solomon Islands", "Tokelau", "Tonga", "Tuvalu", "Vanuatu", "Wallis and Futuna"],
  LA: ["Anguilla", "Antigua and Barbuda", "Argentina", "Aruba", "Bahamas", "Barbados", "Belize", "Bolivia", "Brazil", "British Virgin Islands", "Caribbean Netherlands", "Cayman Islands", "Chile", "Colombia", "Costa Rica", "Cuba", "Curaçao", "Dominica", "Dominican Republic", "Ecuador", "El Salvador", "Falkland Islands", "French Guiana", "Grenada", "Guadeloupe", "Guatemala", "Guyana", "Haiti", "Honduras", "Jamaica", "Martinique", "Mexico", "Montserrat", "Nicaragua", "Panama", "Paraguay", "Peru", "Puerto Rico", "Saint Barthélemy", "Saint Kitts and Nevis", "Saint Lucia", "Saint Martin", "Saint Vincent and the Grenadines", "Sint Maarten", "Suriname", "Trinidad and Tobago", "Turks and Caicos Islands", "Uruguay", "US Virgin Islands", "Venezuela"],
  ME: ["Bahrain", "Iran", "Iraq", "Israel", "Jordan", "Kuwait", "Lebanon", "Oman", "Palestine", "Qatar", "Saudi Arabia", "Syria", "United Arab Emirates", "Yemen"],
  NA: ["Bermuda", "Canada", "Greenland", "Saint Pierre and Miquelon", "United States"] };
const REG = {}; for (const [r, list] of Object.entries(BY_REGION)) for (const c of list) REG[c] = r;
const MAX_PER_HOUR = 20;      // all new listings, everywhere
const MAX_PER_IP_DAY = 3;     // new listings from one connection
const HIDE_AT = 3;            // reports from different connections that hide a listing
const MAX_REQ_DAY = 5;        // contact requests one startup can send in a day

class Fail extends Error { constructor(code, field, status = 400) { super(code); this.code = code; this.field = field; this.status = status; } }
const sha = s => createHash('sha256').update(String(s)).digest('hex');
// connection hashes use a secret salt, so the stored hashes cannot be reversed by trying every address
const SALT = Deno.env.get('RAISED_IP_SALT') || sha('raised-ip:' + Deno.env.get('SUPABASE_DB_URL'));
const same = (a, b) => { const x = Buffer.from(String(a)), y = Buffer.from(String(b)); return x.length === y.length && timingSafeEqual(x, y); };
const line = (v, max) => typeof v === 'string' ? v.replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max) : '';
const text = (v, max) => typeof v === 'string' ? v.replace(/\r/g, '').replace(/[\u0000-\u0009\u000b-\u001f\u007f]/g, ' ').replace(/\n{3,}/g, '\n\n').trim().slice(0, max) : '';
function link(v) {
  const s = line(v, 400);
  if (!s) return '';
  try {
    const u = new URL(/^[a-z]+:\/\//i.test(s) ? s : 'https://' + s);
    if (!/^https?:$/.test(u.protocol) || !u.hostname.includes('.') || u.username || u.password) return null;
    u.protocol = 'https:';
    return u.href;
  } catch { return null; }
}
const host = u => { try { return new URL(u).hostname.replace(/^www\./, '').toLowerCase(); } catch { return ''; } };

function clean(b) {
  const bad = f => { throw new Fail('invalid', f); };
  const d = {};
  d.name = line(b.name, 80); if (d.name.length < 2) bad('name');
  d.website = link(b.website); if (!d.website) bad('website');
  d.pitch = line(b.pitch, 160); if (d.pitch.length < 10) bad('pitch');
  d.about = text(b.about, 700);
  d.sector = SECTORS.includes(b.sector) ? b.sector : bad('sector');
  d.country = COUNTRIES.includes(b.country) ? b.country : bad('country');
  d.city = line(b.city, 60);
  const y = parseInt(b.founded, 10); d.founded = y >= 1980 && y <= 2027 ? y : null; if (String(b.founded ?? '').trim() && !d.founded) bad('founded');
  const tm = parseInt(b.team, 10); d.team = tm >= 1 && tm <= 100000 ? tm : null;
  d.stage = STAGES.includes(b.stage) ? b.stage : bad('stage');
  const amt = (v, f) => { const s = String(v ?? '').replace(/\D/g, ''); if (!s) return null; const n = Number(s); if (!(n >= 1000 && n <= 5e9)) bad(f); return n; };
  d.target = amt(b.target, 'target'); d.raised = amt(b.raised, 'raised');
  d.traction = line(b.traction, 160);
  d.deck = b.deck ? (link(b.deck) || bad('deck')) : '';
  d.founder = line(b.founder, 80); if (d.founder.length < 2) bad('founder');
  d.role = line(b.role, 60);
  d.email = line(b.email, 120).toLowerCase(); if (!/^[^\s@<>"]+@[^\s@<>"]+\.[a-z]{2,}$/.test(d.email)) bad('email');
  d.calendar = link(b.calendar); if (!d.calendar) bad('calendar');
  d.linkedin = b.linkedin ? (link(b.linkedin) || bad('linkedin')) : '';
  d.lang = LANGS.includes(b.lang) ? b.lang : 'en';
  return d;
}
// an investor profile: who they are, what they look for (empty list = any) and how to reach them
function cleanInv(b) {
  const bad = f => { throw new Fail('invalid', f); };
  const d = {};
  d.name = line(b.name, 80); if (d.name.length < 2) bad('name');
  d.firm = line(b.firm, 80);
  d.type = ITYPES.includes(b.type) ? b.type : bad('type');
  const pick = (v, all, f) => {
    if (v == null || v === '') return [];
    if (!Array.isArray(v) || v.length > all.length || v.some(x => !all.includes(x))) bad(f);
    return all.filter(x => v.includes(x));
  };
  d.sectors = pick(b.sectors, SECTORS, 'sectors');
  d.stages = pick(b.stages, STAGES, 'stages');
  d.regions = pick(b.regions, REGIONS, 'regions');
  const amt = (v, f) => { const s = String(v ?? '').replace(/\D/g, ''); if (!s) return null; const n = Number(s); if (!(n >= 1000 && n <= 5e9)) bad(f); return n; };
  d.tmin = amt(b.tmin, 'tmin'); d.tmax = amt(b.tmax, 'tmax');
  if (d.tmin && d.tmax && d.tmin > d.tmax) bad('tmax');
  d.thesis = line(b.thesis, 300);
  d.country = b.country ? (COUNTRIES.includes(b.country) ? b.country : bad('country')) : '';
  d.website = b.website ? (link(b.website) || bad('website')) : '';
  d.linkedin = b.linkedin ? (link(b.linkedin) || bad('linkedin')) : '';
  d.calendar = b.calendar ? (link(b.calendar) || bad('calendar')) : '';
  d.email = line(b.email, 120).toLowerCase(); if (d.email && !/^[^\s@<>"]+@[^\s@<>"]+\.[a-z]{2,}$/.test(d.email)) bad('email');
  if (!d.email && !d.calendar && !d.linkedin) bad('contact');
  d.lang = LANGS.includes(b.lang) ? b.lang : 'en';
  return d;
}
const IPUBLIC = ['id', 'name', 'firm', 'type', 'sectors', 'stages', 'regions', 'tmin', 'tmax', 'thesis', 'country', 'website', 'lang', 'created', 'updated'];
const ICONTACT = ['email', 'calendar', 'linkedin'];   // private: the owner sees them, and a startup whose request was accepted
const IFULL = [...IPUBLIC, ...ICONTACT];
// does a startup fit what an investor looks for? An empty list accepts anything; what the startup has not said is not held against it.
const fits = (v, s) => {
  const reg = REG[s.country] || '';
  return (!(v.sectors || []).length || v.sectors.includes(s.sector)) && (!(v.stages || []).length || v.stages.includes(s.stage))
    && (!(v.regions || []).length || !reg || v.regions.includes(reg)) && (!v.tmin || !s.target || v.tmin <= s.target);
};
const PUBLIC = ['id', 'name', 'website', 'pitch', 'about', 'sector', 'country', 'city', 'founded', 'team', 'stage', 'target', 'raised', 'traction', 'deck',
  'founder', 'role', 'email', 'calendar', 'linkedin', 'lang', 'created', 'updated'];
const pub = (d, keys = PUBLIC) => Object.fromEntries(keys.map(k => [k, d[k] ?? null]));

const owner = (r, token) => r && typeof token === 'string' && token.length > 20 && same(sha(token), r.th);

let ready = null;
function init() {
  ready = ready || (async () => {
    await sql`create schema if not exists raised`;
    await sql`create table if not exists raised.listings (
      id text primary key, data jsonb not null, th text not null, ih text not null, host text not null,
      status text not null default 'live', reports text[] not null default '{}',
      created timestamptz not null default now(), updated timestamptz not null default now())`;
    await sql`create unique index if not exists listings_host on raised.listings (host)`;
    await sql`create index if not exists listings_created on raised.listings (created)`;
    await sql`create table if not exists raised.investors (
      id text primary key, data jsonb not null, th text not null, ih text not null,
      status text not null default 'live', reports text[] not null default '{}',
      created timestamptz not null default now(), updated timestamptz not null default now())`;
    await sql`create index if not exists investors_created on raised.investors (created)`;
    await sql`create table if not exists raised.requests (
      id text primary key, investor text not null, startup text not null, message text not null default '',
      status text not null default 'pending', created timestamptz not null default now(), decided timestamptz)`;
    await sql`create unique index if not exists requests_pair on raised.requests (investor, startup)`;
    await sql`create index if not exists requests_startup on raised.requests (startup, created)`;
    await sql`revoke all on schema raised from anon, authenticated`;
  })().catch(e => { ready = null; throw e; });
  return ready;
}
const row = (r, keys = PUBLIC) => ({ ...pub({ ...r.data, id: r.id, created: new Date(r.created).toISOString(), updated: new Date(r.updated).toISOString() }, keys) });
const irow = r => row(r, IPUBLIC);
const ifull = r => row(r, IFULL);
const iso = d => d ? new Date(d).toISOString() : null;
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS', 'Access-Control-Allow-Headers': 'content-type, authorization, apikey, x-client-info', 'Access-Control-Max-Age': '86400' };
const json = (status, obj, extra = {}) => new Response(JSON.stringify(obj), { status, headers: { ...CORS, 'Content-Type': 'application/json; charset=utf-8', ...extra } });

Deno.serve(async req => {
  if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
  try {
    await init();
    if (req.method === 'GET') {
      const rows = await sql`select id, data, created, updated from raised.listings where status = 'live' order by created desc limit 500`;
      const inv = await sql`select id, data, created, updated from raised.investors where status = 'live' order by created desc limit 500`;
      return json(200, { updated: new Date().toISOString(), startups: rows.map(r => row(r)), investors: inv.map(irow) }, { 'Cache-Control': 'public, max-age=30' });
    }
    if (req.method !== 'POST') throw new Fail('method', null, 405);
    const raw = await req.text();
    if (raw.length > 12000) throw new Fail('too_large');
    const b = JSON.parse(raw || '{}');
    if (!b || typeof b !== 'object') throw new Fail('invalid');
    const ip = String(req.headers.get('x-forwarded-for') || req.headers.get('cf-connecting-ip') || '').split(',')[0].trim();
    const ih = sha(SALT + ip).slice(0, 16);
    const one = async id => (await sql`select * from raised.listings where id = ${String(id || '')}`)[0];
    const newId = () => randomBytes(9).toString('base64url').replace(/[^a-zA-Z0-9]/g, '').slice(0, 8).toLowerCase();

    const ione = async id => (await sql`select * from raised.investors where id = ${String(id || '')}`)[0];

    if (b.kind === 'request') {
      if (b.op === 'send') {
        const s = await one(b.startup);
        if (!s || !owner(s, b.token) || s.status !== 'live') throw new Fail('not_found', null, 404);
        const v = await ione(b.investor);
        if (!v || v.status !== 'live') throw new Fail('not_found', null, 404);
        if (!fits(v.data, s.data)) throw new Fail('nofit', null, 409);
        const msg = text(b.message, 300);
        const id = newId();
        await sql.begin(async tx => {
          await tx`select pg_advisory_xact_lock(727174)`;
          const dup = await tx`select 1 from raised.requests where investor = ${v.id} and startup = ${s.id}`;
          if (dup.length) throw new Fail('requested', null, 409);
          const [{ n }] = await tx`select count(*)::int as n from raised.requests where startup = ${s.id} and created > now() - interval '1 day'`;
          if (n >= MAX_REQ_DAY) throw new Fail('reqrate', null, 429);
          await tx`insert into raised.requests (id, investor, startup, message) values (${id}, ${v.id}, ${s.id}, ${msg})`;
        });
        return json(201, { ok: true, id, status: 'pending' });
      }
      if (b.op === 'mine') { // what a startup has sent, with the investor's contact once accepted
        const s = await one(b.startup);
        if (!s || !owner(s, b.token)) throw new Fail('not_found', null, 404);
        const rows = await sql`select q.id, q.investor, q.status, q.message, q.created, q.decided, i.data from raised.requests q
          join raised.investors i on i.id = q.investor where q.startup = ${s.id} order by q.created desc`;
        return json(200, { ok: true, left: Math.max(0, MAX_REQ_DAY - rows.filter(q => Date.now() - new Date(q.created).getTime() < 864e5).length),
          requests: rows.map(q => ({ id: q.id, investor: q.investor, name: q.data.name, firm: q.data.firm || '', status: q.status, message: q.message,
            created: iso(q.created), decided: iso(q.decided), contact: q.status === 'accepted' ? pub(q.data, ICONTACT) : null })) });
      }
      if (b.op === 'inbox' || b.op === 'decide') {
        const v = await ione(b.investor);
        if (!v || !owner(v, b.token)) throw new Fail('not_found', null, 404);
        if (b.op === 'decide') {
          const to = b.decision === 'accept' ? 'accepted' : b.decision === 'decline' ? 'declined' : null;
          if (!to) throw new Fail('invalid', 'decision');
          // a pending request can go either way; a declined one can still be accepted later
          const [q] = await sql`update raised.requests set status = ${to}, decided = now() where id = ${String(b.id || '')} and investor = ${v.id}
            and (status = 'pending' or (status = 'declined' and ${to} = 'accepted')) returning id, status`;
          if (!q) throw new Fail('not_found', null, 404);
          return json(200, { ok: true, id: q.id, status: q.status });
        }
        const rows = await sql`select q.id, q.startup, q.status, q.message, q.created, q.decided, l.data, l.created as lc, l.updated as lu from raised.requests q
          join raised.listings l on l.id = q.startup where q.investor = ${v.id} and l.status = 'live' order by q.created desc limit 300`;
        return json(200, { ok: true, requests: rows.map(q => ({ id: q.id, status: q.status, message: q.message, created: iso(q.created), decided: iso(q.decided),
          startup: row({ id: q.startup, data: q.data, created: q.lc, updated: q.lu }) })) });
      }
      throw new Fail('invalid', 'op');
    }

    if (b.kind === 'investor') {
      if (b.op === 'create') {
        if (b.hp) return json(200, { ok: true, id: 'x', token: 'x' });
        if (!(Number(b.el) >= 4000)) throw new Fail('slow');
        if (b.consent !== true) throw new Fail('invalid', 'consent');
        const d = cleanInv(b);
        const token = randomBytes(24).toString('base64url');
        const id = newId();
        await sql.begin(async tx => {
          await tx`select pg_advisory_xact_lock(727173)`;
          const [{ h }] = await tx`select count(*)::int as h from raised.investors where created > now() - interval '1 hour'`;
          if (h >= MAX_PER_HOUR) throw new Fail('rate', null, 429);
          const [{ n }] = await tx`select count(*)::int as n from raised.investors where ih = ${ih} and created > now() - interval '1 day'`;
          if (n >= MAX_PER_IP_DAY) throw new Fail('rate', null, 429);
          await tx`insert into raised.investors (id, data, th, ih) values (${id}, ${tx.json(d)}, ${sha(token)}, ${ih})`;
        });
        return json(201, { ok: true, id, token });
      }
      if (b.op === 'report') {
        const r = await ione(b.id);
        if (!r) throw new Fail('not_found', null, 404);
        await sql`update raised.investors set reports = case when ${ih} = any(reports) or cardinality(reports) >= 50 then reports else array_append(reports, ${ih}) end where id = ${r.id}`;
        await sql`update raised.investors set status = 'hidden' where id = ${r.id} and status = 'live' and cardinality(reports) >= ${HIDE_AT}`;
        return json(200, { ok: true });
      }
      if (b.op === 'get' || b.op === 'update' || b.op === 'delete') {
        const d = b.op === 'update' ? cleanInv(b) : null;
        const r = await ione(b.id);
        if (!r || !owner(r, b.token)) throw new Fail('not_found', null, 404);
        if (b.op === 'get') return json(200, { ok: true, investor: { ...ifull(r), status: r.status } });
        if (b.op === 'delete') { await sql`delete from raised.requests where investor = ${r.id}`; await sql`delete from raised.investors where id = ${r.id}`; return json(200, { ok: true }); }
        const [u] = await sql`update raised.investors set data = ${sql.json(d)}, updated = now() where id = ${r.id} returning id, data, created, updated`;
        return json(200, { ok: true, investor: ifull(u) });
      }
      throw new Fail('invalid', 'op');
    }

    if (b.op === 'create') {
      if (b.hp) return json(200, { ok: true, id: 'x', token: 'x' }); // honeypot filled: a bot
      if (!(Number(b.el) >= 4000)) throw new Fail('slow');
      if (b.consent !== true) throw new Fail('invalid', 'consent');
      const d = clean(b);
      const token = randomBytes(24).toString('base64url');
      const id = newId();
      await sql.begin(async tx => {
        await tx`select pg_advisory_xact_lock(727172)`;
        const [{ h }] = await tx`select count(*)::int as h from raised.listings where created > now() - interval '1 hour'`;
        if (h >= MAX_PER_HOUR) throw new Fail('rate', null, 429);
        const [{ n }] = await tx`select count(*)::int as n from raised.listings where ih = ${ih} and created > now() - interval '1 day'`;
        if (n >= MAX_PER_IP_DAY) throw new Fail('rate', null, 429);
        const dup = await tx`select 1 from raised.listings where host = ${host(d.website)}`;
        if (dup.length) throw new Fail('duplicate', 'website', 409);
        await tx`insert into raised.listings (id, data, th, ih, host) values (${id}, ${tx.json(d)}, ${sha(token)}, ${ih}, ${host(d.website)})`;
      });
      return json(201, { ok: true, id, token });
    }
    if (b.op === 'get') {
      const r = await one(b.id);
      if (!r || !owner(r, b.token)) throw new Fail('not_found', null, 404);
      return json(200, { ok: true, listing: { ...row(r), status: r.status } });
    }
    if (b.op === 'update') {
      const d = clean(b);
      const r = await one(b.id);
      if (!r || !owner(r, b.token)) throw new Fail('not_found', null, 404);
      const dup = await sql`select 1 from raised.listings where host = ${host(d.website)} and id <> ${r.id}`;
      if (dup.length) throw new Fail('duplicate', 'website', 409);
      const [u] = await sql`update raised.listings set data = ${sql.json(d)}, host = ${host(d.website)}, updated = now() where id = ${r.id} returning id, data, created, updated`;
      return json(200, { ok: true, listing: row(u) });
    }
    if (b.op === 'delete') {
      const r = await one(b.id);
      if (!r || !owner(r, b.token)) throw new Fail('not_found', null, 404);
      await sql`delete from raised.requests where startup = ${r.id}`;
      await sql`delete from raised.listings where id = ${r.id}`;
      return json(200, { ok: true });
    }
    if (b.op === 'report') {
      const r = await one(b.id);
      if (!r) throw new Fail('not_found', null, 404);
      await sql`update raised.listings set reports = case when ${ih} = any(reports) or cardinality(reports) >= 50 then reports else array_append(reports, ${ih}) end where id = ${r.id}`;
      await sql`update raised.listings set status = 'hidden' where id = ${r.id} and status = 'live' and cardinality(reports) >= ${HIDE_AT}`;
      return json(200, { ok: true });
    }
    if (b.op === 'admin') {
      const key = Deno.env.get('RAISED_ADMIN_KEY');
      if (!key || !same(sha(String(b.key || '')), sha(key))) throw new Fail('not_found', null, 404);
      if (b.action === 'list') {
        const rows = await sql`select * from raised.listings order by created desc`;
        return json(200, { ok: true, listings: rows.map(r => ({ ...row(r), status: r.status, reports: r.reports.length })) });
      }
      const r = await one(b.id);
      if (!r) throw new Fail('not_found', null, 404);
      if (b.action === 'hide') await sql`update raised.listings set status = 'hidden' where id = ${r.id}`;
      else if (b.action === 'show') await sql`update raised.listings set status = 'live', reports = '{}' where id = ${r.id}`;
      else if (b.action === 'delete') { await sql`delete from raised.requests where startup = ${r.id}`; await sql`delete from raised.listings where id = ${r.id}`; }
      else throw new Fail('invalid', 'action');
      return json(200, { ok: true });
    }
    throw new Fail('invalid', 'op');
  } catch (e) {
    if (e instanceof Fail) return json(e.status, { error: e.code, field: e.field || null });
    if (e instanceof SyntaxError) return json(400, { error: 'invalid', field: null });
    console.error(e);
    return json(500, { error: 'generic', field: null });
  }
});
