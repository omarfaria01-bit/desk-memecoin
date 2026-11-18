# dynamic-16d
1. **Cosa:** `backtest/oos_validate_16d.py`, validazione fuori campione dei filtri NON di sicurezza (score, liquidità, età dalla migrazione, bs5, top10, fase 16a, clima 16b): soglia scelta sulla prima metà, verificata sulla seconda. Metriche: media/trade dopo i costi (`pnl_cpmm`, se no `pnl_pct`), % rug, drawdown massimo. Report in `backtest/results_oos_16d.md`.
2. **Perché:** piano 16d di Kiwi; nessuna soglia dinamica passa al paper senza tenere fuori campione.
3. **File:** solo lo script e il report; `desk.py` non è toccato, nessuna soglia attiva.
4. **Prove:** snapshot 30–31/10 (185 righe valide, 169 usate): l'unica regola trovata (`liq_entrata >= 14167`) NON tiene fuori campione. Campione troppo piccolo (17 h): va rilanciato sul server con lo storico completo e con `--split 2026-10-16` sui dati di ottobre di Mark.
5. **Rischi/vincoli:** controlli positivi mai bloccati; lezioni negative e scarti di sicurezza fuori dal calcolo (già bloccati, i filtri dinamici possono solo stringere); un token cattivo in utile conta 0, mai come guadagno.
