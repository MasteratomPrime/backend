## Architektura
Program jest podzielony na dwie części. Backend odpowiada za zapisywanie webhooków do bazy danych, sprawdzanie statusu oraz wyświetlanie statystyk.
Worker ma za zadanie przetwarzać wpisy w bazie danych. Odpowiada także za osierocone wpisy po awarii oraz za czyszczenie bazy ze starszych wpisów.
Backend odpowiada także za stworzenie bazy danych SQLite (`sqlite3`) wraz z tabelą `events`.

### Backend
Backend to proste API HTTP oparte o FastAPI. Jego jedyną odpowiedzialnością jest przyjęcie webhooka, walidacja danych wejściowych, zapis do bazy oraz udostępnienie podglądu statusu/przetworzenia.

#### Moduły
- `main.py`: punkt wejścia aplikacji FastAPI, definicje endpointów i obsługa błędów walidacji.
- `walidator.py`: schemat danych wejściowych (`WebhookEvent`) w Pydantic.
- `db.py`: warstwa dostępu do SQLite (połączenie, tworzenie tabeli, insert, odczyt statusów).

#### Przepływ danych
- **POST `/webhook`**
  - waliduje body względem `WebhookEvent` (`idempotency_key`, `event_type`, `payload`)
  - generuje `id` (UUID)
  - zapisuje event do tabeli `events`
  - jeśli `idempotency_key` już istnieje, zwraca `409` (idempotencja)
- **GET `/webhook/{id_webhook}`**
  - zwraca status pojedynczego wpisu: `processed`, `in_progress`, `processing_date`
  - jeśli nie istnieje, zwraca `404`
- **GET `/status`**
  - zwraca proste statystyki tabeli: `total`, `in_progress`, `processed`

#### Baza danych (SQLite)
Backend używa SQLite w trybie WAL (lepsza współbieżność odczyt/zapis). Tabela `events` zawiera m.in.:
- `id` (PRIMARY KEY): wewnętrzny identyfikator webhooka zwracany klientowi
- `idempotency_key` (UNIQUE): klucz idempotencji chroniący przed duplikatami
- `event_type`, `payload` (JSON jako tekst)
- flagi: `processed`, `in_progress`
- `processing_date`

### WORKER

Worker to osobny proces (kontener) uruchamiany równolegle do backendu. Jego zadaniem jest:
- pobieranie nieprzetworzonych wpisów z tabeli `events`,
- oznaczanie ich jako przetworzone,
- „odblokowywanie” wpisów porzuconych w stanie `in_progress` po awarii,
- prosta retencja (kasowanie bardzo starych wpisów).

#### Moduły
- `worker/main.py`: pętla przetwarzania, uruchomienie puli wątków, logowanie, wątek „stale-guard”.
- `worker/db.py`: minimalna warstwa dostępu do SQLite (pobranie 1 eventu, oznaczanie jako `processed`, zwalnianie „starych” wpisów `in_progress`).

#### Konfiguracja (zmienne środowiskowe)
- `WORKERS` (domyślnie `4`): liczba wątków przetwarzających.
- `POLL_SLEEP_S` (domyślnie `0.25`): opóźnienie, gdy nie ma eventów do pobrania.
- `NO_EVENT_LOG_EVERY_S` (domyślnie `10`): jak często logować „no events to process”.
- `LOG_LEVEL` (domyślnie `INFO`): poziom logowania.

#### Przepływ przetwarzania (happy path)
- Wątek roboczy wywołuje `fetch_one_event()`:
  - w SQLite wykonywany jest atomowy `UPDATE ... WHERE id=(SELECT ...) RETURNING ...`, który:
    - wybiera 1 wpis z `processed=0` i `in_progress=0`,
    - ustawia `in_progress=1` oraz `processing_date=datetime('now')`,
    - zwraca dane wpisu do workera.
- Worker wykonuje „pracę” (w obecnej wersji to symulacja: `sleep(2)`), a następnie wywołuje `mark_event_processed(id)` ustawiając `processed=1`.

#### Współbieżność i spójność
- Worker uruchamia pulę wątków przez `ThreadPoolExecutor(max_workers=WORKERS)`.
- Dostęp do SQLite jest chroniony jednym lockiem (`threading.Lock`) w `worker/db.py`, a połączenie jest otwarte z `check_same_thread=False`.
- Tryb WAL (`PRAGMA journal_mode=WAL`) poprawia współbieżność odczyt/zapis między procesami (backend + worker) na współdzielonym wolumenie.

#### Odporność na awarie (stale-guard) i retencja
Równolegle działa wątek „stale-guard” (co `GUARD_INTERVAL_S = 60s`), który wywołuje `release_stale_in_progress_events()`:
- **release**: dla wpisów `processed=0` i `in_progress=1` starszych niż 2 minuty ustawia `in_progress=0` (powrót do kolejki),
- **delete (retention)**: usuwa wpisy z `processing_date` starszym niż 3 minuty.
Obie akcje są logowane jako ostrzeżenia, jeśli cokolwiek zostało zmienione.

## URUCHOMIENIE

W pierwszej kolejności należy wybudować kontenery przy pomocy dołączonych do projektów Dockerfile.
```shell
docker build -t backend:test .
```

Po wybudowaniu backendu i workera, w projekcie znajduje się `docker-compose.yml`.
W pierwszej kolejności należy uruchomić backend, a dopiero później worker.

```shell
docker compose up -d backend
docker compose up -d worker
```

## TODO
Jeśli miałbym więcej czasu zaprojektował bym system składający się z backend kafka flink redis clickhouse.
Backend przyjmował by dane sprawdzał status i zwracał metryki. Zapisa danych odbył by się do kafki i jednocześnie został by zapisany status w redis.
Flink posiadał by job napisay w python który pobierał by wpis z kafka zmienił status na inprogres w redis. Po skończonym przetważaniu zapisał by dane do clickhouse i ponownie zmienił status na DONE.
Trzeba zabezpieczyć też takie podejście przez rozjechaniem się danych przy awariach itp. NIe można dopuścić by zadanie flinkowe wpisywało do clickhouse nie mając komubnikacji z redis i odwrotnie.
Mteryki można uruchomić za pomocą prometheusa. Flink clickhouse i redis mają natywne endpoint do tego. Jedynie trzeba by było dorobić do backendu własny.


