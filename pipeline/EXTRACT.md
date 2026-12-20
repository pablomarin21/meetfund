# Reading a funding article

`pipeline/fetch_new.py` writes one line per new EU-Startups funding article to `work/new.jsonl`:
`{id, date, title, tags, links, text}`. For every line, write one object to `work/extracted_new.json`. The file is a JSON array with one object per article, in any order. Then run `python3 -I pipeline/ingest.py`. It refuses the file if anything breaks the rules below and says what to fix.

Read only what the article states. Never guess a figure, a city or an investor. Use `null` (or `[]`) when the article does not say. The article text stays in `work/`, which git ignores: do not copy sentences from it into anything that gets committed.

## The object

```json
{
  "id": 412,
  "kind": "round",
  "company": "Tandem Health",
  "city": "Stockholm",
  "country": "Sweden",
  "founded": 2023,
  "amount_eur": 86490000,
  "amount_text": "€86.49 million",
  "stage": "Series B",
  "lead_investors": ["Scaleup Europe Fund"],
  "investors": ["Scaleup Europe Fund", "Kinnevik", "Northzone"],
  "sector": "Health & medtech",
  "what": "Builds an AI medical assistant for European clinics.",
  "what_i18n": {
    "es": "Desarrolla un asistente médico con IA para clínicas europeas.",
    "fr": "Développe un assistant médical doté d'IA pour les cliniques européennes.",
    "de": "Entwickelt einen KI-Medizinassistenten für europäische Kliniken.",
    "it": "Sviluppa un assistente medico basato sull'IA per le cliniche europee.",
    "pt": "Desenvolve um assistente médico com IA para clínicas europeias."
  }
}
```

| field | rule |
|---|---|
| `id` | the article's id from `work/new.jsonl` |
| `kind` | `round`: a company raised equity, convertible or debt money. `fund`: a VC or investment fund announced, closed or launched; `amount_eur` is the fund size. `grant`: non-dilutive public money (EIC Accelerator, national grants). `other`: anything else, such as an acquisition, IPO, list, report, event or interview. For `other`, only `id` and `kind` matter; set the remaining fields to `null` or `[]`. |
| `company` | the company's name as the article writes it; for a fund, the fund or its manager |
| `city`, `country` | the headquarters. Use the English country name (`United Kingdom`, `Netherlands`, `Czechia`, `Germany`). Use `null` for the city if the article gives only a country. |
| `founded` | the year founded if the article states it, else `null` |
| `amount_eur` | the new money in this round, in euros, as a number (`86490000`). When the article converts another currency, use its euro figure. Never use a valuation, a total raised to date or a revenue figure. `null` if undisclosed. |
| `amount_text` | the amount as written (`€86.49 million`, `£20 million (about €23 million)`), else `null` |
| `stage` | one of `Pre-seed`, `Seed`, `Series A`, `Series B`, `Series C`, `Series D+` (D or later), `Growth` (late-stage money with no letter), `Debt` (the whole round is debt or venture debt), `Grant`, `Undisclosed`. An extension takes the stage it extends (a "Seed extension" is `Seed`). |
| `lead_investors` | investors the article says led or co-led the round |
| `investors` | every named investor, leads included. Leave out vague groups ("existing investors", "angel investors", "family offices"). Business angels named by person are fine. |
| `sector` | exactly one of: `AI & data`, `B2B software`, `Fintech`, `Health & medtech`, `Biotech & pharma`, `Energy & climate`, `Mobility & logistics`, `Defence & security`, `Cybersecurity`, `Space`, `Quantum & semiconductors`, `Robotics & hardware`, `Agrifood`, `Proptech & construction`, `Consumer & commerce`, `Edtech & HR`, `Legal & govtech`, `Industrial & materials`, `Other` |
| `what` | one plain English sentence, at most about 120 characters, on what the company makes or does. Write it in your own words. Leave out the amount and the word "raises". |
| `what_i18n` | the same sentence in `es` (Spain), `fr`, `de`, `it` and `pt` (Portugal), written naturally, brand names unchanged. Required unless `kind` is `other`. |

## Checks before you run ingest

- There is one object for every id in `work/new.jsonl`, and none for any other id.
- The articles' "Weekly funding round-up" never reaches this step: `fetch_new.py` skips it.
- If one article reports two rounds of different companies, keep the one in its title.
