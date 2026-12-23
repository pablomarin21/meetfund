# Daily update

`scripts/daily.sh` runs this every evening at 19:30 (Europe/Madrid) and writes to `work/daily.log`; launchd starts it (`com.raised-europe.daily`). By hand it is the same steps.

1. `python3 -I pipeline/fetch_new.py` reads every source in its `SOURCES` list and queues the new articles in `work/queue.jsonl`.
   A source seen before is read back to 10 days before its newest article; a new source back to `--since` (default 2026-09-14).
2. `scripts/extract.sh 2 20` has Claude (Haiku) read the queue in batches of about 20 articles, two at a time, following `pipeline/EXTRACT.md`.
   Each batch is checked by `python3 -I pipeline/ingest.py --slot <n>`; a refused batch goes back to the queue, and after a second refusal to `work/failed.jsonl`.
   It stops when the queue is empty or the week's plan usage reaches 79% (`CAP`); whatever is left is read on the next run.
3. `python3 -I build.py --geo 200`. New cities are geocoded, at most 200 a run.
   Then `python3 -I pipeline/investor_kinds.py` asks Claude (Haiku) whether each investor name not seen before is a business angel (one person),
   a network of angels or a firm, keeps the answer in `data/investor_kinds.json`, and the build runs again (`--geo 0`) if any name was new.
   The Investors view uses it for its Business angels filter and tag.
4. `python3 scripts/smoke.py` opens the built site in a headless browser before anything goes online: no script error, the rounds of the data
   on the page, none missing against the published version. If it does not pass, nothing is published: the day's files wait in `git stash`,
   the site stays as it was, and `work/daily.log` says why.
5. `git status` should show changes only under `data/` and `docs/`. Commit them and push to `main`. GitHub Pages publishes `docs/` within a few minutes.

Never commit anything from `work/`: it holds article text, which is not ours to publish.
