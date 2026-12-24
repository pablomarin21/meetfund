// @ts-nocheck
// MeetFund · the directory API, a Supabase Edge Function: startups raising now and investors looking for startups.
// GET  .../functions/v1/raised-startups            -> public listings: {startups, investors}; ?logo=<id> -> a listing's stored logo
// POST .../functions/v1/raised-startups {op: ...}   -> create | get | update | delete | rekey | report | reveal | admin
//      with kind: 'investor' the operation applies to an investor profile; without it, to a startup listing.
//      rekey signs a profile out everywhere: its keys change and this device gets the new one. reveal gives one founder's email address.
//      with kind: 'request': send | mine | inbox | decide. A startup asks an investor for contact; the investor accepts or declines.
//      An investor's contact details are never in the public listing: a startup receives them only once its request is accepted.
//      with kind: 'mail', op: 'off': the link at the foot of an email notice, which stops them for that profile.
//      with kind: 'recover': send | redeem. Someone who lost the private link asks for it by email: every profile with that address
//      gets a link that works for an hour (redeem turns it into the profile's key). The answer never says whether a profile exists.
//      with kind: 'google', op: 'in': sign in with a Google account. Answers with the profiles tied to it, each with a key for this device.
//      It is on only when GOOGLE_CLIENT_ID is set in the function's secrets; the public list then carries it as gid, for the page's button.
// Email notices (a new request, an accepted request) go out only when a sender is configured in the function's secrets
// (RESEND_API_KEY or BREVO_API_KEY with MAIL_FROM, or MAIL_HOOK_URL), and only to an address its owner confirmed through the link
// of the welcome email; each one is logged in raised.outbox.
// Writes are accepted only from the site's own pages (the Origin header: RAISED_SITE, plus RAISED_ORIGINS).
// Bodies are text/plain JSON so browsers make a simple request (no preflight).
// Data lives in its own schema, raised, which the project's public API does not expose; only this function reads or writes it.
import postgres from 'npm:postgres@3.4.5';
import { createHash, createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
import { Buffer } from 'node:buffer';

const sql = postgres(Deno.env.get('SUPABASE_DB_URL'), { prepare: false, max: 2, idle_timeout: 20, connect_timeout: 10 });
// The copy that scripts/staging.sh deploys as raised-staging has this set to true: its own schema (raised_staging), and no email
// ever leaves it; each one is kept instead, for the checks to read (GET ?mails=<address>, test addresses only).
const STAGING = false;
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
const MAX_PER_HOUR = 300;     // new profiles of one kind, everywhere: an alarm against a flood, far above real traffic
const MAX_PER_IP_DAY = 8;     // new profiles of one kind from one connection in a day
const HIDE_AT = 5;            // reports from different connections that hide a profile
const MAX_REPORTS_DAY = 5;    // reports one connection can make in a day; past it they change nothing
const MAX_REVEAL_DAY = 40;    // founders' email addresses one connection can ask to see in a day
const MAX_REQ_DAY = 5;        // contact requests one startup can send in a day
const MAX_MAIL_DAY = 6;       // notices one address can receive in a day (two of them welcome or confirmation emails)
const MAX_RECOVER_DAY = 3;   // emails with a recovery link one address can receive in a day
const RECOVER_MIN = 60;      // minutes a recovery link works

class Fail extends Error { constructor(code, field, status = 400) { super(code); this.code = code; this.field = field; this.status = status; } }
const sha = s => createHash('sha256').update(String(s)).digest('hex');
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
// one visitor's connection: an IPv4 address, or the /64 block of an IPv6 one (a connection holds the whole block, so the last half proves nothing)
function netOf(a) {
  a = String(a || '').trim().toLowerCase();
  if (!a.includes(':')) return a;
  const v4 = a.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/);
  if (v4) return v4[1];
  const [h, t] = a.split('::'), head = h ? h.split(':') : [], tail = t ? t.split(':') : [];
  const g = a.includes('::') ? [...head, ...Array(Math.max(0, 8 - head.length - tail.length)).fill('0'), ...tail] : head;
  return g.slice(0, 4).map(x => x.replace(/^0+(?=.)/, '') || '0').join(':') + '::/64';
}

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
  // claim: the investor of the rounds database this profile says it is (its slug on the site); the page shows it as theirs only once verified
  d.claim = typeof b.claim === 'string' && /^[a-z0-9][a-z0-9-]{0,79}$/.test(b.claim) ? b.claim : '';
  d.country = b.country ? (COUNTRIES.includes(b.country) ? b.country : bad('country')) : '';
  d.website = b.website ? (link(b.website) || bad('website')) : '';
  d.linkedin = b.linkedin ? (link(b.linkedin) || bad('linkedin')) : '';
  d.calendar = b.calendar ? (link(b.calendar) || bad('calendar')) : '';
  d.email = line(b.email, 120).toLowerCase(); if (d.email && !/^[^\s@<>"]+@[^\s@<>"]+\.[a-z]{2,}$/.test(d.email)) bad('email');
  if (!d.email && !d.calendar && !d.linkedin) bad('contact');
  d.lang = LANGS.includes(b.lang) ? b.lang : 'en';
  return d;
}
// what the server itself adds to a profile's data: no edit by its owner sets these, and every edit keeps them.
// nomail: notices stopped · mok: the address that was confirmed · ghd: the Google Workspace domain that signed in · lg: a logo is stored
const SERVER_KEYS = ['nomail', 'mok', 'ghd', 'lg'];
const keep = (old, d) => { for (const k of SERVER_KEYS) if (old && old[k] != null) d[k] = old[k]; return d; };
const confirmed = d => !!d.email && d.mok === d.email;
// is the website the profile's own? Yes when its address was confirmed at the site's domain, or a Workspace account of that domain signed in
const under = (h, dom) => !!h && !!dom && (h === dom || h.endsWith('.' + dom));
const dvOf = d => { const h = host(d.website || ''); return !!h && ((confirmed(d) && under(h, d.email.split('@')[1])) || under(h, d.ghd)); };

const IPUBLIC = ['id', 'name', 'firm', 'type', 'sectors', 'stages', 'regions', 'tmin', 'tmax', 'thesis', 'country', 'website', 'dv', 'claim', 'lang', 'created', 'updated'];
const ICONTACT = ['email', 'calendar', 'linkedin'];   // private: the owner sees them, and a startup whose request was accepted
const IFULL = [...IPUBLIC, ...ICONTACT];
// does a startup fit what an investor looks for? An empty list accepts anything; what the startup has not said is not held against it.
const fits = (v, s) => {
  const reg = REG[s.country] || '';
  return (!(v.sectors || []).length || v.sectors.includes(s.sector)) && (!(v.stages || []).length || v.stages.includes(s.stage))
    && (!(v.regions || []).length || !reg || v.regions.includes(reg)) && (!v.tmin || !s.target || v.tmin <= s.target);
};
// a founder's address is not in the public list: it is given one listing at a time (op reveal), so the list cannot be harvested in one call
const PUBLIC = ['id', 'name', 'website', 'pitch', 'about', 'sector', 'country', 'city', 'founded', 'team', 'stage', 'target', 'raised', 'traction', 'deck',
  'founder', 'role', 'calendar', 'linkedin', 'lang', 'dv', 'lg', 'created', 'updated'];
const SFULL = [...PUBLIC, 'email'];   // the owner, and an investor the startup asked for contact
const pub = (d, keys = PUBLIC) => Object.fromEntries(keys.map(k => [k, d[k] ?? null]));

// A profile has two keys. The first is the private link its owner got on publishing; only its hash is stored.
// The second is worked out from a secret of the server and the profile's key version (kv). It goes in the links of the email notices
// and to a device that signs in with Google. It stays the same until the owner signs out everywhere (op rekey): kv goes up and both keys change.
// The secret is made once, at random, and kept in the database (raised.meta), unless RAISED_KEY_SECRET is set. It never leaves the server.
let KSEC = '', SALT = '';
const hmac = s => { if (!KSEC) throw new Error('key secret not loaded'); return createHmac('sha256', KSEC).update(s).digest(); };
const dkey = (who, id, kv) => hmac('key|' + who + '|' + id + '|' + (Number(kv) || 0)).toString('base64url');
const owner = (r, token) => !!r && typeof token === 'string' && token.length > 20
  && (same(sha(token), r.th) || ((r.who === 'i' || r.who === 's') && same(token, dkey(r.who, r.id, r.kv))));
// a recovery link: which profile, until when (minutes since 1970) and the server's signature; it stops working when the keys change
const rsig = (who, id, kv, exp, email) => hmac('rc|' + who + '|' + id + '|' + (Number(kv) || 0) + '|' + exp + '|' + email).toString('base64url').slice(0, 22);
// the code in a welcome or confirmation email: opening its link confirms the address the email went to
const csig = (who, id, email) => hmac('ok|' + who + '|' + id + '|' + email).toString('base64url').slice(0, 22);

// ---- sign in with Google
const GID = (Deno.env.get('GOOGLE_CLIENT_ID') || '').trim();
let GK = { at: 0, keys: {} };
// Google's public keys. They rotate, so an unknown key id asks for them again, at most once a minute.
async function gkeys(fresh) {
  if (Object.keys(GK.keys).length && Date.now() - GK.at < (fresh ? 60e3 : 6 * 3600e3)) return GK.keys;
  const r = await fetch('https://www.googleapis.com/oauth2/v3/certs', { signal: AbortSignal.timeout(6000) });
  if (!r.ok) throw new Error('google certs ' + r.status);
  const keys = {};
  for (const k of (await r.json()).keys || []) if (k && k.kty === 'RSA' && k.kid && k.n && k.e) keys[k.kid] = k;
  if (!Object.keys(keys).length) throw new Error('google certs empty');
  GK = { at: Date.now(), keys };
  return keys;
}
// Checks an ID token the way Google's guide asks: its signature, who it is for, who issued it and that it has not expired.
// Answers the account, or null when the token does not hold.
async function gverify(cred, aud, keysOf, now = Date.now()) {
  const p = typeof cred === 'string' && cred.length < 5000 ? cred.split('.') : [];
  if (p.length !== 3 || !aud) return null;
  let h, c;
  try { h = JSON.parse(Buffer.from(p[0], 'base64url').toString('utf8')); c = JSON.parse(Buffer.from(p[1], 'base64url').toString('utf8')); } catch { return null; }
  if (!h || h.alg !== 'RS256' || typeof h.kid !== 'string' || !c || typeof c !== 'object') return null;
  const jwk = (await keysOf(false))[h.kid] || (await keysOf(true))[h.kid];
  if (!jwk) return null;
  let ok = false;
  try {
    const key = await crypto.subtle.importKey('jwk', { kty: 'RSA', n: jwk.n, e: jwk.e, alg: 'RS256', ext: true }, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
    ok = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, Buffer.from(p[2], 'base64url'), Buffer.from(p[0] + '.' + p[1]));
  } catch { ok = false; }
  if (!ok) return null;
  if (c.aud !== aud || (c.iss !== 'accounts.google.com' && c.iss !== 'https://accounts.google.com')) return null;
  if (!(Number(c.exp) * 1000 > now - 60e3)) return null; // a minute of slack between clocks
  if (typeof c.sub !== 'string' || !/^[0-9]{1,64}$/.test(c.sub)) return null;
  const email = typeof c.email === 'string' ? c.email.trim().toLowerCase().slice(0, 120) : '';
  const verified = c.email_verified === true || c.email_verified === 'true';
  // hd: the Workspace domain, which Google states only for an account that domain manages
  const hd = verified && typeof c.hd === 'string' && /^[a-z0-9.-]{3,100}$/i.test(c.hd) ? c.hd.toLowerCase() : '';
  // Google answers for the address only for Gmail and for Workspace accounts; for any other, the account is known by its id alone
  const sure = !!email && (email.endsWith('@gmail.com') || !!hd);
  return { sub: c.sub, email, sure, hd, name: line(c.name, 80) };
}

// ---- email notices
const SITE = (Deno.env.get('RAISED_SITE') || 'https://pablomarin21.github.io/meetfund/').replace(/\/*$/, '/');
// only the site's own pages may write: a page elsewhere cannot make its visitors report, publish or ask in their name
const ORIGINS = new Set([new URL(SITE).origin, ...(Deno.env.get('RAISED_ORIGINS') || '').split(',').map(s => s.trim().replace(/\/+$/, '')).filter(Boolean)]);
if (STAGING) ['http://127.0.0.1:8772', 'http://localhost:8772'].forEach(o => ORIGINS.add(o)); // the checks run the built pages on this machine
const MAIL = { from: Deno.env.get('MAIL_FROM') || '', resend: Deno.env.get('RESEND_API_KEY') || '', brevo: Deno.env.get('BREVO_API_KEY') || '',
  hook: Deno.env.get('MAIL_HOOK_URL') || '', hookKey: Deno.env.get('MAIL_HOOK_KEY') || '' };
const mailOn = () => STAGING || !!(((MAIL.resend || MAIL.brevo) && MAIL.from) || MAIL.hook);
// the key the hook checks: MAIL_HOOK_KEY, or one worked out from the server's secret, which the hook takes from its first notice and holds to
const hookKey = () => MAIL.hookKey || hmac('mail-hook|1').toString('hex').slice(0, 48);
// addresses that can never receive mail (RFC 2606 and 6761): the checks use them, and nothing is sent there
const RESERVED = /(^|\.)(example\.(com|net|org)|[^.]+\.(test|example|invalid|localhost)|localhost)$/;
const hesc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const msig = (who, id) => hmac('nomail|' + who + '|' + id).toString('hex').slice(0, 32);
const page = (lang, hash) => SITE + (lang === 'en' || !LANGS.includes(lang) ? '' : lang + '/') + hash;
const LI = Object.fromEntries(LANGS.map((l, i) => [l, i]));
// A welcome or confirmation email goes to an address nobody has confirmed yet, so it carries no text the person who typed the address chose.
const MT = { // en, es, fr, de, it, pt
  'req.s': ['{s} would like to reach you on MeetFund', '{s} quiere contactar contigo en MeetFund', '{s} souhaite vous contacter sur MeetFund', '{s} möchte Sie über MeetFund kontaktieren', '{s} vuole mettersi in contatto con te su MeetFund', '{s} quer entrar em contacto consigo na MeetFund'],
  'req.b': ['{s} ({m}) is asking for your contact details. You decide: if you accept, they receive them; if not, nothing happens.', '{s} ({m}) te pide tus datos de contacto. Tú decides: si aceptas, los recibe; si no, no pasa nada.', '{s} ({m}) demande vos coordonnées. C’est vous qui décidez : si vous acceptez, elle les reçoit ; sinon, rien ne se passe.', '{s} ({m}) bittet um Ihre Kontaktdaten. Sie entscheiden: Wenn Sie annehmen, erhält das Startup sie; wenn nicht, passiert nichts.', '{s} ({m}) chiede i tuoi dati di contatto. Decidi tu: se accetti, li riceve; altrimenti non succede nulla.', '{s} ({m}) pede os seus dados de contacto. A decisão é sua: se aceitar, recebe-os; se não, nada acontece.'],
  'req.c': ['See the request on MeetFund', 'Ver la solicitud en MeetFund', 'Voir la demande sur MeetFund', 'Anfrage auf MeetFund ansehen', 'Vedi la richiesta su MeetFund', 'Ver o pedido na MeetFund'],
  'acc.s': ['{i} accepted your contact request', '{i} ha aceptado tu solicitud de contacto', '{i} a accepté votre demande de contact', '{i} hat Ihre Kontaktanfrage angenommen', '{i} ha accettato la tua richiesta di contatto', '{i} aceitou o seu pedido de contacto'],
  'acc.b': ['Good news: {i} accepted the request {s} sent on MeetFund. Here are their contact details; you will also find them on MeetFund.', 'Buenas noticias: {i} ha aceptado la solicitud que envió {s} en MeetFund. Aquí tienes sus datos de contacto; también los verás en MeetFund.', 'Bonne nouvelle : {i} a accepté la demande envoyée par {s} sur MeetFund. Voici ses coordonnées ; vous les retrouverez aussi sur MeetFund.', 'Gute Nachricht: {i} hat die Anfrage von {s} auf MeetFund angenommen. Hier sind die Kontaktdaten; Sie finden sie auch auf MeetFund.', 'Buone notizie: {i} ha accettato la richiesta inviata da {s} su MeetFund. Ecco i suoi dati di contatto; li trovi anche su MeetFund.', 'Boas notícias: {i} aceitou o pedido enviado por {s} na MeetFund. Aqui tem os dados de contacto; também os encontra na MeetFund.'],
  'k.email': ['Email', 'Email', 'E-mail', 'E-Mail', 'Email', 'Email'],
  'k.calendar': ['Calendar', 'Calendario', 'Agenda', 'Kalender', 'Calendario', 'Calendário'],
  'k.linkedin': ['LinkedIn', 'LinkedIn', 'LinkedIn', 'LinkedIn', 'LinkedIn', 'LinkedIn'],
  'req.a': ['Accept', 'Aceptar', 'Accepter', 'Annehmen', 'Accetta', 'Aceitar'],
  'req.d': ['Decline', 'Rechazar', 'Refuser', 'Ablehnen', 'Rifiuta', 'Recusar'],
  'dec.s': ['{i} answered your contact request', '{i} ha respondido a tu solicitud de contacto', '{i} a répondu à votre demande de contact', '{i} hat auf Ihre Kontaktanfrage geantwortet', '{i} ha risposto alla tua richiesta di contatto', '{i} respondeu ao seu pedido de contacto'],
  'dec.b': ['For now, {i} will not take the request {s} sent any further. It happens: every investor has their own focus. Other registered investors may fit you better.', 'Por ahora, {i} no seguirá adelante con la solicitud que envió {s}. Es normal: cada inversor tiene su foco. Puede que otros inversores registrados encajen mejor contigo.', 'Pour l’instant, {i} ne donnera pas suite à la demande envoyée par {s}. C’est normal : chaque investisseur a ses priorités. D’autres investisseurs inscrits vous correspondent peut-être mieux.', '{i} wird die Anfrage von {s} vorerst nicht weiterverfolgen. Das ist normal: Jeder Investor hat seinen eigenen Fokus. Andere registrierte Investoren passen vielleicht besser zu Ihnen.', 'Per ora, {i} non darà seguito alla richiesta inviata da {s}. È normale: ogni investitore ha il suo focus. Altri investitori registrati potrebbero essere più adatti a te.', 'Por agora, {i} não vai dar seguimento ao pedido enviado por {s}. É normal: cada investidor tem o seu foco. Outros investidores registados podem encaixar melhor consigo.'],
  'dec.c': ['See the investors that fit', 'Ver los inversores que encajan', 'Voir les investisseurs qui correspondent', 'Passende Investoren ansehen', 'Vedi gli investitori adatti', 'Ver os investidores que encaixam'],
  'rec.s': ['Your private link to MeetFund', 'Tu enlace privado de MeetFund', 'Votre lien privé MeetFund', 'Ihr privater Link zu MeetFund', 'Il tuo link privato di MeetFund', 'A sua ligação privada da MeetFund'],
  'rec.b': ['Someone asked for the private link of the profiles that use this address on MeetFund. Each link works for one hour and opens the profile on the device where you open it. If it was not you, ignore this email: nothing changes.', 'Alguien ha pedido el enlace privado de los perfiles que usan esta dirección en MeetFund. Cada enlace sirve durante una hora y abre el perfil en el dispositivo donde lo abras. Si no has sido tú, ignora este correo: no cambia nada.', 'Quelqu’un a demandé le lien privé des profils qui utilisent cette adresse sur MeetFund. Chaque lien est valable une heure et ouvre le profil sur l’appareil où vous l’ouvrez. Si ce n’était pas vous, ignorez ce message : rien ne change.', 'Jemand hat den privaten Link der Profile angefordert, die diese Adresse auf MeetFund verwenden. Jeder Link gilt eine Stunde und öffnet das Profil auf dem Gerät, auf dem Sie ihn öffnen. Wenn Sie das nicht waren, ignorieren Sie diese E-Mail: Es ändert sich nichts.', 'Qualcuno ha chiesto il link privato dei profili che usano questo indirizzo su MeetFund. Ogni link vale un’ora e apre il profilo sul dispositivo dove lo apri. Se non sei stato tu, ignora questa email: non cambia nulla.', 'Alguém pediu a ligação privada dos perfis que usam este endereço na MeetFund. Cada ligação é válida durante uma hora e abre o perfil no dispositivo onde a abrir. Se não foi o próprio, ignore este email: nada muda.'],
  'rec.c': ['Open my profile', 'Abrir mi perfil', 'Ouvrir mon profil', 'Mein Profil öffnen', 'Apri il mio profilo', 'Abrir o meu perfil'],
  'rec.i': ['Open my investor profile', 'Abrir mi perfil de inversor', 'Ouvrir mon profil d’investisseur', 'Mein Investorenprofil öffnen', 'Apri il mio profilo di investitore', 'Abrir o meu perfil de investidor'],
  'rec.st': ['Open my startup listing', 'Abrir la ficha de mi startup', 'Ouvrir la fiche de ma startup', 'Mein Startup-Profil öffnen', 'Apri la scheda della mia startup', 'Abrir a ficha da minha startup'],
  'acc.c': ['See their contact details', 'Ver sus datos de contacto', 'Voir ses coordonnées', 'Kontaktdaten ansehen', 'Vedi i dati di contatto', 'Ver os dados de contacto'],
  'wel.s': ['Your MeetFund profile is live: keep this private link', 'Tu perfil en MeetFund ya está publicado: guarda este enlace privado', 'Votre profil MeetFund est en ligne : gardez ce lien privé', 'Ihr MeetFund-Profil ist online: Bewahren Sie diesen privaten Link auf', 'Il tuo profilo su MeetFund è online: conserva questo link privato', 'O seu perfil na MeetFund está publicado: guarde esta ligação privada'],
  'wel.b': ['Your profile is now on MeetFund. This private link opens it from any device, to follow your requests, edit it or delete it, and it confirms this address, so MeetFund can let you know when something happens. Keep it to yourself: whoever has it can manage the profile.',
    'Tu perfil ya está en MeetFund. Este enlace privado lo abre desde cualquier dispositivo, para seguir tus solicitudes, editarlo o borrarlo, y confirma esta dirección, para que MeetFund pueda avisarte cuando pase algo. No lo compartas: quien lo tenga puede gestionar el perfil.',
    'Votre profil est maintenant sur MeetFund. Ce lien privé l’ouvre depuis n’importe quel appareil, pour suivre vos demandes, le modifier ou le supprimer, et il confirme cette adresse, afin que MeetFund puisse vous prévenir quand il se passe quelque chose. Ne le partagez pas : toute personne qui le possède peut gérer le profil.',
    'Ihr Profil ist jetzt auf MeetFund. Dieser private Link öffnet es von jedem Gerät aus, um Anfragen zu verfolgen, es zu bearbeiten oder zu löschen, und er bestätigt diese Adresse, damit MeetFund Sie benachrichtigen kann, wenn etwas passiert. Geben Sie ihn nicht weiter: Wer ihn hat, kann das Profil verwalten.',
    'Il tuo profilo è ora su MeetFund. Questo link privato lo apre da qualsiasi dispositivo, per seguire le richieste, modificarlo o eliminarlo, e conferma questo indirizzo, così MeetFund può avvisarti quando succede qualcosa. Non condividerlo: chi lo possiede può gestire il profilo.',
    'O seu perfil já está na MeetFund. Esta ligação privada abre-o a partir de qualquer dispositivo, para acompanhar os pedidos, editá-lo ou apagá-lo, e confirma este endereço, para que a MeetFund o possa avisar quando acontecer algo. Não a partilhe: quem a tiver pode gerir o perfil.'],
  'wel.c': ['Open my profile', 'Abrir mi perfil', 'Ouvrir mon profil', 'Mein Profil öffnen', 'Apri il mio profilo', 'Abrir o meu perfil'],
  'cnf.s': ['Confirm your email address on MeetFund', 'Confirma tu dirección de correo en MeetFund', 'Confirmez votre adresse e-mail sur MeetFund', 'Bestätigen Sie Ihre E-Mail-Adresse auf MeetFund', 'Conferma il tuo indirizzo email su MeetFund', 'Confirme o seu endereço de email na MeetFund'],
  'cnf.b': ['This address was just given for a profile on MeetFund. Open the link to confirm it, so MeetFund can let you know when something happens. The link also opens the profile: keep it to yourself.',
    'Acaban de indicar esta dirección para un perfil en MeetFund. Abre el enlace para confirmarla, para que MeetFund pueda avisarte cuando pase algo. El enlace también abre el perfil: no lo compartas.',
    'Cette adresse vient d’être indiquée pour un profil sur MeetFund. Ouvrez le lien pour la confirmer, afin que MeetFund puisse vous prévenir quand il se passe quelque chose. Le lien ouvre aussi le profil : ne le partagez pas.',
    'Diese Adresse wurde gerade für ein Profil auf MeetFund angegeben. Öffnen Sie den Link, um sie zu bestätigen, damit MeetFund Sie benachrichtigen kann, wenn etwas passiert. Der Link öffnet auch das Profil: Geben Sie ihn nicht weiter.',
    'Questo indirizzo è appena stato indicato per un profilo su MeetFund. Apri il link per confermarlo, così MeetFund può avvisarti quando succede qualcosa. Il link apre anche il profilo: non condividerlo.',
    'Este endereço acabou de ser indicado para um perfil na MeetFund. Abra a ligação para o confirmar, para que a MeetFund o possa avisar quando acontecer algo. A ligação também abre o perfil: não a partilhe.'],
  'cnf.c': ['Confirm my address', 'Confirmar mi dirección', 'Confirmer mon adresse', 'Adresse bestätigen', 'Conferma il mio indirizzo', 'Confirmar o meu endereço'],
  'not': ['Did not create this profile? Just ignore this email: without confirmation, no notices are sent to this address.',
    '¿No has creado este perfil? Ignora este correo: sin confirmación no se envían avisos a esta dirección.',
    'Vous n’avez pas créé ce profil ? Ignorez simplement ce message : sans confirmation, aucun avis n’est envoyé à cette adresse.',
    'Sie haben dieses Profil nicht angelegt? Ignorieren Sie diese E-Mail einfach: Ohne Bestätigung werden keine Benachrichtigungen an diese Adresse gesendet.',
    'Non hai creato questo profilo? Ignora questa email: senza conferma non vengono inviati avvisi a questo indirizzo.',
    'Não criou este perfil? Ignore este email: sem confirmação, não são enviados avisos para este endereço.'],
  'foot': ['You are receiving this because there is a profile with this address on MeetFund.', 'Recibes este aviso porque hay un perfil con esta dirección en MeetFund.', 'Vous recevez ce message parce qu’un profil utilise cette adresse sur MeetFund.', 'Sie erhalten diese Nachricht, weil es auf MeetFund ein Profil mit dieser Adresse gibt.', 'Ricevi questo avviso perché su MeetFund esiste un profilo con questo indirizzo.', 'Recebe este aviso porque existe um perfil com este endereço na MeetFund.'],
  'off': ['Stop these emails', 'No recibir más avisos', 'Ne plus recevoir ces messages', 'Keine Benachrichtigungen mehr', 'Non ricevere più avvisi', 'Deixar de receber avisos'],
};
// a sector, a stage and a country in the reader's language: es, fr, de, it, pt (the words of src/i18n.js)
const WORDS = {
  'AI & data': ['IA y datos', 'IA et données', 'KI & Daten', 'IA e dati', 'IA e dados'],
  'B2B software': ['Software B2B', 'Logiciel B2B', 'B2B-Software', 'Software B2B', 'Software B2B'],
  'Fintech': ['Fintech', 'Fintech', 'Fintech', 'Fintech', 'Fintech'],
  'Health & medtech': ['Salud y medtech', 'Santé et medtech', 'Gesundheit & Medtech', 'Salute e medtech', 'Saúde e medtech'],
  'Biotech & pharma': ['Biotecnología y farma', 'Biotech et pharma', 'Biotech & Pharma', 'Biotech e farmaceutica', 'Biotecnologia e farmacêutica'],
  'Energy & climate': ['Energía y clima', 'Énergie et climat', 'Energie & Klima', 'Energia e clima', 'Energia e clima'],
  'Mobility & logistics': ['Movilidad y logística', 'Mobilité et logistique', 'Mobilität & Logistik', 'Mobilità e logistica', 'Mobilidade e logística'],
  'Defence & security': ['Defensa y seguridad', 'Défense et sécurité', 'Verteidigung & Sicherheit', 'Difesa e sicurezza', 'Defesa e segurança'],
  'Cybersecurity': ['Ciberseguridad', 'Cybersécurité', 'Cybersicherheit', 'Cybersicurezza', 'Cibersegurança'],
  'Space': ['Espacio', 'Spatial', 'Raumfahrt', 'Spazio', 'Espaço'],
  'Quantum & semiconductors': ['Cuántica y semiconductores', 'Quantique et semi-conducteurs', 'Quanten & Halbleiter', 'Quantistica e semiconduttori', 'Quântica e semicondutores'],
  'Robotics & hardware': ['Robótica y hardware', 'Robotique et matériel', 'Robotik & Hardware', 'Robotica e hardware', 'Robótica e hardware'],
  'Agrifood': ['Agroalimentación', 'Agroalimentaire', 'Agrar & Ernährung', 'Agroalimentare', 'Agroalimentar'],
  'Proptech & construction': ['Proptech y construcción', 'Proptech et construction', 'Proptech & Bau', 'Proptech e costruzioni', 'Proptech e construção'],
  'Consumer & commerce': ['Consumo y comercio', 'Consommation et commerce', 'Konsum & Handel', 'Consumo e commercio', 'Consumo e comércio'],
  'Edtech & HR': ['Edtech y RR. HH.', 'Edtech et RH', 'Edtech & HR', 'Edtech e HR', 'Edtech e RH'],
  'Legal & govtech': ['Legal y govtech', 'Juridique et govtech', 'Recht & Govtech', 'Legale e govtech', 'Jurídico e govtech'],
  'Industrial & materials': ['Industria y materiales', 'Industrie et matériaux', 'Industrie & Werkstoffe', 'Industria e materiali', 'Indústria e materiais'],
  'Other': ['Otros', 'Autres', 'Sonstige', 'Altro', 'Outros'],
  'Pre-seed': ['Pre-seed', 'Pré-amorçage', 'Pre-Seed', 'Pre-seed', 'Pre-seed'],
  'Seed': ['Seed', 'Amorçage', 'Seed', 'Seed', 'Seed'],
  'Series A': ['Serie A', 'Série A', 'Serie A', 'Serie A', 'Série A'],
  'Series B': ['Serie B', 'Série B', 'Serie B', 'Serie B', 'Série B'],
  'Series C+': ['Serie C o posterior', 'Série C et au-delà', 'Serie C oder später', 'Serie C o successiva', 'Série C ou posterior'],
  'Bridge': ['Puente', 'Bridge', 'Brückenrunde', 'Bridge', 'Ronda ponte'],
};
const CISO = {
  Afghanistan: 'AF', 'Åland Islands': 'AX', Albania: 'AL', Algeria: 'DZ', 'American Samoa': 'AS', Andorra: 'AD', Angola: 'AO', Anguilla: 'AI',
  'Antigua and Barbuda': 'AG', Argentina: 'AR', Armenia: 'AM', Aruba: 'AW', Australia: 'AU', Austria: 'AT', Azerbaijan: 'AZ', Bahamas: 'BS', Bahrain: 'BH',
  Bangladesh: 'BD', Barbados: 'BB', Belarus: 'BY', Belgium: 'BE', Belize: 'BZ', Benin: 'BJ', Bermuda: 'BM', Bhutan: 'BT', Bolivia: 'BO',
  'Bosnia and Herzegovina': 'BA', Botswana: 'BW', Brazil: 'BR', 'British Virgin Islands': 'VG', Brunei: 'BN', Bulgaria: 'BG', 'Burkina Faso': 'BF',
  Burundi: 'BI', Cambodia: 'KH', Cameroon: 'CM', Canada: 'CA', 'Cape Verde': 'CV', 'Caribbean Netherlands': 'BQ', 'Cayman Islands': 'KY',
  'Central African Republic': 'CF', Chad: 'TD', Chile: 'CL', China: 'CN', Colombia: 'CO', Comoros: 'KM', 'Cook Islands': 'CK', 'Costa Rica': 'CR',
  'Côte d\'Ivoire': 'CI', Croatia: 'HR', Cuba: 'CU', 'Curaçao': 'CW', Cyprus: 'CY', Czechia: 'CZ', Denmark: 'DK', Djibouti: 'DJ', Dominica: 'DM',
  'Dominican Republic': 'DO', 'DR Congo': 'CD', Ecuador: 'EC', Egypt: 'EG', 'El Salvador': 'SV', 'Equatorial Guinea': 'GQ', Eritrea: 'ER', Estonia: 'EE',
  Eswatini: 'SZ', Ethiopia: 'ET', 'Falkland Islands': 'FK', 'Faroe Islands': 'FO', Fiji: 'FJ', Finland: 'FI', France: 'FR', 'French Guiana': 'GF',
  'French Polynesia': 'PF', Gabon: 'GA', Gambia: 'GM', Georgia: 'GE', Germany: 'DE', Ghana: 'GH', Gibraltar: 'GI', Greece: 'GR', Greenland: 'GL',
  Grenada: 'GD', Guadeloupe: 'GP', Guam: 'GU', Guatemala: 'GT', Guernsey: 'GG', Guinea: 'GN', 'Guinea-Bissau': 'GW', Guyana: 'GY', Haiti: 'HT', Honduras: 'HN',
  'Hong Kong': 'HK', Hungary: 'HU', Iceland: 'IS', India: 'IN', Indonesia: 'ID', Iran: 'IR', Iraq: 'IQ', Ireland: 'IE', 'Isle of Man': 'IM', Israel: 'IL',
  Italy: 'IT', Jamaica: 'JM', Japan: 'JP', Jersey: 'JE', Jordan: 'JO', Kazakhstan: 'KZ', Kenya: 'KE', Kiribati: 'KI', Kosovo: 'XK', Kuwait: 'KW',
  Kyrgyzstan: 'KG', Laos: 'LA', Latvia: 'LV', Lebanon: 'LB', Lesotho: 'LS', Liberia: 'LR', Libya: 'LY', Liechtenstein: 'LI', Lithuania: 'LT', Luxembourg: 'LU',
  Macau: 'MO', Madagascar: 'MG', Malawi: 'MW', Malaysia: 'MY', Maldives: 'MV', Mali: 'ML', Malta: 'MT', 'Marshall Islands': 'MH', Martinique: 'MQ',
  Mauritania: 'MR', Mauritius: 'MU', Mayotte: 'YT', Mexico: 'MX', Micronesia: 'FM', Moldova: 'MD', Monaco: 'MC', Mongolia: 'MN', Montenegro: 'ME',
  Montserrat: 'MS', Morocco: 'MA', Mozambique: 'MZ', Myanmar: 'MM', Namibia: 'NA', Nauru: 'NR', Nepal: 'NP', Netherlands: 'NL', 'New Caledonia': 'NC',
  'New Zealand': 'NZ', Nicaragua: 'NI', Niger: 'NE', Nigeria: 'NG', Niue: 'NU', 'Norfolk Island': 'NF', 'North Korea': 'KP', 'North Macedonia': 'MK',
  'Northern Mariana Islands': 'MP', Norway: 'NO', Oman: 'OM', Pakistan: 'PK', Palau: 'PW', Palestine: 'PS', Panama: 'PA', 'Papua New Guinea': 'PG',
  Paraguay: 'PY', Peru: 'PE', Philippines: 'PH', Poland: 'PL', Portugal: 'PT', 'Puerto Rico': 'PR', Qatar: 'QA', 'Republic of the Congo': 'CG',
  'Réunion': 'RE', Romania: 'RO', Russia: 'RU', Rwanda: 'RW', 'Saint Barthélemy': 'BL', 'Saint Helena': 'SH', 'Saint Kitts and Nevis': 'KN',
  'Saint Lucia': 'LC', 'Saint Martin': 'MF', 'Saint Pierre and Miquelon': 'PM', 'Saint Vincent and the Grenadines': 'VC', Samoa: 'WS', 'San Marino': 'SM',
  'São Tomé and Príncipe': 'ST', 'Saudi Arabia': 'SA', Senegal: 'SN', Serbia: 'RS', Seychelles: 'SC', 'Sierra Leone': 'SL', Singapore: 'SG',
  'Sint Maarten': 'SX', Slovakia: 'SK', Slovenia: 'SI', 'Solomon Islands': 'SB', Somalia: 'SO', 'South Africa': 'ZA', 'South Korea': 'KR', 'South Sudan': 'SS',
  Spain: 'ES', 'Sri Lanka': 'LK', Sudan: 'SD', Suriname: 'SR', Sweden: 'SE', Switzerland: 'CH', Syria: 'SY', Taiwan: 'TW', Tajikistan: 'TJ', Tanzania: 'TZ',
  Thailand: 'TH', 'Timor-Leste': 'TL', Togo: 'TG', Tokelau: 'TK', Tonga: 'TO', 'Trinidad and Tobago': 'TT', Tunisia: 'TN', Turkey: 'TR', Turkmenistan: 'TM',
  'Turks and Caicos Islands': 'TC', Tuvalu: 'TV', Uganda: 'UG', Ukraine: 'UA', 'United Arab Emirates': 'AE', 'United Kingdom': 'GB', 'United States': 'US',
  Uruguay: 'UY', 'US Virgin Islands': 'VI', Uzbekistan: 'UZ', Vanuatu: 'VU', 'Vatican City': 'VA', Venezuela: 'VE', Vietnam: 'VN', 'Wallis and Futuna': 'WF',
  'Western Sahara': 'EH', Yemen: 'YE', Zambia: 'ZM', Zimbabwe: 'ZW',
};
const said = (lang, v) => lang === 'en' || !WORDS[v] ? v : WORDS[v][LI[lang] - 1] || v;
const land = (lang, c) => { if (lang === 'en' || !CISO[c]) return c; try { return new Intl.DisplayNames([lang === 'pt' ? 'pt-PT' : lang], { type: 'region' }).of(CISO[c]) || c; } catch { return c; } };
const mt = (lang, k, vars = {}) => (MT[k][LI[lang] ?? 0] || MT[k][0]).replace(/\{(\w+)\}/g, (_, v) => vars[v] ?? '');
// the email itself; a startup's note to an investor stays on the site, never in the email.
// more: btns, the buttons ([text, url, 'p' | 's'], instead of the one button of the template); rows, lines after the text ([label, value, url]);
// link, a plain link under the buttons ([text, url])
function compose(lang, k, vars, url, off, after, more = {}) {
  const subject = mt(lang, k + '.s', vars).slice(0, 150), body = mt(lang, k + '.b', vars), foot = mt(lang, 'foot');
  const btns = more.btns && more.btns.length ? more.btns : [[mt(lang, k + '.c'), url, 'p']], rows = more.rows || [];
  const F = 'font-family:Helvetica,Arial,sans-serif;';
  const bH = btns.map(([t, u, kind]) => `<a href="${hesc(u)}" style="display:inline-block;margin:0 8px 8px 0;${kind === 's' ? 'background:#fffdf8;color:#1b2930;border:1px solid #1b2930;padding:11px 19px;' : 'background:#b84a2e;color:#ffffff;padding:12px 20px;'}text-decoration:none;${F}font-weight:700;font-size:15px;border-radius:10px">${hesc(t)}</a>`).join('');
  const rH = rows.length ? `<table role="presentation" cellpadding="0" cellspacing="0" style="margin:4px 0 10px">${rows.map(([l, v, u]) => `<tr><td style="${F}font-size:14px;color:#5f686c;padding:4px 14px 4px 0;vertical-align:top">${hesc(l)}</td><td style="${F}font-size:15px;padding:4px 0">${u ? `<a href="${hesc(u)}" style="color:#1f5b78">${hesc(v)}</a>` : hesc(v)}</td></tr>`).join('')}</table>` : '';
  const html = `<!doctype html><html lang="${hesc(lang)}"><body style="margin:0;background:#f6f2e9;color:#1b2930"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f6f2e9"><tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#fffdf8;border:1px solid #e3dccb;border-radius:16px"><tr><td style="padding:28px">
<div style="font-family:Georgia,'Times New Roman',serif;font-size:20px;font-weight:700">MeetFund</div>
<h1 style="font-family:Georgia,'Times New Roman',serif;font-size:22px;line-height:1.25;margin:18px 0 10px;font-weight:600">${hesc(subject)}</h1>
<p style="${F}font-size:15px;line-height:1.55;margin:0 0 14px;color:#3d4a50">${hesc(body)}</p>${rH}
<p style="margin:22px 0 4px">${bH}</p>${more.link ? `
<p style="${F}font-size:14px;margin:6px 0 0"><a href="${hesc(more.link[1])}" style="color:#1f5b78">${hesc(more.link[0])}</a></p>` : ''}${after ? `
<p style="${F}font-size:13px;line-height:1.5;margin:18px 0 0;color:#5f686c">${hesc(after)}</p>` : ''}
</td></tr></table>
<p style="${F}font-size:12px;line-height:1.5;color:#5f686c;max-width:520px;margin:14px auto 0">${hesc(foot)}${off ? ` <a href="${hesc(off)}" style="color:#5f686c">${hesc(mt(lang, 'off'))}</a>` : ''}</p>
</td></tr></table></body></html>`;
  const text = [subject, '', body, ...rows.map(([l, v]) => l + ': ' + v), '', ...btns.map(([t, u]) => t + ': ' + u), ...(more.link ? [more.link[0] + ': ' + more.link[1]] : []),
    ...(after ? ['', after] : []), '', foot, ...(off ? [mt(lang, 'off') + ': ' + off] : [])].join('\n');
  return { subject, html, text };
}
async function deliver(m, key) { // -> [status, info]; never throws
  try {
    if (STAGING) { // a test copy: the email is kept for the checks, never sent
      await sql`insert into raised.mails (id, rcpt, subject, text, html) values (${key}, ${m.to}, ${m.subject}, ${m.text}, ${m.html})`;
      return ['sent', 'staging: kept, not sent'];
    }
    const signal = AbortSignal.timeout(8000);
    if (MAIL.resend && MAIL.from) {
      const r = await fetch('https://api.resend.com/emails', { method: 'POST', signal, headers: { Authorization: 'Bearer ' + MAIL.resend, 'Content-Type': 'application/json', 'User-Agent': 'raised-directory/1.0', 'Idempotency-Key': 'raised-' + key },
        body: JSON.stringify({ from: MAIL.from, to: [m.to], subject: m.subject, html: m.html, text: m.text }) });
      return [r.ok ? 'sent' : 'failed', 'resend ' + r.status];
    }
    if (MAIL.brevo && MAIL.from) {
      const f = MAIL.from.match(/^\s*(.*?)\s*<([^>]+)>\s*$/);
      const r = await fetch('https://api.brevo.com/v3/smtp/email', { method: 'POST', signal, headers: { 'api-key': MAIL.brevo, 'Content-Type': 'application/json', accept: 'application/json' },
        body: JSON.stringify({ sender: f ? { name: f[1] || 'MeetFund', email: f[2] } : { name: 'MeetFund', email: MAIL.from.trim() }, to: [{ email: m.to }], subject: m.subject, htmlContent: m.html, textContent: m.text }) });
      return [r.ok ? 'sent' : 'failed', 'brevo ' + r.status];
    }
    if (MAIL.hook) {
      // the hook may answer {ok, error} (scripts/mail-hook.gs, a Google Apps Script that sends through Gmail: its answer comes after a redirect)
      const r = await fetch(MAIL.hook, { method: 'POST', signal: AbortSignal.timeout(12000), headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ key: hookKey(), name: 'MeetFund', to: m.to, subject: m.subject, html: m.html, text: m.text }) });
      let j = null; try { j = JSON.parse(await r.text()); } catch (_) { /* a hook that answers plain text */ }
      const sent = r.ok && (!j || typeof j !== 'object' || j.ok !== false);
      return [sent ? 'sent' : 'failed', 'hook ' + r.status + (j && j.error ? ' ' + String(j.error).slice(0, 60) : '')];
    }
    return ['skipped', 'no sender configured'];
  } catch (e) { return ['failed', String((e && e.message) || e).slice(0, 120)]; }
}
// hand the notice to the sender and write it to the log; returns what happened: sent | skipped | failed | error.
// skip: why it must not go out (opted out, unconfirmed). One address receives at most MAX_MAIL_DAY a day, two of them welcome or confirmation.
async function notify(kind, ref, rcpt, to, lang, m, skip) {
  let status = 'error';
  try {
    const id = randomBytes(9).toString('hex'), ah = to ? sha(SALT + '|mail|' + to).slice(0, 24) : '';
    let st, info;
    if (skip) [st, info] = ['skipped', skip];
    else if (!to) [st, info] = ['skipped', 'no address'];
    else if (!STAGING && RESERVED.test(to.split('@')[1] || '')) [st, info] = ['skipped', 'reserved domain'];
    else {
      const [{ n, w, rc }] = await sql`select count(*)::int as n, (count(*) filter (where kind in ('welcome', 'confirm')))::int as w, (count(*) filter (where kind = 'recover'))::int as rc
        from raised.outbox where ah = ${ah} and status = 'sent' and created > now() - interval '1 day'`;
      if (n >= MAX_MAIL_DAY || ((kind === 'welcome' || kind === 'confirm') && w >= 2) || (kind === 'recover' && rc >= MAX_RECOVER_DAY)) [st, info] = ['skipped', 'daily cap'];
      else [st, info] = await deliver({ ...m, to }, id);
    }
    await sql`insert into raised.outbox (id, kind, ref, rcpt, lang, subject, status, info, ah) values (${id}, ${kind}, ${ref}, ${rcpt}, ${lang}, ${m.subject}, ${st}, ${info}, ${ah})`;
    status = st;
    if (Math.random() < 0.1) await sql`delete from raised.outbox where created < now() - interval '90 days'`;
  } catch (e) { console.error('notify', e); }
  return status;
}
// a notice never breaks the operation that caused it
const noticed = async f => { try { return await f(); } catch (e) { console.error('notice', e); return 'error'; } };
const offUrl = (lang, who, id) => page(lang, '#nomail-' + who + '-' + id + '.' + msig(who, id));
const why = d => d.nomail ? 'opted out' : !confirmed(d) ? 'unconfirmed' : '';
async function noticeRequest(reqId, v, s) { // to the investor: a startup asks for contact. Accept and Decline open the site, which asks once more
  const lang = v.data.lang || 'en';
  const meta = [said(lang, s.data.stage), said(lang, s.data.sector), land(lang, s.data.country)].filter(Boolean).join(' · ');
  const base = '#rq-i-' + v.id + '.' + dkey('i', v.id, v.kv) + '.' + reqId + '.';
  return await notify('request', reqId, 'i:' + v.id, v.data.email, lang,
    compose(lang, 'req', { s: s.data.name, m: meta }, '', offUrl(lang, 'i', v.id), '', {
      btns: [[mt(lang, 'req.a'), page(lang, base + 'a'), 'p'], [mt(lang, 'req.d'), page(lang, base + 'd'), 's']],
      link: [mt(lang, 'req.c'), page(lang, '#in-i-' + v.id + '.' + dkey('i', v.id, v.kv))] }), why(v.data));
}
// how to reach an investor, as lines of an email: only what the investor chose to give
const contactRows = (lang, d) => [
  ...(d.email ? [[mt(lang, 'k.email'), d.email, 'mailto:' + d.email]] : []),
  ...(d.calendar ? [[mt(lang, 'k.calendar'), d.calendar, d.calendar]] : []),
  ...(d.linkedin ? [[mt(lang, 'k.linkedin'), d.linkedin, d.linkedin]] : [])];
async function noticeAccepted(reqId, v, s) { // to the founder: the investor said yes, with how to reach them
  const lang = s.data.lang || 'en';
  const who = v.data.firm ? v.data.name + ' (' + v.data.firm + ')' : v.data.name;
  return await notify('accepted', reqId, 's:' + s.id, s.data.email, lang,
    compose(lang, 'acc', { i: who, s: s.data.name }, page(lang, '#in-s-' + s.id + '.' + dkey('s', s.id, s.kv)), offUrl(lang, 's', s.id), '',
      { rows: contactRows(lang, v.data) }), why(s.data));
}
async function noticeDeclined(reqId, v, s) { // to the founder: a neutral word that the investor will not go on
  const lang = s.data.lang || 'en';
  const who = v.data.firm ? v.data.name + ' (' + v.data.firm + ')' : v.data.name;
  return await notify('declined', reqId, 's:' + s.id, s.data.email, lang,
    compose(lang, 'dec', { i: who, s: s.data.name }, page(lang, '#in-s-' + s.id + '.' + dkey('s', s.id, s.kv)), offUrl(lang, 's', s.id), ''), why(s.data));
}
async function noticeWelcome(who, id, d, token) { // on publishing: the private link, which also confirms the address
  const lang = d.lang || 'en';
  return await notify('welcome', id, who + ':' + id, d.email, lang,
    compose(lang, 'wel', {}, page(lang, '#in-' + who + '-' + id + '.' + token + '.' + csig(who, id, d.email)), '', mt(lang, 'not')), '');
}
async function noticeRecover(to, rows, lang) { // every profile with this address, one button each. Names only when the address was confirmed
  const exp = Math.floor(Date.now() / 60e3) + RECOVER_MIN;
  const btns = rows.map(r => {
    const label = rows.length === 1 ? mt(lang, 'rec.c') : mt(lang, r.who === 'i' ? 'rec.i' : 'rec.st') + (confirmed(r.data) && r.data.name ? ': ' + r.data.name : '');
    return [label, page(lang, '#rc-' + r.who + '-' + r.id + '.' + exp + '.' + rsig(r.who, r.id, r.kv, exp, to)), 'p'];
  });
  return await notify('recover', rows.map(r => r.who + ':' + r.id).join(',').slice(0, 200), rows.length === 1 ? rows[0].who + ':' + rows[0].id : 'rc', to, lang,
    compose(lang, 'rec', {}, '', '', '', { btns }), '');
}
async function noticeConfirm(who, r, d) { // the owner gave a new address: a link to confirm it
  const lang = d.lang || 'en';
  return await notify('confirm', r.id, who + ':' + r.id, d.email, lang,
    compose(lang, 'cnf', {}, page(lang, '#in-' + who + '-' + r.id + '.' + dkey(who, r.id, r.kv) + '.' + csig(who, r.id, d.email)), '', mt(lang, 'not')), '');
}

// ---- the database. Changes to its shape run once, when the stored version is older than this one.
const SCHEMA = 3;
let ready = null;
function init() {
  ready = ready || (async () => {
    await sql`create schema if not exists raised`;
    await sql`create table if not exists raised.meta (k text primary key, v text not null)`;
    const [m] = await sql`select v from raised.meta where k = 'schema'`;
    if (!m || Number(m.v) < SCHEMA) await sql.begin(async tx => {
      await tx`select pg_advisory_xact_lock(727170)`;
      await tx`create table if not exists raised.listings (
        id text primary key, data jsonb not null, th text not null, ih text not null, host text not null,
        status text not null default 'live', reports text[] not null default '{}',
        created timestamptz not null default now(), updated timestamptz not null default now())`;
      await tx`create unique index if not exists listings_host on raised.listings (host)`;
      await tx`create index if not exists listings_created on raised.listings (created)`;
      await tx`create table if not exists raised.investors (
        id text primary key, data jsonb not null, th text not null, ih text not null,
        status text not null default 'live', reports text[] not null default '{}',
        created timestamptz not null default now(), updated timestamptz not null default now())`;
      await tx`create index if not exists investors_created on raised.investors (created)`;
      await tx`create table if not exists raised.requests (
        id text primary key, investor text not null, startup text not null, message text not null default '',
        status text not null default 'pending', created timestamptz not null default now(), decided timestamptz)`;
      await tx`create unique index if not exists requests_pair on raised.requests (investor, startup)`;
      await tx`create index if not exists requests_startup on raised.requests (startup, created)`;
      // gsub: the Google account a profile is tied to (its id at Google, never shown) · kv: the version of its keys
      await tx`alter table raised.listings drop column if exists sess`;
      await tx`alter table raised.investors drop column if exists sess`;
      await tx`alter table raised.listings add column if not exists gsub text`;
      await tx`alter table raised.investors add column if not exists gsub text`;
      await tx`alter table raised.listings add column if not exists kv integer not null default 0`;
      await tx`alter table raised.investors add column if not exists kv integer not null default 0`;
      await tx`create index if not exists listings_gsub on raised.listings (gsub) where gsub is not null`;
      await tx`create index if not exists investors_gsub on raised.investors (gsub) where gsub is not null`;
      await tx`create table if not exists raised.outbox (
        id text primary key, kind text not null, ref text not null, rcpt text not null, lang text not null, subject text not null,
        status text not null, info text not null default '', created timestamptz not null default now())`;
      await tx`alter table raised.outbox add column if not exists ah text not null default ''`;
      await tx`create index if not exists outbox_created on raised.outbox (created)`;
      await tx`create index if not exists outbox_ah on raised.outbox (ah, created)`;
      // what one connection did and when, to count it per day (reports, emails asked for, admin attempts); kept two days
      await tx`create table if not exists raised.hits (ih text not null, what text not null, created timestamptz not null default now())`;
      await tx`create index if not exists hits_ih on raised.hits (ih, what, created)`;
      await tx`create index if not exists hits_created on raised.hits (created)`;
      // a listing's logo, fetched by the server from the site's own icon
      await tx`create table if not exists raised.logos (id text primary key, ct text not null, img bytea not null, updated timestamptz not null default now())`;
      await tx`revoke all on schema raised from anon, authenticated`;
      await tx`insert into raised.meta (k, v) values ('schema', ${String(SCHEMA)}) on conflict (k) do update set v = excluded.v`;
    });
    // the test copy keeps the emails it would have sent
    if (STAGING) await sql`create table if not exists raised.mails (id text primary key, rcpt text not null, subject text not null, text text not null, html text not null, created timestamptz not null default now())`;
    await sql`insert into raised.meta (k, v) values ('ksec', ${randomBytes(32).toString('hex')}), ('salt', ${randomBytes(16).toString('hex')}) on conflict (k) do nothing`;
    const kv = Object.fromEntries((await sql`select k, v from raised.meta where k in ('ksec', 'salt')`).map(r => [r.k, r.v]));
    KSEC = Deno.env.get('RAISED_KEY_SECRET') || kv.ksec;
    SALT = Deno.env.get('RAISED_IP_SALT') || kv.salt;
    if (!KSEC || !SALT) throw new Error('secrets missing');
  })().catch(e => { ready = null; throw e; });
  return ready;
}
const row = (r, keys = PUBLIC) => pub({ ...r.data, dv: dvOf(r.data), id: r.id, created: new Date(r.created).toISOString(), updated: new Date(r.updated).toISOString() }, keys);
const irow = r => row(r, IPUBLIC);
const ifull = r => row(r, IFULL);
const iso = d => d ? new Date(d).toISOString() : null;
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS', 'Access-Control-Allow-Headers': 'content-type, authorization, apikey, x-client-info', 'Access-Control-Max-Age': '86400' };
const json = (status, obj, extra = {}) => new Response(JSON.stringify(obj), { status, headers: { ...CORS, 'Content-Type': 'application/json; charset=utf-8', ...extra } });
// work that may finish after the answer has gone
const later = p => { try { EdgeRuntime.waitUntil(p); } catch { /* not on this runtime: it simply runs on */ } return p; };
// the public list, kept for a few seconds so a loop of requests reads memory, not the database; a write here drops it
let LIST = { at: 0, body: '' };
// the logs keep what the privacy policy says: email log 90 days, action log 2 days. Checked at most once an hour per instance, after the answer
let PURGED = 0;
const purge = () => {
  if (Date.now() - PURGED < 3600e3) return;
  PURGED = Date.now();
  later((async () => {
    try {
      await sql`delete from raised.outbox where created < now() - interval '90 days'`;
      await sql`delete from raised.hits where created < now() - interval '2 days'`;
    } catch (e) { PURGED = 0; console.error('purge', e); }
  })());
};
const FAV = 'https://t3.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&size=128&url=https://';
// A listing's logo: the server asks for the site's icon once and keeps it, so a visitor's browser never asks a third party for it.
// The icon service answers an unknown site with its default globe and status 404: then there is no logo, and the page shows initials.
async function storeLogo(id, h) {
  try {
    let ct = '', img = null;
    if (h) {
      const r = await fetch(FAV + encodeURIComponent(h), { signal: AbortSignal.timeout(6000), headers: { 'User-Agent': 'raised-directory/1.0' } });
      ct = (r.headers.get('content-type') || '').split(';')[0].trim().toLowerCase();
      const buf = new Uint8Array(await r.arrayBuffer());
      if (r.ok && /^image\/(png|jpeg|webp|gif)$/.test(ct) && buf.length > 100 && buf.length < 100000) img = Buffer.from(buf);
    }
    if (img) await sql`insert into raised.logos (id, ct, img) values (${id}, ${ct}, ${img}) on conflict (id) do update set ct = excluded.ct, img = excluded.img, updated = now()`;
    else await sql`delete from raised.logos where id = ${id}`;
    await sql`update raised.listings set data = data || ${sql.json({ lg: !!img })}::jsonb where id = ${id}`;
    LIST.at = 0;
  } catch (e) { console.error('logo', e); }
}

Deno.serve(async req => {
  if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
  try {
    await init();
    purge();
    if (req.method === 'GET') {
      const q = new URL(req.url).searchParams, lid = q.get('logo');
      if (STAGING && q.get('mails') != null) { // the test copy: the emails kept for a test address
        const a = String(q.get('mails')).toLowerCase();
        if (!/@example\.(com|net|org)$/.test(a)) throw new Fail('not_found', null, 404);
        return json(200, { mails: await sql`select rcpt, subject, text, html, created from raised.mails where rcpt = ${a} order by created desc limit 20` });
      }
      if (lid != null) {
        const [l] = /^[a-z0-9]{4,12}$/.test(lid) ? await sql`select ct, img from raised.logos where id = ${lid}` : [];
        if (!l) return new Response(null, { status: 404, headers: { ...CORS, 'Cache-Control': 'public, max-age=600' } });
        return new Response(l.img, { status: 200, headers: { ...CORS, 'Content-Type': l.ct, 'Cache-Control': 'public, max-age=86400',
          'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'none'" } });
      }
      if (!LIST.body || Date.now() - LIST.at > (q.has('fresh') ? 1e3 : 15e3)) {
        const rows = await sql`select id, data, created, updated from raised.listings where status = 'live' order by created desc limit 500`;
        const inv = await sql`select id, data, created, updated from raised.investors where status = 'live' order by created desc limit 500`;
        LIST = { at: Date.now(), body: JSON.stringify({ updated: new Date().toISOString(), mail: mailOn(), gid: GID, startups: rows.map(r => row(r)), investors: inv.map(irow) }) };
      }
      return new Response(LIST.body, { status: 200, headers: { ...CORS, 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'public, max-age=30' } });
    }
    if (req.method !== 'POST') throw new Fail('method', null, 405);
    if (!ORIGINS.has(req.headers.get('origin') || '')) throw new Fail('origin', null, 403);
    if (Number(req.headers.get('content-length') || 0) > 12000) throw new Fail('too_large');
    const raw = await req.text();
    if (raw.length > 12000) throw new Fail('too_large');
    const b = JSON.parse(raw || '{}');
    if (!b || typeof b !== 'object') throw new Fail('invalid');
    // the visitor's address as Cloudflare saw it: CF-Connecting-IP, which a caller cannot set (Cloudflare refuses such a request)
    const ip = netOf(req.headers.get('cf-connecting-ip') || String(req.headers.get('x-forwarded-for') || '').split(',')[0]);
    const ih = sha(SALT + ip).slice(0, 16);
    // what one connection may do a number of times a day: false once it has done it max times
    const hit = async (what, max) => {
      const [{ n }] = await sql`select count(*)::int as n from raised.hits where ih = ${ih} and what = ${what} and created > now() - interval '1 day'`;
      if (n >= max) return false;
      await sql`insert into raised.hits (ih, what) values (${ih}, ${what})`;
      if (Math.random() < 0.05) await sql`delete from raised.hits where created < now() - interval '2 days'`;
      return true;
    };
    // each row says which kind it is, so its second key cannot be used on the other kind
    const one = async id => { const [r] = await sql`select * from raised.listings where id = ${String(id || '')}`; if (r) r.who = 's'; return r; };
    const newId = () => randomBytes(9).toString('base64url').replace(/[^a-zA-Z0-9]/g, '').slice(0, 8).toLowerCase();
    const ione = async id => { const [r] = await sql`select * from raised.investors where id = ${String(id || '')}`; if (r) r.who = 'i'; return r; };
    // the Google account behind a new profile, when the form came with a sign-in that still holds; without one the profile is simply not tied
    const gOf = async cred => { if (!GID || !cred) return null; try { return await gverify(cred, GID, gkeys); } catch (e) { console.error('google', e); return null; } };
    // opening the link of a welcome or confirmation email confirms the address it went to
    const confirmBy = async (r, code) => {
      if (!code || !r.data.email || confirmed(r.data) || !same(String(code), csig(r.who, r.id, r.data.email))) return;
      if (r.who === 'i') await sql`update raised.investors set data = data || ${sql.json({ mok: r.data.email })}::jsonb where id = ${r.id}`;
      else await sql`update raised.listings set data = data || ${sql.json({ mok: r.data.email })}::jsonb where id = ${r.id}`;
      r.data.mok = r.data.email; LIST.at = 0;
    };
    // a new profile created while signed in with Google: tied to that account; its address counts as confirmed when Google answers for it
    const gData = (g, d) => { if (g && g.sure && g.email === d.email) d.mok = d.email; if (g && g.hd) d.ghd = g.hd; return d; };

    if (b.op === 'admin') { // moderation, with the key in the function's secrets; investors with kind: 'investor'
      if (!(await hit('admin', 50))) throw new Fail('not_found', null, 404);
      const key = Deno.env.get('RAISED_ADMIN_KEY') || '';
      if (key.length < 24 || !same(sha(String(b.key || '')), sha(key))) throw new Fail('not_found', null, 404);
      const inv = b.kind === 'investor';
      if (b.action === 'list') {
        const rows = inv ? await sql`select * from raised.investors order by created desc` : await sql`select * from raised.listings order by created desc`;
        return json(200, { ok: true, [inv ? 'investors' : 'listings']: rows.map(r => ({ ...row(r, inv ? IFULL : SFULL), status: r.status, reports: r.reports.length })) });
      }
      const r = inv ? await ione(b.id) : await one(b.id);
      if (!r) throw new Fail('not_found', null, 404);
      if (b.action === 'hide') inv ? await sql`update raised.investors set status = 'hidden' where id = ${r.id}` : await sql`update raised.listings set status = 'hidden' where id = ${r.id}`;
      else if (b.action === 'show') inv ? await sql`update raised.investors set status = 'live', reports = '{}' where id = ${r.id}` : await sql`update raised.listings set status = 'live', reports = '{}' where id = ${r.id}`;
      else if (b.action === 'delete') {
        if (inv) { await sql`delete from raised.requests where investor = ${r.id}`; await sql`delete from raised.outbox where rcpt = ${'i:' + r.id}`; await sql`delete from raised.investors where id = ${r.id}`; }
        else { await sql`delete from raised.requests where startup = ${r.id}`; await sql`delete from raised.outbox where rcpt = ${'s:' + r.id}`; await sql`delete from raised.logos where id = ${r.id}`; await sql`delete from raised.listings where id = ${r.id}`; }
      } else throw new Fail('invalid', 'action');
      LIST.at = 0;
      return json(200, { ok: true });
    }

    if (b.kind === 'google') { // sign in with Google: the profiles tied to the account, each with the key that lets this device manage it
      if (b.op !== 'in') throw new Fail('invalid', 'op');
      if (!GID) throw new Fail('google_off', null, 503);
      const g = await gverify(b.credential, GID, gkeys);
      if (!g) throw new Fail('google', null, 401);
      // profiles this device already manages get tied to the account, unless another account holds them
      const tied = [];
      for (const o of (Array.isArray(b.own) ? b.own.slice(0, 4) : [])) {
        const who = o && (o.who === 'i' || o.who === 's') ? o.who : null;
        const r = who ? (who === 'i' ? await ione(o.id) : await one(o.id)) : null;
        if (!r || !owner(r, o.token)) continue;
        if (!r.gsub) {
          if (who === 'i') await sql`update raised.investors set gsub = ${g.sub} where id = ${r.id} and gsub is null`;
          else await sql`update raised.listings set gsub = ${g.sub} where id = ${r.id} and gsub is null`;
        }
        tied.push({ who, id: r.id, linked: !r.gsub || r.gsub === g.sub });
      }
      if (g.sure) {
        // Google answers for this address: the profiles that give it are this person's, and the address counts as confirmed
        await sql`update raised.investors set gsub = ${g.sub}, data = data || ${sql.json({ mok: g.email })}::jsonb where gsub is null and data->>'email' = ${g.email}`;
        await sql`update raised.listings set gsub = ${g.sub}, data = data || ${sql.json({ mok: g.email })}::jsonb where gsub is null and data->>'email' = ${g.email}`;
      }
      if (g.hd) {
        // a Workspace account of a company's own domain: the listing of that website is this account's, whoever published it
        await sql`update raised.listings set gsub = ${g.sub} where (host = ${g.hd} or host like ${'%.' + g.hd}) and gsub is distinct from ${g.sub}`;
        await sql`update raised.listings set data = data || ${sql.json({ ghd: g.hd })}::jsonb where gsub = ${g.sub}`;
        await sql`update raised.investors set data = data || ${sql.json({ ghd: g.hd })}::jsonb where gsub = ${g.sub}`;
      }
      LIST.at = 0;
      const iv = await sql`select id, kv, data from raised.investors where gsub = ${g.sub} order by created desc limit 10`;
      const st = await sql`select id, kv, data from raised.listings where gsub = ${g.sub} order by created desc limit 10`;
      return json(200, { ok: true, email: g.email, name: g.name, tied,
        profiles: [...iv.map(r => ({ who: 'i', id: r.id, name: r.data.name, token: dkey('i', r.id, r.kv) })), ...st.map(r => ({ who: 's', id: r.id, name: r.data.name, token: dkey('s', r.id, r.kv) }))] });
    }

    if (b.kind === 'mail') { // the link at the foot of every notice
      if (b.op !== 'off') throw new Fail('invalid', 'op');
      const who = b.who === 'i' ? 'i' : b.who === 's' ? 's' : null, id = String(b.id || '');
      if (!who || !same(String(b.sig || ''), msig(who, id))) throw new Fail('not_found', null, 404);
      if (who === 'i') await sql`update raised.investors set data = data || '{"nomail": true}'::jsonb where id = ${id}`;
      else await sql`update raised.listings set data = data || '{"nomail": true}'::jsonb where id = ${id}`;
      return json(200, { ok: true });
    }

    if (b.kind === 'recover') { // a lost private link: every profile with this address gets an email with a link that works for an hour
      if (b.op === 'send') {
        const to = line(b.email, 120).toLowerCase();
        if (!/^[^\s@<>"]+@[^\s@<>"]+\.[a-z]{2,}$/.test(to)) throw new Fail('invalid', 'email');
        if (!(await hit('recover', STAGING ? 100 : 5))) throw new Fail('rate', null, 429); // the test copy is asked many times a day
        const lang = LANGS.includes(b.lang) ? b.lang : 'en';
        const iv = await sql`select id, kv, data from raised.investors where data->>'email' = ${to} order by created desc limit 5`;
        const st = await sql`select id, kv, data from raised.listings where data->>'email' = ${to} order by created desc limit 5`;
        const rows = [...iv.map(r => ({ ...r, who: 'i' })), ...st.map(r => ({ ...r, who: 's' }))];
        // the same answer whether or not a profile uses the address, and the email goes out after it
        if (rows.length) later(noticed(() => noticeRecover(to, rows, lang)));
        return json(200, { ok: true });
      }
      if (b.op === 'redeem') { // the link of that email: answers the profile's key, and confirms the address it went to
        if (!(await hit('redeem', 30))) throw new Fail('rate', null, 429);
        const who = b.who === 'i' ? 'i' : b.who === 's' ? 's' : null, exp = Number(b.exp);
        const r = who === 'i' ? await ione(b.id) : who === 's' ? await one(b.id) : null;
        if (!r || !r.data.email || !Number.isInteger(exp) || !same(String(b.sig || ''), rsig(who, r.id, r.kv, exp, r.data.email))) throw new Fail('not_found', null, 404);
        if (exp < Date.now() / 60e3) throw new Fail('expired', null, 410);
        if (!confirmed(r.data)) {
          if (who === 'i') await sql`update raised.investors set data = data || ${sql.json({ mok: r.data.email })}::jsonb where id = ${r.id}`;
          else await sql`update raised.listings set data = data || ${sql.json({ mok: r.data.email })}::jsonb where id = ${r.id}`;
          LIST.at = 0;
        }
        return json(200, { ok: true, who, id: r.id, token: dkey(who, r.id, r.kv) });
      }
      throw new Fail('invalid', 'op');
    }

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
        return json(201, { ok: true, id, status: 'pending', notice: await noticed(() => noticeRequest(id, v, s)) });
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
            and (status = 'pending' or (status = 'declined' and ${to} = 'accepted')) returning id, status, startup`;
          if (!q) throw new Fail('not_found', null, 404);
          let notice = null; // the founder hears either way: the contact on a yes, a neutral word on a no
          const s = await one(q.startup);
          if (s) notice = await noticed(() => q.status === 'accepted' ? noticeAccepted(q.id, v, s) : noticeDeclined(q.id, v, s));
          return json(200, { ok: true, id: q.id, status: q.status, notice });
        }
        // the startups that asked, with the founder's address: they asked this investor for contact
        const rows = await sql`select q.id, q.startup, q.status, q.message, q.created, q.decided, l.data, l.created as lc, l.updated as lu from raised.requests q
          join raised.listings l on l.id = q.startup where q.investor = ${v.id} and l.status = 'live' order by q.created desc limit 300`;
        return json(200, { ok: true, requests: rows.map(q => ({ id: q.id, status: q.status, message: q.message, created: iso(q.created), decided: iso(q.decided),
          startup: row({ id: q.startup, data: q.data, created: q.lc, updated: q.lu }, SFULL) })) });
      }
      throw new Fail('invalid', 'op');
    }

    const inv = b.kind === 'investor';
    if (b.kind != null && !inv) throw new Fail('invalid', 'kind');
    const T = inv ? 'i' : 's', get1 = inv ? ione : one;

    if (b.op === 'create') {
      if (b.hp) return json(200, { ok: true, id: 'x', token: 'x' }); // honeypot filled: a bot
      if (!(Number(b.el) >= 4000)) throw new Fail('slow');
      if (b.consent !== true) throw new Fail('invalid', 'consent');
      const d = inv ? cleanInv(b) : clean(b);
      const g = await gOf(b.credential);
      gData(g, d);
      const token = randomBytes(24).toString('base64url');
      const id = newId(), h = host(d.website || '');
      await sql.begin(async tx => {
        if (inv) await tx`select pg_advisory_xact_lock(727173)`; else await tx`select pg_advisory_xact_lock(727172)`;
        // m: what this connection created today; hr: what everyone created in the last hour
        const [{ m, hr }] = inv
          ? await tx`select (count(*) filter (where ih = ${ih}))::int as m, (count(*) filter (where created > now() - interval '1 hour'))::int as hr from raised.investors where created > now() - interval '1 day'`
          : await tx`select (count(*) filter (where ih = ${ih}))::int as m, (count(*) filter (where created > now() - interval '1 hour'))::int as hr from raised.listings where created > now() - interval '1 day'`;
        if (m >= MAX_PER_IP_DAY || hr >= MAX_PER_HOUR) throw new Fail('rate', null, 429);
        if (inv) await tx`insert into raised.investors (id, data, th, ih, gsub) values (${id}, ${tx.json(d)}, ${sha(token)}, ${ih}, ${g ? g.sub : null})`;
        else {
          const dup = await tx`select 1 from raised.listings where host = ${h}`;
          if (dup.length) throw new Fail('duplicate', 'website', 409);
          await tx`insert into raised.listings (id, data, th, ih, host, gsub) values (${id}, ${tx.json(d)}, ${sha(token)}, ${ih}, ${h}, ${g ? g.sub : null})`;
        }
      });
      LIST.at = 0;
      if (!inv) later(storeLogo(id, h));
      return json(201, { ok: true, id, token, google: !!g, notice: await noticed(() => noticeWelcome(T, id, d, token)) });
    }
    if (b.op === 'report') { // reports from five different connections hide a profile; one connection's sixth report of the day changes nothing
      const r = await get1(b.id);
      if (!r) throw new Fail('not_found', null, 404);
      if (await hit('report', MAX_REPORTS_DAY)) {
        if (inv) {
          await sql`update raised.investors set reports = case when ${ih} = any(reports) or cardinality(reports) >= 50 then reports else array_append(reports, ${ih}) end where id = ${r.id}`;
          await sql`update raised.investors set status = 'hidden' where id = ${r.id} and status = 'live' and cardinality(reports) >= ${HIDE_AT}`;
        } else {
          await sql`update raised.listings set reports = case when ${ih} = any(reports) or cardinality(reports) >= 50 then reports else array_append(reports, ${ih}) end where id = ${r.id}`;
          await sql`update raised.listings set status = 'hidden' where id = ${r.id} and status = 'live' and cardinality(reports) >= ${HIDE_AT}`;
        }
        LIST.at = 0;
      }
      return json(200, { ok: true });
    }
    if (b.op === 'reveal') { // a founder's address, one listing at a time and a limited number a day
      if (inv) throw new Fail('invalid', 'op');
      const r = await one(b.id);
      if (!r || r.status !== 'live') throw new Fail('not_found', null, 404);
      if (!(await hit('reveal', MAX_REVEAL_DAY))) throw new Fail('rate', null, 429);
      return json(200, { ok: true, email: r.data.email || '' });
    }
    if (b.op === 'get' || b.op === 'update' || b.op === 'delete' || b.op === 'rekey') {
      const d = b.op === 'update' ? (inv ? cleanInv(b) : clean(b)) : null;
      const r = await get1(b.id);
      if (!r || !owner(r, b.token)) throw new Fail('not_found', null, 404);
      if (b.op === 'get') {
        await confirmBy(r, b.ok);
        const full = inv ? ifull(r) : row(r, SFULL);
        return json(200, { ok: true, [inv ? 'investor' : 'listing']: { ...full, status: r.status }, google: !!r.gsub, confirmed: confirmed(r.data) });
      }
      if (b.op === 'delete') {
        if (inv) { await sql`delete from raised.requests where investor = ${r.id}`; await sql`delete from raised.outbox where rcpt = ${'i:' + r.id}`; await sql`delete from raised.investors where id = ${r.id}`; }
        else { await sql`delete from raised.requests where startup = ${r.id}`; await sql`delete from raised.outbox where rcpt = ${'s:' + r.id}`; await sql`delete from raised.logos where id = ${r.id}`; await sql`delete from raised.listings where id = ${r.id}`; }
        await sql`delete from raised.outbox where kind = 'recover' and ref like ${'%' + T + ':' + r.id + '%'}`;
        LIST.at = 0;
        return json(200, { ok: true });
      }
      if (b.op === 'rekey') { // sign out everywhere: both keys change, the Google tie is undone, and this device gets the new key
        const token = randomBytes(24).toString('base64url');
        if (inv) await sql`update raised.investors set th = ${sha(token)}, kv = kv + 1, gsub = null where id = ${r.id}`;
        else await sql`update raised.listings set th = ${sha(token)}, kv = kv + 1, gsub = null where id = ${r.id}`;
        return json(200, { ok: true, token });
      }
      keep(r.data, d);
      const h = host(d.website || '');
      if (!inv) {
        const dup = await sql`select 1 from raised.listings where host = ${h} and id <> ${r.id}`;
        if (dup.length) throw new Fail('duplicate', 'website', 409);
      }
      const [u] = inv ? await sql`update raised.investors set data = ${sql.json(d)}, updated = now() where id = ${r.id} returning id, data, created, updated`
        : await sql`update raised.listings set data = ${sql.json(d)}, host = ${h}, updated = now() where id = ${r.id} returning id, data, created, updated`;
      LIST.at = 0;
      if (!inv && (h !== r.host || !r.data.lg)) later(storeLogo(r.id, h));
      const notice = d.email && d.email !== r.data.email && !confirmed(d) ? await noticed(() => noticeConfirm(T, r, d)) : null;
      return json(200, { ok: true, [inv ? 'investor' : 'listing']: inv ? ifull(u) : row(u, SFULL), confirmed: confirmed(d), notice });
    }
    throw new Fail('invalid', 'op');
  } catch (e) {
    if (e instanceof Fail) return json(e.status, { error: e.code, field: e.field || null });
    if (e instanceof SyntaxError) return json(400, { error: 'invalid', field: null });
    console.error(e);
    // the test copy says what went wrong; the real one never does
    return json(500, { error: 'generic', field: null, ...(STAGING ? { detail: String((e && e.message) || e).slice(0, 300) } : {}) });
  }
});
