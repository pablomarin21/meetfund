# Raised · European startup rounds

**https://pablomarin21.github.io/raised-europe/** · English, Español, Français, Deutsch, Italiano, Português

Every European startup funding round we can find, with who raised, how much, at what stage and from whom. Each round links to the article that reported it and, where the article links it, to the company's own site or release. You can:

- filter the rounds, or ask in a sentence in any of the six languages ("Series A rounds in the UK", "Rondas lideradas por Balderton Capital");
- see on a 3D globe which countries and cities raised the most;
- rank the most active investors and browse new venture funds;
- find **startups raising now**. Founders list their startup with a calendar link so investors can book a call. Listings are free and published by the founders themselves.

## How it is built

- `pipeline/fetch_new.py` reads the EU-Startups funding feed. Only metadata is kept in `data/articles.json`: title, link, date, tags, outbound links and the amounts quoted. Article text is never stored here.
- The facts of each article are read to a fixed schema (`pipeline/EXTRACT.md`) and checked by `pipeline/ingest.py`.
- `build.py` checks every amount and stage against the headline and article, merges investor spellings, drops duplicates, geocodes cities (OpenStreetMap Nominatim), and writes the static site to `docs/`.
- The "startups raising now" listings live behind a small API (`supabase/functions/raised-startups`).
- It updates every day: see `ROUTINE.md`.

Figures are as reported by the press and are not independently verified. Listings in "Raising now" are written by founders and are not checked: do your own diligence.

The 3D globe uses [globe.gl](https://github.com/vasturiano/globe.gl) (MIT). The map data comes from [world-atlas](https://github.com/topojson/world-atlas) (ISC, Natural Earth).
