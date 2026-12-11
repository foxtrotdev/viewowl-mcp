# DevLens MCP

Lokalny serwer MCP do analizy zrzutów interfejsu Androida. Odczytuje plik
ZIP ze strukturą widoków w `report.json` i opcjonalnym obrazem `screenshot.png`.

## Uruchomienie

Wymagania to Python 3.11+ i `uv`. Polecenia uruchamiaj z katalogu MCP.

```sh
rtk uv sync --locked
rtk uv run --locked python devlens_mcp.py
```

W zaufanym projekcie Codex serwer `devlens` jest dostępny przez
projektową konfigurację `.codex/config.toml`. Klient uruchamia proces
i komunikuje się z nim przez stdio.

## Aktualny ekran przez ADB

Na Macu `adb` musi być dostępne w PATH procesu MCP. Na odblokowanym
telefonie z Androidem 11 lub nowszym włącz usługę dostępności DevLens DEBUG
i otwórz ekran aplikacji.

- `capture_live_screen` pobiera jeden aktualny zrzut i raport. Jeśli
  podłączono kilka urządzeń, podaj model lub serial w argumencie `device`,
  np. `SM_S938B` dla Galaxy S25 Ultra.
- `screen_summary`, `search_elements`, `get_element` i `get_screenshot`
  używają najnowszego udanego przechwycenia w tej sesji MCP. Do
  `get_element` i `get_screenshot` można przekazać identyfikator przechwycenia
  jako `expected_capture`.
- Wywołaj `capture_live_screen` ponownie po przejściu na inny ekran.
  Paczka `captures/latest.zip` jest źródłem przed pierwszym przechwyceniem
  live w danej sesji.

## Odczyt przechwycenia

Umieść paczkę z **More → Share capture (ZIP)** w `captures/latest.zip`.
Do odczytu innej paczki dopisz `--capture /ścieżka/przechwycenie.zip`.

- `screen_summary` zwraca aplikację, rozmiar ekranu, liczbę elementów i dostępność zrzutu.
- `search_elements` szuka po tekście, identyfikatorze, klasie i etykietach dostępności.
- `get_element` zwraca właściwości, granice i przodków wskazanego elementu.
- `get_screenshot` zwraca PNG w bloku obrazu MCP.

Przy podmianie ZIP wynik wyszukiwania zawiera czas przechwycenia, który
`get_element` może sprawdzić przed zwróceniem szczegółów. Katalog
`captures/` jest ignorowany przez Git.

## Weryfikacja

```sh
rtk uv run --locked python -m unittest discover
rtk uv run --locked python verify_capture.py captures/latest.zip \
  --package com.android.settings --query brightness
```

W drugim poleceniu użyj pakietu i tekstu widocznego na przechwyconym ekranie.
Test przechodzi przez MCP stdio i porównuje zwrócony PNG z paczką.
