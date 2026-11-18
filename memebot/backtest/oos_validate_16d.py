"""Compito 16d: validazione FUORI CAMPIONE dei filtri dinamici. SOLA LETTURA su COPIE dei CSV del bot.

Uso:
    cp shadow_trades.csv trades.csv /tmp/
    python3 backtest/oos_validate_16d.py /tmp/shadow_trades.csv /tmp/trades.csv [--split 2026-10-16] > /tmp/oos_16d.md

Piano (Kiwi, compito 16): calibrare sulla prima meta del periodo e verificare sulla seconda. Senza --split si divide
alla mediana del tempo d'ingresso. Solo filtri NON di sicurezza (score, liquidita, eta dalla migrazione, momentum,
fase 16a, clima 16b): i controlli di sicurezza non diventano mai dinamici e qui non vengono toccati.
Metriche (il win rate non conta): media per trade dopo i costi (pnl_cpmm se presente, se no pnl_pct), % di rug,
drawdown massimo della somma dei pnl in ordine di tempo (size uguale per trade).
Vincoli: i controlli positivi (docs/kiwi_controls.md) mai bloccati. Le lezioni negative e le righe con scarto di
sicurezza (chiavi rigide) restano FUORI dal calcolo: i controlli di sicurezza le bloccano gia e i filtri dinamici
possono solo stringere, mai allentare, quindi non possono farle passare. Vengono solo contate nel report. NESSUNA soglia viene attivata: il report va rivisto."""
import csv
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anti_dump_report import CONTROLS, LESSONS, bad_flagged, fnum  # noqa: E402

MIN_KEEP_FRAC = 0.3   # una regola deve tenere almeno il 30% dei trade del train (niente regole che non comprano mai)
MIN_ROWS = 10

# (nome, come leggerla dalla riga, direzione: 'min' = tiene valori >= soglia, 'max' = tiene valori <= soglia)
NUMERIC = [
    ("score", lambda r: fnum(r["row"].get("score")), "min"),
    ("liq_entrata", lambda r: fnum(r["row"].get("liq_entrata")), "min"),
    ("min_since_migration", lambda r: fnum(r["fe"].get("min_since_migration")), "min"),
    ("bs5", lambda r: fnum(r["fe"].get("bs5")), "min"),
    ("top10", lambda r: fnum(r["fe"].get("top10")), "max"),
]
# feature a categorie: la regola e "escludi questa categoria"
CATEGORICAL = [
    ("phase", lambda r: r["fe"].get("phase")),              # 16a
    ("climate", lambda r: (r["fe"].get("climate") or {}).get("label")
     if isinstance(r["fe"].get("climate"), dict) else r["fe"].get("climate")),   # 16b
]


def parse_ts(s):
    try:
        return time.mktime(time.strptime(s.strip()[:16], "%Y-%m-%d %H:%M"))
    except (ValueError, AttributeError):
        return None


def load(paths):
    rows = []
    for path in paths:
        try:
            with open(path, newline="") as f:
                for r in csv.DictReader(f):
                    if str(r.get("valido", "1")).strip() == "0" or (r.get("invalid_for_learning") or "").strip():
                        continue
                    pnl = fnum(r.get("pnl_cpmm"))
                    if pnl is None:
                        pnl = fnum(r.get("pnl_pct"))
                    ts = parse_ts(r.get("aperto", ""))
                    if pnl is None or ts is None:
                        continue
                    try:
                        fe = json.loads(r.get("entry_features") or "{}") or {}
                    except ValueError:
                        fe = {}
                    rug = str(r.get("rug", "")).strip().lower() in ("1", "true", "si", "yes")
                    rows.append({"mint": r.get("mint", ""), "sym": r.get("symbol", ""), "ts": ts, "pnl": pnl,
                                 "rug": rug or pnl <= -90, "bad": bad_flagged(r), "fe": fe if isinstance(fe, dict) else {},
                                 "row": r})
        except OSError as e:
            print(f"> file non letto: {path} ({e})", file=sys.stderr)
    rows.sort(key=lambda r: r["ts"])
    return rows


def metrics(rows):
    if not rows:
        return {"n": 0, "avg": None, "rug_pct": None, "max_dd": None, "sum": 0.0}
    # un token cattivo/rug conta col suo pnl (gia negativo se rug); se e cattivo ma in utile non conta come guadagno
    pnls = [min(r["pnl"], 0.0) if r["bad"] else r["pnl"] for r in rows]
    eq, peak, dd = 0.0, 0.0, 0.0
    for p in pnls:
        eq += p
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return {"n": len(rows), "avg": round(sum(pnls) / len(pnls), 2),
            "rug_pct": round(100.0 * sum(1 for r in rows if r["rug"]) / len(rows), 1),
            "max_dd": round(dd, 1), "sum": round(sum(pnls), 1)}


def allowed(blocked, universe=None):
    """Vincolo: controlli positivi mai bloccati (lezioni negative e scarti di sicurezza sono gia fuori dal calcolo)."""
    return not any(r["mint"] in CONTROLS for r in blocked)


def candidates(train):
    out = []
    for name, get, d in NUMERIC:
        have = [r for r in train if get(r) is not None]
        if len(have) < MIN_ROWS:
            continue
        for t in sorted({get(r) for r in have}):
            keep = (lambda r, t=t, get=get, d=d: get(r) is None or (get(r) >= t if d == "min" else get(r) <= t))
            out.append((f"{name} {'>=' if d == 'min' else '<='} {t:g}", keep))
    for name, get in CATEGORICAL:
        cats = {get(r) for r in train if get(r) is not None}
        for c in sorted(cats, key=str):
            out.append((f"{name} != {c}", (lambda r, c=c, get=get: get(r) != c)))
    return out


def choose(train):
    base = metrics(train)
    best = []
    for label, keep in candidates(train):
        kept = [r for r in train if keep(r)]
        blocked = [r for r in train if not keep(r)]
        if not blocked or len(kept) < max(MIN_ROWS, MIN_KEEP_FRAC * len(train)) or not allowed(blocked, train):
            continue
        m = metrics(kept)
        if m["avg"] is None or base["avg"] is None or m["avg"] <= base["avg"]:
            continue
        best.append((m["avg"], -m["max_dd"], label, keep, m))
    best.sort(key=lambda x: (x[0], x[1]), reverse=True)
    # una sola regola per feature (la migliore), al massimo 8
    seen, out = set(), []
    for b in best:
        feat = b[2].split()[0]
        if feat in seen:
            continue
        seen.add(feat)
        out.append(b)
        if len(out) >= 8:
            break
    return base, out


def verdict(base, m):
    if not m["n"] or base["avg"] is None:
        return "nessun dato"
    ok = (m["avg"] > base["avg"] and (m["rug_pct"] or 0) <= (base["rug_pct"] or 0)
          and (m["max_dd"] or 0) <= (base["max_dd"] or 0))
    return "TIENE fuori campione" if ok else "NON tiene"


def fmt(m):
    if not m["n"]:
        return "n=0"
    return f"n={m['n']}, media {m['avg']:+.2f}%, rug {m['rug_pct']}%, DD max {m['max_dd']} punti"


def main(argv):
    split = None
    if "--split" in argv:
        i = argv.index("--split")
        split = parse_ts(argv[i + 1] + " 00:00")
        argv = argv[:i] + argv[i + 2:]
    all_rows = load(argv)
    safety = [r for r in all_rows if r["bad"] or r["mint"] in LESSONS]
    rows = [r for r in all_rows if not (r["bad"] or r["mint"] in LESSONS)]
    print("# Compito 16d: validazione fuori campione dei filtri dinamici (solo report, nessuna soglia attiva)\n")
    print(f"File: {', '.join(os.path.basename(p) for p in argv)}. Righe valide: {len(all_rows)}; fuori dal calcolo "
          f"(lezioni negative o scarto di sicurezza, gia bloccate): {len(safety)}; usate: {len(rows)}.")
    if len(rows) < 2 * MIN_ROWS:
        print("\n**Dati insufficienti** per una validazione fuori campione (servono almeno "
              f"{2 * MIN_ROWS} righe valide). Lanciare sul server con lo storico completo.")
        return 0
    if split is None:
        split = rows[len(rows) // 2]["ts"]
    train = [r for r in rows if r["ts"] < split]
    test = [r for r in rows if r["ts"] >= split]
    fmt_t = lambda ts: time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))
    print(f"Taglio: {fmt_t(split)}. Calibrazione: {len(train)} righe "
          f"({fmt_t(train[0]['ts']) if train else '-'} → {fmt_t(train[-1]['ts']) if train else '-'}); "
          f"verifica: {len(test)} righe ({fmt_t(test[0]['ts']) if test else '-'} → {fmt_t(test[-1]['ts']) if test else '-'}).\n")
    if len(train) < MIN_ROWS or len(test) < MIN_ROWS:
        print("**Dati insufficienti** in una delle due meta.")
        return 0
    base_tr, rules = choose(train)
    base_te = metrics(test)
    print("| | Calibrazione | Verifica |\n|---|---|---|")
    print(f"| Senza filtro in piu | {fmt(base_tr)} | {fmt(base_te)} |\n")
    if not rules:
        print("Nessuna regola non di sicurezza migliora la media in calibrazione rispettando i vincoli.")
        return 0
    print("| Regola (scelta sulla calibrazione) | Calibrazione | Verifica | Esito |\n|---|---|---|---|")
    held = []
    for _, _, label, keep, m_tr in rules:
        m_te = metrics([r for r in test if keep(r)])
        blocked_te = [r for r in test if not keep(r)]
        v = verdict(base_te, m_te)
        if not allowed(blocked_te, test):
            v = "NON tiene (blocca un controllo positivo o lascia passare una lezione negativa)"
        if v.startswith("TIENE"):
            held.append(label)
        print(f"| `{label}` | {fmt(m_tr)} | {fmt(m_te)} | {v} |")
    neg = sorted({LESSONS[r["mint"]] for r in safety if r["mint"] in LESSONS})
    ctl = sorted({CONTROLS[r["mint"]] for r in rows if r["mint"] in CONTROLS})
    print(f"\nControlli positivi presenti nei dati: {', '.join(ctl) or 'nessuno'}. "
          f"Lezioni negative presenti (bloccate dalla sicurezza, fuori dal calcolo): {', '.join(neg) or 'nessuna'}.")
    print(f"\nRegole che tengono fuori campione: {', '.join('`%s`' % h for h in held) or 'nessuna'}. "
          "Proposta solo se tengono anche con 50-100+ trade (piano 16c); nessuna e attiva.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
