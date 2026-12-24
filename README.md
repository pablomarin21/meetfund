# MeetFund · Where startups and investors meet, on top of the world's funding rounds

**https://pablomarin21.github.io/meetfund/** · English, Español, Français, Deutsch, Italiano, Português

Startup funding rounds from around the world, with who raised, how much, at what stage and from whom. Each round links to the article that reported it (every article, when several outlets reported it) and, where the article links it, to the company's own site or release. You can:

- filter the rounds by region, country, sector, stage and size, or ask in a sentence in any of the six languages ("Series A rounds in the United States", "Rondas seed en Latinoamérica");
- see on a 3D globe which countries and cities raised the most;
- rank the most active investors and browse new venture funds;
- find **startups raising now**. Founders list their startup with a calendar link so investors can book a call. Listings are free and published by the founders themselves.

## Sources

EU-Startups (Europe), El Referente (Spain), Maddyness (France), Startupticker (Switzerland), AlleyWatch, Crunchbase News and TechCrunch (United States and global), BetaKit (Canada), LatamList (Latin America), TechCabal (Africa), Wamda (Middle East), Inc42 and Entrackr (India) and Startup Daily (Australia), read from their public RSS feeds.

## How it is built

- `pipeline/fetch_new.py` reads the sources' feeds. Only metadata is kept in `data/articles.json`: title, link, date, tags, outbound links and the amounts quoted. Article text is never stored here: it waits in the git-ignored `work/queue.jsonl` until it has been read.
- `scripts/extract.sh` has Claude read the queued articles to a fixed schema (`pipeline/EXTRACT.md`), in batches; `pipeline/ingest.py` checks each batch before it is merged.
- `build.py` checks every amount against the amounts in the article, converts other currencies to euros at the ECB reference rate of the day (`pipeline/fx.py`, rates from the free Frankfurter API), merges investor spellings (`data/aliases.json`: the spellings of one firm, and look-alike names of different firms that are never merged; names that may still be one firm are listed in `data/duplicados.md` for a person to decide; `python3 -I scripts/test_aliases.py` checks it), merges a round reported by several sources, geocodes cities (OpenStreetMap Nominatim), and writes the static site to `docs/`.
- `pipeline/world.json` lists every country with its ISO codes and region.
- A round whose article gives no city takes it from another round of the same company or, failing that, from the company's own
  website: `pipeline/hq.py` reads its home page and the imprint, legal, privacy or contact page linked from it (robots.txt
  respected), looks for schema.org address data or a postal address of the round's country, and keeps only the city, the page
  and the date in `data/hq.json`. Such rounds carry `"cf": "co"` or `"cf": "web"`, and their page says the city is inferred.
- The home's first screen (the totals, the last seven days, the ticker and the top places) comes from `docs/home.json`, a few KB
  that `build.py` writes with the same figures the page works out from the whole base; it paints while `docs/rounds.json`
  (about 200 KB over the wire) is still on its way. The page asks for both from its head, and the texts of every language
  (`i18n.js`) no longer hold the first paint. A phone gets the 2k Earth texture; the globe loads when it comes into view.
- The "startups raising now" listings live behind a small API (`supabase/functions/raised-startups`).
- It updates every day: see `ROUTINE.md`.

## Checks

`python3 scripts/serve.py &` serves `docs/` on port 8772 the way GitHub Pages does; the checks below read it there.

- `python3 scripts/site_checks.py`: the whole site in a headless browser, about 690 checks (`ENGINE=webkit` for Safari's engine, `ONLY=C,D` for
  some sections, `JOBS=3` for how many run at once). The directory API is answered by the script: nothing is written anywhere.
- `python3 scripts/live_flow.py` and `python3 scripts/claim_flow.py`: a startup and an investor sign up, meet and get their emails, against
  the test copy of the API (`scripts/staging.sh` deploys it: its own tables, and no email leaves it). One after the other.
- `python3 -I scripts/test_rounds.py`, `test_aliases.py`, `test_words.py`, `test_domain.py`: the data and the build, without a browser.
- `python3 scripts/perf_home.py`: how fast the home opens on a phone over 4G.
- `python3 scripts/smoke.py`: the last look of the daily update before it goes online.

## The name

The site is MeetFund since 24 December 2026; before that it was called Raised. The first name is still in the places no reader sees, on
purpose: the API's address (`raised-startups`), its database schema and settings (`RAISED_…`), the evening job
(`com.raised-europe.daily`) and the keys a browser keeps (`raised-role`, `raised-mine`…; new ones would sign people out of their own
profiles). `python3 -I scripts/test_words.py` checks that no page, sharing card or email shows it. The repository
[pablomarin21/raised](https://github.com/pablomarin21/raised) holds nothing but the old address: every page there sends its reader to
the same page here, private links included.

## A domain of its own

One setting: `DOMAIN` in `build.py` (for example `DOMAIN = 'meetfund.app'`, without https or a slash). The build then writes every
canonical, hreflang, sitemap, robots, Open Graph and data address with it, the pages' own links, and `docs/CNAME` for GitHub
Pages; `scripts/indexnow.py`, `scripts/render_og.py` and `scripts/live_flow.py` read the same setting (`scripts/siteurl.py`).
`python3 -I scripts/test_domain.py` builds a copy with a test domain and checks that nothing still names the old address.
Done by hand, once:

1. DNS at the registrar: for the bare domain, four `A` records to GitHub Pages (185.199.108.153, 185.199.109.153,
   185.199.110.153, 185.199.111.153); for a subdomain (`www.`), a `CNAME` to `pablomarin21.github.io`.
2. GitHub, repository settings, Pages: the custom domain, then "Enforce HTTPS" once the certificate is issued.
   The old address keeps working: GitHub sends it to the new one.
3. Supabase, the API's secrets: `RAISED_SITE=https://<domain>/` (links in emails, and the origin allowed to write), and while
   the change settles `RAISED_ORIGINS=https://pablomarin21.github.io`.
4. Google Sign-In (if on): the new origin in the OAuth client's authorised JavaScript origins. The email sender's domain
   (Resend) can be the same domain.
5. Search Console and Bing Webmaster: add the new property and send the sitemap; IndexNow follows by itself.

Figures are as reported by the press and are not independently verified. Listings in "Raising now" are written by founders and are not checked: do your own diligence.

The 3D globe uses [globe.gl](https://github.com/vasturiano/globe.gl) (MIT). The map data comes from [world-atlas](https://github.com/topojson/world-atlas) (ISC, Natural Earth).
