**F1 Schedule Scraper**

- **Descrizione**: insieme di script Python che estraggono il calendario F1 2025 da formula1.com, generano CSV/JSON e convertono in un file calendar (.ics).

**Posizione file**
- Codice: `src/`
- Output (CSV/JSON/ICS): `output/`

**Script principali**
- `src/f1schedulescraper.py`: esegue lo scraping della pagina season 2025 e delle singole pagine evento. Produce `output/f1_2025_schedule.json` e `output/f1_2025_schedule.csv`.
- `src/adjust_schedule_offsets.py`: applica uno shift agli orari (utile come workaround). Per il 2025 aggiunge +1h durante il periodo DST (30-mar-2025..26-ott-2025) e +2h altrimenti; scrive `output/f1_2025_schedule_shifted.json` e `.csv`.
- `src/csvorjsontoicsconverter.py`: converte il CSV/JSON in `output/f1_2025_schedule.ics`. Supporta l'opzione `--tz` (assume timezone IANA) e `--no-utc` (emette `DTSTART;TZID=...` invece di convertire a UTC).

**Installazione (raccomandata in virtualenv)**
```powershell
pip install -r requirements.txt
```

**Esempi di esecuzione (PowerShell)**
1) Eseguire lo scraper (scrive in `output/`):
```powershell
python .\src\f1schedulescraper.py
```

2) Applicare lo shift (se vuoi usare il workaround +1/+2 ore):
```powershell
python .\src\adjust_schedule_offsets.py
```

3) Generare l'ICS assumendo un timezone (es. `Europe/Rome`):
```powershell
python .\src\csvorjsontoicsconverter.py --tz Europe/Rome
```

**Nota importante (problema noto)**
- Alcuni orari degli eventi possono risultare errati quando visualizzati in calendari esterni: questo è spesso dovuto alla mancanza di componenti `VTIMEZONE` nel `.ics` o a una mancata/ambiguo associazione del fuso orario per l'evento (ad es. Las Vegas può apparire come `04:00` invece di `05:00`).
- Cosa fare: puoi applicare il workaround `adjust_schedule_offsets.py` (già incluso) oppure migliorare il mapping `TRACK_TZ_MAP` in `src/csvorjsontoicsconverter.py` e/o implementare la generazione di blocchi `VTIMEZONE` più accurati nel `.ics`.

**Azioni consigliate**
- Per una soluzione rapida: esegui lo shift (`adjust_schedule_offsets.py`) e poi rigenera l'ICS dal file shiftato (`output/f1_2025_schedule_shifted.csv`).
- Per una soluzione robusta: estendere la gestione dei fusi (ZoneInfo/pytz) e generare VTIMEZONE RFC-5545 nel `.ics`.
