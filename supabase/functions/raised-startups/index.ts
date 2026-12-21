// @ts-nocheck
// Raised · the directory API, a Supabase Edge Function: startups raising now and investors looking for startups.
// GET  .../functions/v1/raised-startups            -> public listings: {startups, investors}
// POST .../functions/v1/raised-startups {op: ...}   -> create | get | update | delete | report | admin
//      with kind: 'investor' the operation applies to an investor profile; without it, to a startup listing.
//      with kind: 'request': send | mine | inbox | decide. A startup asks an investor for contact; the investor accepts or declines.
//      An investor's contact details are never in the public listing: a startup receives them only once its request is accepted.
//      with kind: 'mail', op: 'off': the link at the foot of an email notice, which stops them for that profile.
//      with kind: 'google', op: 'in': sign in with a Google account. Answers with the profiles tied to it, each with a key for this device.
//      It is on only when GOOGLE_CLIENT_ID is set in the function's secrets; the public list then carries it as gid, for the page's button.
// Email notices (a new request, an accepted request, the private link on publishing) go out only when a sender is configured
// in the function's secrets (RESEND_API_KEY or BREVO_API_KEY with MAIL_FROM, or MAIL_HOOK_URL); each one is logged in raised.outbox.
// Bodies are text/plain JSON so browsers make a simple request (no preflight).
// Data lives in its own schema, raised, which the project's public API does not expose; only this function reads or writes it.
import postgres from 'npm:postgres@3.4.5';
import { createHash, createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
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

// A profile has two keys. The first is the private link its owner got on publishing; only its hash is stored.
// The second is worked out from a secret of the server: it goes in the links of the email notices and to a device that signs in with Google,
// so it is the same every time and none of them stops working when another one is issued.
// What signs them is never the database address: these values leave the server, and a weak password would make it guessable from them.
const KSEC = Deno.env.get('RAISED_KEY_SECRET') || Deno.env.get('SUPABASE_SERVICE_ROLE_KEY') || randomBytes(32).toString('hex');
const hmac = s => createHmac('sha256', KSEC).update(s).digest();
const dkey = (who, id) => hmac('key|' + who + '|' + id).toString('base64url');
const owner = (r, token) => !!r && typeof token === 'string' && token.length > 20
  && (same(sha(token), r.th) || ((r.who === 'i' || r.who === 's') && same(token, dkey(r.who, r.id))));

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
  // Google answers for the address only for Gmail and for Workspace accounts; for any other, the account is known by its id alone
  const sure = !!email && (email.endsWith('@gmail.com') || ((c.email_verified === true || c.email_verified === 'true') && !!c.hd));
  return { sub: c.sub, email, sure, name: line(c.name, 80) };
}

// ---- email notices
const SITE = (Deno.env.get('RAISED_SITE') || 'https://pablomarin21.github.io/raised/').replace(/\/*$/, '/');
const MAIL = { from: Deno.env.get('MAIL_FROM') || '', resend: Deno.env.get('RESEND_API_KEY') || '', brevo: Deno.env.get('BREVO_API_KEY') || '',
  hook: Deno.env.get('MAIL_HOOK_URL') || '', hookKey: Deno.env.get('MAIL_HOOK_KEY') || '' };
const mailOn = () => !!(((MAIL.resend || MAIL.brevo) && MAIL.from) || MAIL.hook);
const hesc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const msig = (who, id) => hmac('nomail|' + who + '|' + id).toString('hex').slice(0, 32);
const page = (lang, hash) => SITE + (lang === 'en' || !LANGS.includes(lang) ? '' : lang + '/') + hash;
const LI = Object.fromEntries(LANGS.map((l, i) => [l, i]));
const MT = { // en, es, fr, de, it, pt
  'req.s': ['{s} would like to reach you on Raised', '{s} quiere contactar contigo en Raised', '{s} souhaite vous contacter sur Raised', '{s} möchte Sie über Raised kontaktieren', '{s} vuole mettersi in contatto con te su Raised', '{s} quer entrar em contacto consigo na Raised'],
  'req.b': ['{s} ({m}) is asking for your contact details. You decide: if you accept, they receive them; if not, nothing happens.', '{s} ({m}) te pide tus datos de contacto. Tú decides: si aceptas, los recibe; si no, no pasa nada.', '{s} ({m}) demande vos coordonnées. C’est vous qui décidez : si vous acceptez, elle les reçoit ; sinon, rien ne se passe.', '{s} ({m}) bittet um Ihre Kontaktdaten. Sie entscheiden: Wenn Sie annehmen, erhält das Startup sie; wenn nicht, passiert nichts.', '{s} ({m}) chiede i tuoi dati di contatto. Decidi tu: se accetti, li riceve; altrimenti non succede nulla.', '{s} ({m}) pede os seus dados de contacto. A decisão é sua: se aceitar, recebe-os; se não, nada acontece.'],
  'req.n': ['Their note', 'Su nota', 'Son message', 'Die Nachricht', 'La sua nota', 'A nota'],
  'req.c': ['See the request', 'Ver la solicitud', 'Voir la demande', 'Anfrage ansehen', 'Vedi la richiesta', 'Ver o pedido'],
  'acc.s': ['{i} accepted your contact request', '{i} ha aceptado tu solicitud de contacto', '{i} a accepté votre demande de contact', '{i} hat Ihre Kontaktanfrage angenommen', '{i} ha accettato la tua richiesta di contatto', '{i} aceitou o seu pedido de contacto'],
  'acc.b': ['Good news: {i} accepted the request {s} sent on Raised. Their contact details are waiting for you.', 'Buenas noticias: {i} ha aceptado la solicitud que envió {s} en Raised. Sus datos de contacto ya te esperan.', 'Bonne nouvelle : {i} a accepté la demande envoyée par {s} sur Raised. Ses coordonnées vous attendent.', 'Gute Nachricht: {i} hat die Anfrage von {s} auf Raised angenommen. Die Kontaktdaten stehen für Sie bereit.', 'Buone notizie: {i} ha accettato la richiesta inviata da {s} su Raised. I suoi dati di contatto ti aspettano.', 'Boas notícias: {i} aceitou o pedido enviado por {s} na Raised. Os dados de contacto já estão à sua espera.'],
  'acc.c': ['See their contact details', 'Ver sus datos de contacto', 'Voir ses coordonnées', 'Kontaktdaten ansehen', 'Vedi i dati di contatto', 'Ver os dados de contacto'],
  'wel.s': ['Your Raised profile is live: keep this private link', 'Tu perfil en Raised ya está publicado: guarda este enlace privado', 'Votre profil Raised est en ligne : gardez ce lien privé', 'Ihr Raised-Profil ist online: Bewahren Sie diesen privaten Link auf', 'Il tuo profilo su Raised è online: conserva questo link privato', 'O seu perfil na Raised está publicado: guarde esta ligação privada'],
  'wel.b': ['{n} is now on Raised. This private link opens your profile from any device, to follow your requests, edit it or delete it. Keep it to yourself: whoever has it can manage the profile.', '{n} ya está en Raised. Este enlace privado abre tu perfil desde cualquier dispositivo, para seguir tus solicitudes, editarlo o borrarlo. No lo compartas: quien lo tenga puede gestionar el perfil.', '{n} est maintenant sur Raised. Ce lien privé ouvre votre profil depuis n’importe quel appareil, pour suivre vos demandes, le modifier ou le supprimer. Ne le partagez pas : toute personne qui le possède peut gérer le profil.', '{n} ist jetzt auf Raised. Dieser private Link öffnet Ihr Profil von jedem Gerät aus, um Anfragen zu verfolgen, es zu bearbeiten oder zu löschen. Geben Sie ihn nicht weiter: Wer ihn hat, kann das Profil verwalten.', '{n} è ora su Raised. Questo link privato apre il tuo profilo da qualsiasi dispositivo, per seguire le richieste, modificarlo o eliminarlo. Non condividerlo: chi lo possiede può gestire il profilo.', '{n} já está na Raised. Esta ligação privada abre o seu perfil a partir de qualquer dispositivo, para acompanhar os pedidos, editá-lo ou apagá-lo. Não a partilhe: quem a tiver pode gerir o perfil.'],
  'wel.c': ['Open my profile', 'Abrir mi perfil', 'Ouvrir mon profil', 'Mein Profil öffnen', 'Apri il mio profilo', 'Abrir o meu perfil'],
  'foot': ['You are receiving this because there is a profile with this address on Raised.', 'Recibes este aviso porque hay un perfil con esta dirección en Raised.', 'Vous recevez ce message parce qu’un profil utilise cette adresse sur Raised.', 'Sie erhalten diese Nachricht, weil es auf Raised ein Profil mit dieser Adresse gibt.', 'Ricevi questo avviso perché su Raised esiste un profilo con questo indirizzo.', 'Recebe este aviso porque existe um perfil com este endereço na Raised.'],
  'off': ['Stop these emails', 'No recibir más avisos', 'Ne plus recevoir ces messages', 'Keine Benachrichtigungen mehr', 'Non ricevere più avvisi', 'Deixar de receber avisos'],
};
const mt = (lang, k, vars = {}) => (MT[k][LI[lang] ?? 0] || MT[k][0]).replace(/\{(\w+)\}/g, (_, v) => vars[v] ?? '');
function compose(lang, k, vars, url, note, off) {
  const subject = mt(lang, k + '.s', vars).slice(0, 150), body = mt(lang, k + '.b', vars), cta = mt(lang, k + '.c'), foot = mt(lang, 'foot');
  const noteH = note ? `<p style="font-family:Helvetica,Arial,sans-serif;font-size:13px;margin:0 0 4px;color:#7a8286">${hesc(mt(lang, 'req.n'))}</p><p style="font-family:Helvetica,Arial,sans-serif;font-size:15px;line-height:1.5;margin:0 0 14px;padding:12px 14px;background:#f3ecdd;border-radius:10px;color:#1b2930;white-space:pre-wrap">${hesc(note)}</p>` : '';
  const html = `<!doctype html><html lang="${hesc(lang)}"><body style="margin:0;background:#f6f2e9;color:#1b2930"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f6f2e9"><tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#fffdf8;border:1px solid #e3dccb;border-radius:16px"><tr><td style="padding:28px">
<div style="font-family:Georgia,'Times New Roman',serif;font-size:20px;font-weight:700">Raised</div>
<h1 style="font-family:Georgia,'Times New Roman',serif;font-size:22px;line-height:1.25;margin:18px 0 10px;font-weight:600">${hesc(subject)}</h1>
<p style="font-family:Helvetica,Arial,sans-serif;font-size:15px;line-height:1.55;margin:0 0 14px;color:#3d4a50">${hesc(body)}</p>${noteH}
<p style="margin:22px 0 4px"><a href="${hesc(url)}" style="display:inline-block;background:#b84a2e;color:#ffffff;text-decoration:none;font-family:Helvetica,Arial,sans-serif;font-weight:700;font-size:15px;padding:12px 20px;border-radius:10px">${hesc(cta)}</a></p>
</td></tr></table>
<p style="font-family:Helvetica,Arial,sans-serif;font-size:12px;line-height:1.5;color:#7a8286;max-width:520px;margin:14px auto 0">${hesc(foot)}${off ? ` <a href="${hesc(off)}" style="color:#7a8286">${hesc(mt(lang, 'off'))}</a>` : ''}</p>
</td></tr></table></body></html>`;
  const text = [subject, '', body, ...(note ? ['', mt(lang, 'req.n') + ': ' + note] : []), '', cta + ': ' + url, '', foot, ...(off ? [mt(lang, 'off') + ': ' + off] : [])].join('\n');
  return { subject, html, text };
}
async function deliver(m, key) { // -> [status, info]; never throws
  try {
    const signal = AbortSignal.timeout(8000);
    if (MAIL.resend && MAIL.from) {
      const r = await fetch('https://api.resend.com/emails', { method: 'POST', signal, headers: { Authorization: 'Bearer ' + MAIL.resend, 'Content-Type': 'application/json', 'User-Agent': 'raised-directory/1.0', 'Idempotency-Key': 'raised-' + key },
        body: JSON.stringify({ from: MAIL.from, to: [m.to], subject: m.subject, html: m.html, text: m.text }) });
      return [r.ok ? 'sent' : 'failed', 'resend ' + r.status];
    }
    if (MAIL.brevo && MAIL.from) {
      const f = MAIL.from.match(/^\s*(.*?)\s*<([^>]+)>\s*$/);
      const r = await fetch('https://api.brevo.com/v3/smtp/email', { method: 'POST', signal, headers: { 'api-key': MAIL.brevo, 'Content-Type': 'application/json', accept: 'application/json' },
        body: JSON.stringify({ sender: f ? { name: f[1] || 'Raised', email: f[2] } : { name: 'Raised', email: MAIL.from.trim() }, to: [{ email: m.to }], subject: m.subject, htmlContent: m.html, textContent: m.text }) });
      return [r.ok ? 'sent' : 'failed', 'brevo ' + r.status];
    }
    if (MAIL.hook) {
      const r = await fetch(MAIL.hook, { method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: MAIL.hookKey, name: 'Raised', to: m.to, subject: m.subject, html: m.html, text: m.text }) });
      return [r.ok ? 'sent' : 'failed', 'hook ' + r.status];
    }
    return ['skipped', 'no sender configured'];
  } catch (e) { return ['failed', String((e && e.message) || e).slice(0, 120)]; }
}
// hand the notice to the sender and write it to the log; returns what happened: sent | skipped | failed | error
async function notify(kind, ref, rcpt, to, lang, m, optedOut) {
  let status = 'error';
  try {
    const id = randomBytes(9).toString('hex');
    const [st, info] = optedOut ? ['skipped', 'opted out'] : !to ? ['skipped', 'no address'] : await deliver({ ...m, to }, id);
    await sql`insert into raised.outbox (id, kind, ref, rcpt, lang, subject, status, info) values (${id}, ${kind}, ${ref}, ${rcpt}, ${lang}, ${m.subject}, ${st}, ${info})`;
    status = st;
    await sql`delete from raised.outbox where created < now() - interval '90 days'`;
  } catch (e) { console.error('notify', e); }
  return status;
}
// a notice never breaks the operation that caused it
const noticed = async f => { try { return await f(); } catch (e) { console.error('notice', e); return 'error'; } };
const offUrl = (lang, who, id) => page(lang, '#nomail-' + who + '-' + id + '.' + msig(who, id));
async function noticeRequest(reqId, v, s, msg) { // to the investor: a startup asks for contact
  const lang = v.data.lang || 'en', out = !!v.data.nomail;
  const url = out ? '' : page(lang, '#in-i-' + v.id + '.' + dkey('i', v.id));
  const meta = [s.data.stage, s.data.sector, s.data.country].filter(Boolean).join(' · ');
  return await notify('request', reqId, 'i:' + v.id, v.data.email, lang, compose(lang, 'req', { s: s.data.name, m: meta }, url, msg, offUrl(lang, 'i', v.id)), out);
}
async function noticeAccepted(reqId, v, s) { // to the founder: the investor said yes
  const lang = s.data.lang || 'en', out = !!s.data.nomail;
  const url = out ? '' : page(lang, '#in-s-' + s.id + '.' + dkey('s', s.id));
  const who = v.data.firm ? v.data.name + ' (' + v.data.firm + ')' : v.data.name;
  return await notify('accepted', reqId, 's:' + s.id, s.data.email, lang, compose(lang, 'acc', { i: who, s: s.data.name }, url, '', offUrl(lang, 's', s.id)), out);
}
async function noticeWelcome(who, id, d, token) { // on publishing: the private link, so the profile can be reached again
  const lang = d.lang || 'en';
  return await notify('welcome', id, who + ':' + id, d.email, lang, compose(lang, 'wel', { n: d.name }, page(lang, '#in-' + who + '-' + id + '.' + token), '', ''), false);
}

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
    // gsub: the Google account a profile is tied to (its id at Google, never shown). sess held keys issued one by one; nothing uses it now.
    await sql`alter table raised.listings drop column if exists sess`;
    await sql`alter table raised.investors drop column if exists sess`;
    await sql`alter table raised.listings add column if not exists gsub text`;
    await sql`alter table raised.investors add column if not exists gsub text`;
    await sql`create index if not exists listings_gsub on raised.listings (gsub) where gsub is not null`;
    await sql`create index if not exists investors_gsub on raised.investors (gsub) where gsub is not null`;
    await sql`create table if not exists raised.outbox (
      id text primary key, kind text not null, ref text not null, rcpt text not null, lang text not null, subject text not null,
      status text not null, info text not null default '', created timestamptz not null default now())`;
    await sql`create index if not exists outbox_created on raised.outbox (created)`;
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
      return json(200, { updated: new Date().toISOString(), mail: mailOn(), gid: GID, startups: rows.map(r => row(r)), investors: inv.map(irow) }, { 'Cache-Control': 'public, max-age=30' });
    }
    if (req.method !== 'POST') throw new Fail('method', null, 405);
    const raw = await req.text();
    if (raw.length > 12000) throw new Fail('too_large');
    const b = JSON.parse(raw || '{}');
    if (!b || typeof b !== 'object') throw new Fail('invalid');
    const ip = String(req.headers.get('x-forwarded-for') || req.headers.get('cf-connecting-ip') || '').split(',')[0].trim();
    const ih = sha(SALT + ip).slice(0, 16);
    // each row says which kind it is, so its second key cannot be used on the other kind
    const one = async id => { const [r] = await sql`select * from raised.listings where id = ${String(id || '')}`; if (r) r.who = 's'; return r; };
    const newId = () => randomBytes(9).toString('base64url').replace(/[^a-zA-Z0-9]/g, '').slice(0, 8).toLowerCase();
    const ione = async id => { const [r] = await sql`select * from raised.investors where id = ${String(id || '')}`; if (r) r.who = 'i'; return r; };
    // the Google account behind a new profile, when the form came with a sign-in that still holds; without one the profile is simply not tied
    const gsubOf = async cred => { if (!GID || !cred) return null; try { return ((await gverify(cred, GID, gkeys)) || {}).sub || null; } catch (e) { console.error('google', e); return null; } };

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
      // and so do profiles that give this address as theirs, when Google answers for it (Gmail and Workspace accounts)
      if (g.sure) {
        await sql`update raised.investors set gsub = ${g.sub} where gsub is null and data->>'email' = ${g.email}`;
        await sql`update raised.listings set gsub = ${g.sub} where gsub is null and data->>'email' = ${g.email}`;
      }
      const iv = await sql`select id, data from raised.investors where gsub = ${g.sub} order by created desc limit 3`;
      const st = await sql`select id, data from raised.listings where gsub = ${g.sub} order by created desc limit 3`;
      return json(200, { ok: true, email: g.email, name: g.name, tied,
        profiles: [...iv.map(r => ({ who: 'i', id: r.id, name: r.data.name, token: dkey('i', r.id) })), ...st.map(r => ({ who: 's', id: r.id, name: r.data.name, token: dkey('s', r.id) }))] });
    }

    if (b.kind === 'mail') { // the link at the foot of every notice
      if (b.op !== 'off') throw new Fail('invalid', 'op');
      const who = b.who === 'i' ? 'i' : b.who === 's' ? 's' : null, id = String(b.id || '');
      if (!who || !same(String(b.sig || ''), msig(who, id))) throw new Fail('not_found', null, 404);
      if (who === 'i') await sql`update raised.investors set data = data || '{"nomail": true}'::jsonb where id = ${id}`;
      else await sql`update raised.listings set data = data || '{"nomail": true}'::jsonb where id = ${id}`;
      return json(200, { ok: true });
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
        return json(201, { ok: true, id, status: 'pending', notice: await noticed(() => noticeRequest(id, v, s, msg)) });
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
          let notice = null; // only an acceptance is announced
          if (q.status === 'accepted') { const s = await one(q.startup); if (s) notice = await noticed(() => noticeAccepted(q.id, v, s)); }
          return json(200, { ok: true, id: q.id, status: q.status, notice });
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
        const gsub = await gsubOf(b.credential);
        const token = randomBytes(24).toString('base64url');
        const id = newId();
        await sql.begin(async tx => {
          await tx`select pg_advisory_xact_lock(727173)`;
          const [{ h }] = await tx`select count(*)::int as h from raised.investors where created > now() - interval '1 hour'`;
          if (h >= MAX_PER_HOUR) throw new Fail('rate', null, 429);
          const [{ n }] = await tx`select count(*)::int as n from raised.investors where ih = ${ih} and created > now() - interval '1 day'`;
          if (n >= MAX_PER_IP_DAY) throw new Fail('rate', null, 429);
          await tx`insert into raised.investors (id, data, th, ih, gsub) values (${id}, ${tx.json(d)}, ${sha(token)}, ${ih}, ${gsub})`;
        });
        return json(201, { ok: true, id, token, google: !!gsub, notice: await noticed(() => noticeWelcome('i', id, d, token)) });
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
        if (b.op === 'get') return json(200, { ok: true, investor: { ...ifull(r), status: r.status }, google: !!r.gsub });
        if (b.op === 'delete') { await sql`delete from raised.requests where investor = ${r.id}`; await sql`delete from raised.outbox where rcpt = ${'i:' + r.id}`; await sql`delete from raised.investors where id = ${r.id}`; return json(200, { ok: true }); }
        if (r.data.nomail) d.nomail = true;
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
      const gsub = await gsubOf(b.credential);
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
        await tx`insert into raised.listings (id, data, th, ih, host, gsub) values (${id}, ${tx.json(d)}, ${sha(token)}, ${ih}, ${host(d.website)}, ${gsub})`;
      });
      return json(201, { ok: true, id, token, google: !!gsub, notice: await noticed(() => noticeWelcome('s', id, d, token)) });
    }
    if (b.op === 'get') {
      const r = await one(b.id);
      if (!r || !owner(r, b.token)) throw new Fail('not_found', null, 404);
      return json(200, { ok: true, listing: { ...row(r), status: r.status }, google: !!r.gsub });
    }
    if (b.op === 'update') {
      const d = clean(b);
      const r = await one(b.id);
      if (!r || !owner(r, b.token)) throw new Fail('not_found', null, 404);
      const dup = await sql`select 1 from raised.listings where host = ${host(d.website)} and id <> ${r.id}`;
      if (dup.length) throw new Fail('duplicate', 'website', 409);
      if (r.data.nomail) d.nomail = true;
      const [u] = await sql`update raised.listings set data = ${sql.json(d)}, host = ${host(d.website)}, updated = now() where id = ${r.id} returning id, data, created, updated`;
      return json(200, { ok: true, listing: row(u) });
    }
    if (b.op === 'delete') {
      const r = await one(b.id);
      if (!r || !owner(r, b.token)) throw new Fail('not_found', null, 404);
      await sql`delete from raised.requests where startup = ${r.id}`;
      await sql`delete from raised.outbox where rcpt = ${'s:' + r.id}`;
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
      else if (b.action === 'delete') { await sql`delete from raised.requests where startup = ${r.id}`; await sql`delete from raised.outbox where rcpt = ${'s:' + r.id}`; await sql`delete from raised.listings where id = ${r.id}`; }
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
