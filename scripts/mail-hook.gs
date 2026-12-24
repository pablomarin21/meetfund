/* MeetFund · email notices sent through Gmail, free and with no domain of our own.
   A Google Apps Script web app: the directory API (supabase/functions/raised-startups) posts each notice here as JSON
   {key, name, to, subject, html, text} and this sends it from the Gmail account that deploys it. Gmail allows about 100 a day.

   Set up, once, signed in to the Gmail account the notices should come from:
   1. script.google.com > New project > replace the code with this file > Save.
   2. Deploy > New deployment > type: Web app. Execute as: Me. Who has access: Anyone. Deploy, then authorise.
      (Google warns that it has not verified the app: Advanced > Go to the project. It only asks to send email as you.)
   3. Copy the Web app URL (it ends in /exec) into the function's secrets in Supabase as MAIL_HOOK_URL.
   The first notice from the server sets the key this script accepts from then on; any other caller is turned away.
   To start over: Project Settings > Script Properties > delete KEY. */

function doPost(e) {
  var out = function (o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); };
  var b;
  try { b = JSON.parse(e.postData.contents); } catch (x) { return out({ ok: false, error: 'not json' }); }
  var key = String(b.key || '');
  if (key.length < 32) return out({ ok: false, error: 'key' });
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(10000)) return out({ ok: false, error: 'busy' });
  try {
    var props = PropertiesService.getScriptProperties(), known = props.getProperty('KEY');
    if (!known) props.setProperty('KEY', key);
    else if (known !== key) return out({ ok: false, error: 'key' });
    var to = String(b.to || '').trim();
    if (!/^[^\s@<>",;]+@[^\s@<>",;]+\.[a-z]{2,}$/i.test(to)) return out({ ok: false, error: 'address' });
    if (MailApp.getRemainingDailyQuota() < 1) return out({ ok: false, error: 'daily quota' });
    MailApp.sendEmail({ to: to, subject: String(b.subject || 'MeetFund').slice(0, 150), htmlBody: String(b.html || ''),
      body: String(b.text || ''), name: String(b.name || 'MeetFund').slice(0, 40) });
    return out({ ok: true });
  } catch (x) {
    return out({ ok: false, error: String((x && x.message) || x).slice(0, 120) });
  } finally {
    lock.releaseLock();
  }
}

// opening the URL in a browser only says it is there
function doGet() { return ContentService.createTextOutput('MeetFund mail hook: ready'); }
