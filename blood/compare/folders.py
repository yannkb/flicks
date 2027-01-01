#!/usr/bin/env python3
"""folders.py RUST BLOOD FILMS WORK SEED STEPS: two halves scan the same folders, which change between the steps. They say
what they did and found, and what is in their tables has to be the same, as SQLite reads it. They take turns with each
other's tables. FILMS is a folder of small films (`films.py`)."""
import collections, os, random, shutil, sqlite3, subprocess, sys

rust, blood, films, work, seed, steps = *(os.path.abspath(p) for p in sys.argv[1:5]), int(sys.argv[5]), int(sys.argv[6])
r = random.Random(seed)
subprocess.run(["chmod", "-R", "u+rwx", work], capture_output=True); shutil.rmtree(work, ignore_errors=True)
work = os.path.realpath(os.path.dirname(work)) + "/" + os.path.basename(work)
roots = [f"{work}/Films", f"{work}/Films/Shows", f"{work}/l'été 100%_"]
for d in roots: os.makedirs(d)
os.makedirs(f"{work}/away/Deep"); open(f"{work}/away/Secret.mkv", "wb").close()
sides = [(f"{work}/a.db", f"{work}/art-a"), (f"{work}/b.db", f"{work}/art-b")]
SOURCES = [f"{films}/{n}" for n in sorted(os.listdir(films))]
NAMES = ["Dune", "Heat (1995)", "Severance - S01E0{n}", "The Office S02E{n}E0{n}", "Amélie.2001.1080p", "Show/Season 0{n}/Show - S0{n}E01", "a/b/c/Blade Runner 2049 (2017)", "{{tmdb-{n}}}", "12 Monkeys", "Alien IMAX",
         "Show {n}/Season 1/e{n}", "日本 S01E0{n}", "x" * 120 + "{n}", ".hidden", "Extras/.hidden/Dune", "Dune Extended Cut", "e\u0301te\u0301 {n}", "L'Été [x]", "100%_{n}", "New\u00a0Film {n}", " blank {n} "]
EXTENSIONS = ["mkv", "mp4", "MKV", "webm", "m4v", "mov", "ts", "avi", "Ts", "txt", "srt", "mkv.part", "mkv", "mp4"]

def content():
    d = open(r.choice(SOURCES), "rb").read(); k = r.random()
    if k < .55: return d
    if k < .7: return d[:r.randrange(len(d) + 1)]
    if k < .74: return r.randbytes(r.choice([0, 3, 4, 11, 12, 700, 70000, 140000]))
    if k < .77: return b"RIFF" + r.randbytes(4) + r.choice([b"AVI ", b"WAVE"]) + r.randbytes(r.choice([0, 9, 2000]))
    d = bytearray(d)
    for _ in range(r.choice([1, 1, 3, 20])):
        if d: d[r.randrange(min(len(d), r.choice([64, 1000, len(d)])))] = r.choice([0, 255, r.randrange(256)])
    return bytes(d)

def everything(kind):
    out = []
    for top in {roots[0], roots[2]}:
        for d, dirs, files in os.walk(top): out += [f"{d}/{x}" for x in (files if kind == "file" else dirs)]
    return sorted(out)

def write(path):
    if any(os.path.islink(p) for p in (path, os.path.dirname(path))): return
    try: os.makedirs(os.path.dirname(path), exist_ok=True)
    except OSError: return
    if os.path.isdir(path): return
    with open(path, "wb") as f: f.write(content())
    if r.random() < .2:
        t = r.choice([0, 1, -5_000_000_001, 1_700_000_000_123_456_789, 4_000_000_000_999_999_999, 2_222_222_222_000_000_001]); os.utime(path, ns=(t, t))

def change():
    """One change, and the folder where it shows. What no one may open can't always be changed."""
    try: return change_one()
    except OSError: return roots[0]

def change_one():
    k, files, dirs = r.randrange(16), everything("file"), everything("dir")
    top = r.choice(roots)
    if k < 6 or not files or not dirs:
        p = f"{top}/{r.choice(NAMES).format(n=r.randrange(1, 9))}.{r.choice(EXTENSIONS)}"; write(p); return os.path.dirname(p)
    f, d = r.choice(files), r.choice(dirs)
    if d in roots: d = os.path.dirname(f)
    if k == 6: os.remove(f)
    elif k == 7: write(f)
    elif k == 8:
        n = f"{os.path.dirname(f)}/{r.choice(['Renamed', 'Aliens 1986', 'Show S03E0{n}']).format(n=r.randrange(9))}.mkv"; os.path.isdir(n) or os.rename(f, n)
    elif k == 9 and d not in roots: shutil.rmtree(d) if not os.path.islink(d) else os.remove(d); return os.path.dirname(d)
    elif k == 10: os.remove(f); os.symlink(r.choice([f"{work}/away/Secret.mkv", "gone.mkv", r.choice(SOURCES)]), f)
    elif k == 11 and d not in roots and not os.path.islink(d) and roots[1] not in d: shutil.rmtree(d); os.symlink(r.choice([f"{work}/away", "..", r.choice(dirs)]), d); return d
    elif k == 12 and not os.path.islink(f): os.utime(f, ns=(r.randrange(2**60),) * 2)
    elif k == 13 and not os.path.islink(f): os.chmod(f, r.choice([0o000, 0o644]))
    elif k == 14 and d not in roots and not os.path.islink(d): os.chmod(d, r.choice([0o000, 0o755, 0o755])); return d
    elif k == 15 and d not in roots and not os.path.islink(d):
        n = f"{r.choice([roots[0], roots[2]])}/Moved {r.randrange(5)}"; n.startswith(d) or os.path.lexists(n) or os.rename(d, n); return os.path.dirname(d)
    return os.path.dirname(f)

EDITS = ["UPDATE library_files SET manual_override=1, title='Edited', year=2002, season=3, tags='[\"A\",\"B é\"]', category='Anime' WHERE id%7={k}", "UPDATE library_files SET still='still-1.jpg', backdrop='still-1.jpg' WHERE id%5={k}",
         "UPDATE library_files SET matched=0 WHERE id%3={k}", "UPDATE library_files SET tags=NULL WHERE id={k}", "UPDATE library_files SET tags='[1]' WHERE id={k}", "UPDATE library_files SET tags='{{' WHERE id={k}", "UPDATE library_files SET tags='[]'",
         "UPDATE library_files SET width=99999999999, height=-1, season=70000, duration_ms=-4, size=-9 WHERE id%11={k}", "UPDATE library_files SET media_type='movie' WHERE id%4={k}", "UPDATE library_streams SET channels=-2, kind='x' WHERE file_id={k}",
         "UPDATE library_files SET keyframes=x'0102030405' WHERE id={k}", "DELETE FROM library_dirs WHERE rowid%4={k}", "UPDATE library_files SET root='/gone' WHERE id%9={k}", "ALTER TABLE library_files DROP COLUMN still",
         "ALTER TABLE library_files DROP COLUMN logo;ALTER TABLE library_files DROP COLUMN overview;ALTER TABLE library_files DROP COLUMN episode_title;ALTER TABLE library_files DROP COLUMN episode_overview", "ALTER TABLE library_files DROP COLUMN tags",
         "ALTER TABLE library_files DROP COLUMN media_type", "UPDATE library_files SET tmdb_id=NULL, matched=0 WHERE id%2=0"]

def dump(db):
    c = sqlite3.connect(db); c.text_factory = bytes; out = []
    assert c.execute("PRAGMA integrity_check").fetchall() == [(b"ok",)], db
    for t in ("library_files", "library_streams", "library_dirs"):
        names = sorted(x[1].decode() for x in c.execute(f"PRAGMA table_info({t})")); names = [n for n in names if n != "added_at"]
        out.append(names); out += sorted(c.execute(f"SELECT {','.join(names)} FROM {t}").fetchall(), key=repr)
    c.close(); return out

def run(program, side, script):
    with open(f"{work}/do", "w") as f: f.write(script)
    args = [program, *side] + ([f"{work}/do"] if program == blood else [])
    p = subprocess.run(args, stdin=open(f"{work}/do"), capture_output=True, timeout=600)
    return p.stdout + (b"" if p.returncode == 0 else b"!! %d %s" % (p.returncode, p.stderr[-500:]))

def fail(step, why, a, b):
    print(f"seed {seed} step {step}: {why}"); a, b = (x if isinstance(x, list) else x.split(b"\n") for x in (a, b))
    for x, y in zip(a, b):
        if x != y: print(" rust ", str(x)[:600]); print(" blood", str(y)[:600]); break
    else: print(" lengths", len(a), len(b), str((a + b)[min(len(a), len(b))])[:300])
    sys.exit(1)

lines, seen = 0, collections.Counter()
for _ in range(r.choice([25, 120])): change()
for step in range(steps):
    script = ["migrate"] if step % 4 == 0 else []
    places = [change() for _ in range(r.choice([0, 1, 2, 8]))]
    k = r.randrange(8)
    if k < 3: script.append("\t".join(["scan", r.choice(roots + [roots[0].upper(), f"{work}/nothing", roots[1] + "/../Shows/"])]))
    elif k < 5: script.append("match\t" + r.choice(roots))
    elif k < 7:
        some = r.sample(roots, r.choice([1, 2, 3])); script.append("\t".join(["changed", str(len(some)), *some, *places, *r.choice([[], [f"{roots[0]}/gone", "/", f"{roots[0]}x"]])]))
    else: script.append("\t".join(["retain", *r.sample(roots, r.choice([1, 2, 3, 3]))]))
    for p in r.sample(places, min(2, len(places))): script.append(f"resolve\t{r.choice(roots)}\t{p}")
    script.append("items\t%d" % r.choice([20, 90, 400])); script = "\n".join(script) + "\n"
    if step and r.random() < .5:
        sql = r.choice(EDITS).format(k=r.randrange(1, 12))
        for db, _ in sides:
            c = sqlite3.connect(db)
            try: c.executescript(sql)
            except sqlite3.OperationalError: pass
            c.commit(); c.close()
        if "DROP" in sql: script = "migrate\n" + script
    a, b = run(rust, sides[step % 2], script), run(blood, sides[1 - step % 2], script)
    if a != b: fail(step, "said", a, b)
    said = a
    a, b = (dump(sides[i][0]) for i in (step % 2, 1 - step % 2))
    if a != b: fail(step, "tables", a, b)
    a, b = ([(n, open(f"{s[1]}/{n}", "rb").read()) for n in sorted(os.listdir(s[1]))] if os.path.isdir(s[1]) else [] for s in sides)
    if a != b: fail(step, "pictures", a, b)
    lines += len(dump(sides[0][0]))
    for line in said.split(b"\n"):
        w = line.split()
        if line.startswith(b"listed"): seen.update({w[i].decode(): int(w[i + 1]) for i in range(0, 12, 2)})
        elif w and w[0] in (b"asked", b"error") or line.endswith(b" error"): seen[w[0].decode() if w[0] in (b"asked", b"error") else "bad row"] += 1
print(f"seed {seed}: same after {steps} steps, {lines} rows", dict(seen))
