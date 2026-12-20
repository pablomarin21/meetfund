# Daily update

`scripts/daily.sh` runs this every evening at 19:30 (Europe/Madrid) and writes to `work/daily.log`; launchd starts it (`com.raised-europe.daily`). By hand it is the same steps.

1. `python3 -I pipeline/fetch_new.py`. If it prints `0 new articles`, stop: there is nothing to commit.
   If it exits with `NETWORK:` (a sandbox that cannot reach eu-startups.com), read the feed with WebFetch instead:
   fetch `https://www.eu-startups.com/category/fundin/feed/` with the prompt *"This is an RSS feed. For each item, output one JSON object per line with: title, link, pubDate, categories (array), links (the href URLs inside content:encoded that are not eu-startups.com, max 6), and text (the facts of the first 3 paragraphs: company, city, amount, stage, every investor named, what the company does). Output only the JSON lines."*
   Save the lines to `work/feed.jsonl` and run `python3 -I pipeline/fetch_new.py --from work/feed.jsonl`. If it answers `MORE:`, fetch `...feed/?paged=2` (then 3) the same way, append the lines to the file, and run it again.
2. Read `work/new.jsonl` and follow `pipeline/EXTRACT.md` to write `work/extracted_new.json`.
3. `python3 -I pipeline/ingest.py`. If it refuses, fix what it lists and run it again.
4. `python3 -I build.py`. If it lists cities without coordinates, add each to `data/geo_cities.json` as `"City|Country": [lat, lng]` (4 decimals) and run the build again.
5. `git status` should show changes only under `data/` and `docs/`. Commit them as `Daily update: <n> new rounds (<date>)` and push to `main`. GitHub Pages publishes `docs/` within a few minutes.

Never commit anything from `work/`: it holds article text, which is not ours to publish.
