# Compito 16d: validazione fuori campione dei filtri dinamici (solo report, nessuna soglia attiva)

File: shadow_trades.csv, trades.csv. Righe valide: 185; fuori dal calcolo (lezioni negative o scarto di sicurezza, gia bloccate): 16; usate: 169.
Taglio: 2026-10-31 09:44. Calibrazione: 81 righe (2026-10-30 20:53 → 2026-10-31 09:42); verifica: 88 righe (2026-10-31 09:44 → 2026-10-31 13:06).

| | Calibrazione | Verifica |
|---|---|---|
| Senza filtro in piu | n=81, media -20.06%, rug 24.7%, DD max 1691.2 punti | n=88, media -32.07%, rug 56.8%, DD max 2978.9 punti |

| Regola (scelta sulla calibrazione) | Calibrazione | Verifica | Esito |
|---|---|---|---|
| `liq_entrata >= 14167` | n=77, media -18.47%, rug 24.7%, DD max 1488.5 punti | n=85, media -33.29%, rug 58.8%, DD max 2939.8 punti | NON tiene |

Controlli positivi presenti nei dati: nessuno. Lezioni negative presenti (bloccate dalla sicurezza, fuori dal calcolo): BNB, DESSA, HYPERCHAN, PILLSEY.

Regole che tengono fuori campione: nessuna. Proposta solo se tengono anche con 50-100+ trade (piano 16c); nessuna e attiva.
