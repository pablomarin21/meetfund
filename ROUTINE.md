# Daily update

A cloud scheduled task runs this every evening (19:30, Europe/Madrid). By hand it is the same steps.

1. `python3 -I pipeline/fetch_new.py`. If it prints `0 new articles`, stop: there is nothing to commit.
2. Read `work/new.jsonl` and follow `pipeline/EXTRACT.md` to write `work/extracted_new.json`.
3. `python3 -I pipeline/ingest.py`. If it refuses, fix what it lists and run it again.
4. `python3 -I build.py`. If it lists cities without coordinates, add each to `data/geo_cities.json` as `"City|Country": [lat, lng]` (4 decimals) and run the build again.
5. `git status` should show changes only under `data/` and `docs/`. Commit them as `Daily update: <n> new rounds (<date>)` and push to `main`. GitHub Pages publishes `docs/` within a few minutes.

Never commit anything from `work/`: it holds article text, which is not ours to publish.
