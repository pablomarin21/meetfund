"""Moves articles between the extraction queue (work/queue.jsonl) and a slot's batch (work/new_<slot>.jsonl).
  python3 -I pipeline/batch.py take <slot> <size>   moves up to <size> articles into the slot (a "multi" round-up counts as 5); prints how many
  python3 -I pipeline/batch.py back <slot>          returns a refused batch to the end of the queue; after its 2nd refusal an article goes to work/failed.jsonl
  python3 -I pipeline/batch.py count                prints how many articles are queued
"""
import json, os, sys, time

WORK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'work')
Q = os.path.join(WORK, 'queue.jsonl')


def locked(fn):
    path = os.path.join(WORK, '.queue.lock')
    for _ in range(240):
        try:
            os.mkdir(path)
            break
        except FileExistsError:
            time.sleep(0.25)
    else:
        raise SystemExit('queue lock busy')
    try:
        return fn()
    finally:
        os.rmdir(path)


def read(p):
    return [json.loads(l) for l in open(p) if l.strip()] if os.path.exists(p) else []


def write(p, rows):
    with open(p, 'w') as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + '\n' for r in rows)


def take(slot, size):
    def go():
        out = os.path.join(WORK, f'new_{slot}.jsonl')
        if os.path.exists(out):
            return len(read(out))
        q = read(Q)
        got, w = [], 0
        while q and (not got or w + (5 if q[0].get('multi') else 1) <= size):
            r = q.pop(0); got.append(r); w += 5 if r.get('multi') else 1
        if got:
            write(out, got)
        write(Q, q)
        return len(got)
    return locked(go)


def back(slot):
    def go():
        p = os.path.join(WORK, f'new_{slot}.jsonl')
        rows = read(p)
        retry, failed = [], []
        for r in rows:
            r['tries'] = r.get('tries', 0) + 1
            (failed if r['tries'] >= 2 else retry).append(r)
        write(Q, read(Q) + retry)
        if failed:
            write(os.path.join(WORK, 'failed.jsonl'), read(os.path.join(WORK, 'failed.jsonl')) + failed)
        for f in (p, os.path.join(WORK, f'extracted_{slot}.json')):
            if os.path.exists(f):
                os.remove(f)
        return len(retry), len(failed)
    return locked(go)


if __name__ == '__main__':
    os.makedirs(WORK, exist_ok=True)
    cmd = sys.argv[1]
    if cmd == 'take':
        print(take(sys.argv[2], int(sys.argv[3])))
    elif cmd == 'back':
        print('returned %d, failed %d' % back(sys.argv[2]))
    else:
        print(len(read(Q)))
