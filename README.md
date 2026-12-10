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
