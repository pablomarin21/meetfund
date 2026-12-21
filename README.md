# Raised · Startup funding rounds worldwide

**https://pablomarin21.github.io/raised/** · English, Español, Français, Deutsch, Italiano, Português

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
- The "startups raising now" listings live behind a small API (`supabase/functions/raised-startups`).
- It updates every day: see `ROUTINE.md`.

Figures are as reported by the press and are not independently verified. Listings in "Raising now" are written by founders and are not checked: do your own diligence.

The 3D globe uses [globe.gl](https://github.com/vasturiano/globe.gl) (MIT). The map data comes from [world-atlas](https://github.com/topojson/world-atlas) (ISC, Natural Earth).
