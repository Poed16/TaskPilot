# Dezvoltare

## Mediu local

Cerințe: Python 3.14, ODBC Driver 17/18 for SQL Server, VM-ul SQL Server de dezvoltare pornit.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock --group dev
copy .env.example .env                  # DB_HOST = IP-ul VM-ului SQL, DEBUG=1
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py runserver
.venv\Scripts\pre-commit install        # ruff la fiecare commit
```

`manage.py` folosește implicit `config.settings.dev`; `wsgi.py` folosește `config.settings.prod`.
Se pot schimba cu `DJANGO_SETTINGS_MODULE` (în mediu sau în `.env`).

| Setări | Când |
|---|---|
| `config.settings.dev` | laptop, `runserver`, VM-ul SQL de dezvoltare |
| `config.settings.prod` | server: `DEBUG` oprit, `SECRET_KEY` obligatoriu, statice cu hash, jurnale în fișiere |
| `config.settings.test` | pytest / CI: SQLite în memorie, email în memorie |

## Verificări

```powershell
.venv\Scripts\ruff check .              # lint
.venv\Scripts\ruff format .             # formatare
.venv\Scripts\pytest                    # teste rapide (SQLite, ~3 s)
.venv\Scripts\pytest --ds=config.settings.dev   # aceleași teste pe SQL Server real (bază test_TaskPilot temporară)
.venv\Scripts\coverage run -m pytest; .venv\Scripts\coverage report
.venv\Scripts\python manage.py makemigrations --check --dry-run
```

Testele pe SQLite construiesc schema direct din modele (migrările sunt pentru SQL Server).
Înainte de o versiune nouă rulați și varianta pe SQL Server.

CI (GitHub Actions, `.github/workflows/ci.yml`) rulează lint, verificarea migrărilor și
testele la fiecare push; la un tag `v*` construiește și pachetul offline ca artefact.

## Reguli importante

- **Datele de producție nu se pierd.** Migrările trebuie să fie aditive și reversibile
  unde se poate. Nu se redenumesc etichetele aplicațiilor (`taskapp`, `nucleu`,
  `clasificari`, `contabilitate`) și nici `db_table` – tabelele existente le folosesc.
- **Totul offline.** Nicio resursă din CDN, nicio cerere spre internet la rulare.
  Bibliotecile JS/fonturile stau în `static/vendor/` (versiuni în `VERSIONS.txt`).
- **Modulele depind doar de `nucleu`**, nu unele de altele. Un modul nou moștenește
  `ModulTaskPilot` (`apps/nucleu/module.py`) în AppConfig.
- Comentariile, documentația și textele din interfață sunt în română.

## Dependențe

- Dependențele directe sunt în `pyproject.toml` (`[project].dependencies`), fixate exact.
- `requirements.lock` conține lista completă; se regenerează cu `.\scripts\update-lock.ps1`.
- Uneltele de dezvoltare sunt în `[dependency-groups].dev` (nu ajung în producție).

După orice schimbare de dependențe: `update-lock.ps1`, testele, apoi pachetul nou.

## Versiuni și pachetul offline

1. Actualizați `version` în `pyproject.toml` și `CHANGELOG.md`.
2. Commit, apoi tag: `git tag v1.2.0`.
3. `.\scripts\build-bundle.ps1` → `dist\TaskPilot-<versiune>.zip` (sau artefactul din CI).
4. Instalare pe server: [deploy-offline.md](deploy-offline.md).
