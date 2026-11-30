# TaskPilot

Aplicație web internă pentru o rețea fără acces la internet, cu trei module și o parte comună:

| Modul | Ce face |
|---|---|
| **Sarcini** | sarcini personale și partajate (cu utilizatori sau grupuri), calendar, mementouri prin email |
| **Evidență** (clasificări) | unități și subunități, personal, certificate de atestare, licențe, notificări de expirare, import/export Excel |
| **Contabilitate** | documente BC, BPTR, BMMF, NRCD, registru cronologic, export Excel cu blocul „APROB” |
| **Administrare** | utilizatori și drepturi, roluri și grupuri, setări, jurnalul de activitate și al aplicației |

Autentificare cu conturi locale sau cu **contul de domeniu** (Active Directory, ex. `nume@domain.local`).

Tehnologii: Python 3.14, Django 5.2, SQL Server 2022 (mssql-django + ODBC), waitress, servicii
Windows prin NSSM. Toate dependențele (pachete Python, JavaScript, fonturi) sunt incluse în
proiect sau în pachetul offline: nimic nu se descarcă la instalare sau la rulare.

---

## Instalare pe server (rețea offline)

### Ce trebuie pe server

- Windows Server și un cont de administrator local (pentru servicii);
- SQL Server 2022, accesibil de pe server, cu o bază de date pentru TaskPilot;
- **ODBC Driver 17 sau 18 for SQL Server** (scriptul îl detectează);
- **Python 3.14** – installerul vine în pachet (`python\python-3.14.x-amd64.exe`).

### 1. Pachetul

Pachetul se construiește pe un calculator cu internet, din proiect (vezi [Dezvoltare](#dezvoltare)):

```powershell
.\scripts\build-bundle.ps1 -IncludePython      # -> dist\TaskPilot-<versiune>.zip
```

Copiați `TaskPilot-<versiune>.zip` pe server și verificați că a ajuns întreg (suma trebuie să fie
aceeași cu cea de pe calculatorul pe care a fost construit):

```powershell
certutil -hashfile TaskPilot-<versiune>.zip SHA256
```

Dezarhivați-l, de exemplu în `D:\Kituri\TaskPilot-<versiune>`.

### 2. Python

Dacă `py -3.14 --version` nu răspunde, rulați installerul din `python\` cu „Install for all
users” și „Add to PATH” (lăsați bifat și „py launcher”).

### 3. Baza de date

- **Instalare nouă:** creați în SQL Server Management Studio o bază goală (ex. `TaskPilot`) și
  un login cu drepturi `db_owner` pe ea.
- **Trecere de la instalarea veche** (pornită manual cu waitress, ex. în `D:\TaskPilot-vechi`):
  baza rămâne aceeași; închideți ferestrele PowerShell în care rulează waitress și
  `run_reminders`. Scriptul face backup complet înainte de orice migrare.

### 4. Instalarea

PowerShell **ca Administrator**, în folderul dezarhivat:

```powershell
Set-ExecutionPolicy -Scope Process Bypass

# trecere de la instalarea veche (preia configurația ei)
.\install.ps1 -InstallDir D:\TaskPilot -LegacyDir D:\TaskPilot-vechi

# sau instalare nouă
.\install.ps1 -InstallDir D:\TaskPilot
```

`-LegacyDir` este folderul care conține `.env`-ul instalării vechi. La o instalare nouă, prima
rulare creează `D:\TaskPilot\shared\.env` din exemplu și se oprește: completați în el `DB_*`
(serverul, baza, utilizatorul, parola), `EMAIL_*`, `ALLOWED_HOSTS` și `CSRF_TRUSTED_ORIGINS` (numele
cu care e deschisă aplicația – fără ele nu pornește), apoi rulați din nou aceeași comandă.

Scriptul, pe rând:
1. verifică pachetul (sumele SHA256) și versiunea de Python;
2. pregătește `shared\.env` (generează `SECRET_KEY` dacă lipsește; alege driverul ODBC instalat);
3. creează mediul Python din pachetele offline;
4. face **backup complet** al bazei (calea apare pe ecran – notați-o);
5. aplică migrările și reprogramează notificările Evidenței;
6. instalează și pornește serviciile `TaskPilot-Web` și `TaskPilot-Notificari`, apoi verifică
   `http://127.0.0.1:8000/health/`.

Alte opțiuni: `-Listen 0.0.0.0:8000` (acces direct din rețea; implicit doar local, în spatele
proxy-ului), `-Python <cale către python.exe>`, `-SkipBackup`.

> **Atenție la emailuri:** după pornire, serviciul de notificări trimite mementourile sarcinilor
> și notificările Evidenței; datele care expiră în următoarele 60 de zile primesc emailul imediat.

### 5. Primul administrator (doar la instalare nouă)

```powershell
cd D:\TaskPilot\app
$env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'
..\venv\Scripts\python manage.py createsuperuser
```

Păstrați mereu un administrator local care nu e în domeniu: dacă domeniul nu răspunde, doar el
mai poate intra.

### 6. Verificare

Deschideți aplicația cum o deschid utilizatorii (ex. `http://taskpilot.domain.local`),
autentificați-vă și verificați Sarcini, Evidență și Contabilitate. Starea serviciilor:

```powershell
cd D:\TaskPilot
.\services.ps1 status
```

Dacă utilizatorii folosesc alt nume decât `taskpilot.domain.local`, adăugați-l în `ALLOWED_HOSTS`
și `CSRF_TRUSTED_ORIGINS` din `shared\.env`, apoi `.\services.ps1 restart`.

### 7. Autentificarea cu domeniul (opțional)

În `D:\TaskPilot\shared\.env`:

```
AD_ACTIV=1
AD_DOMENIU=domain.local
AD_SUFIXE_UPN=domain.local
AD_SERVERE=dc1.domain.local,dc2.domain.local
```

`AD_SERVERE` – numele complete ale controlerelor de domeniu, încercate în ordine (lista lor:
`nltest /dclist:domain.local`). Nu e nevoie de cont de serviciu sau de drepturi de administrator
de domeniu. Verificați, apoi reporniți serviciile:

```powershell
cd D:\TaskPilot\app
$env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'
..\venv\Scripts\python manage.py test_ad nume@domain.local      # DNS, port, certificat, parolă, cont
cd D:\TaskPilot
.\services.ps1 restart
```

Utilizatorii intră cu `nume@domain.local` și parola de la Windows; la prima autentificare li se creează
contul (drepturile în module se dau din Administrare). Conturile locale existente pot deveni
conturi de domeniu, păstrându-și sarcinile, partajările și drepturile:

```powershell
cd D:\TaskPilot\app
..\venv\Scripts\python manage.py converteste_conturi_ad --cont nume@domain.local            # doar planul
..\venv\Scripts\python manage.py converteste_conturi_ad --cont nume@domain.local --aplica   # transformarea
```

---

## Actualizare

PowerShell **ca Administrator**, în folderul noului pachet dezarhivat:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\update.ps1 -InstallDir D:\TaskPilot
```

Verifică pachetul și noua versiune cât timp cea veche rulează, face backup, oprește serviciile,
aplică migrările, reprogramează notificările, pornește serviciile și verifică `/health/`. Dacă
noua versiune nu pornește, revine singur la cea anterioară. `shared\.env` nu se atinge.

## Revenire la versiunea anterioară

```powershell
D:\TaskPilot\rollback.ps1 -InstallDir D:\TaskPilot
```

Revine codul. Dacă versiunea nereușită avea migrări (scrie în [CHANGELOG.md](CHANGELOG.md)),
restaurați și backup-ul făcut de `update.ps1`, cu serviciile oprite: în SSMS, *Restore Database*
din fișierul afișat, **cu „Take tail-log backup before restore” debifat**.

## Operare zilnică

```powershell
cd D:\TaskPilot
.\services.ps1 status            # sau: restart, stop, start
Get-Content shared\logs\taskpilot-web.log -Tail 50 -Wait -Encoding UTF8
```

Jurnalele se văd și în aplicație: **Administrare > Jurnal** (activitatea utilizatorilor,
evenimentele aplicației, fișierele de log). Comenzi utile, din `D:\TaskPilot\app`, cu
`$env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'` și `..\venv\Scripts\python manage.py ...`:

| Comandă | Ce face |
|---|---|
| `backup_db --eticheta manual` | backup complet al bazei |
| `rebuild_all_reminders` | reface mementourile sarcinilor (nu retrimite ce s-a trimis) |
| `reprogrameaza_notificari_evidenta` | reface notificările de expirare din Evidență |
| `createsuperuser` | administrator local nou |
| `test_ad nume@domain.local` | verifică autentificarea cu domeniul |
| `converteste_conturi_ad --cont nume@domain.local` | conturi locale -> conturi de domeniu |

Probleme frecvente și detalii: [docs/deploy-offline.md](docs/deploy-offline.md).

---

## Dezvoltare

Cerințe: Python 3.14, ODBC Driver 17/18, un SQL Server de dezvoltare.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock --group dev
copy .env.example .env                       # DB_* = SQL Server-ul de dezvoltare, DEBUG=1
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py runserver     # http://127.0.0.1:8000
```

Verificări înainte de o versiune nouă:

```powershell
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\pytest                                  # rapid, SQLite
.venv\Scripts\pytest --ds=config.settings.dev         # pe SQL Server real
.venv\Scripts\python manage.py makemigrations --check --dry-run
.\scripts\build-bundle.ps1 -IncludePython             # pachetul offline (rulează și verificările)
```

Pachetul se construiește doar dintr-un commit (fără modificări necomise), ca să se știe exact ce
rulează pe server. Reguli, teste și dependențe: [docs/dezvoltare.md](docs/dezvoltare.md).

## Structura proiectului

```
apps/
  nucleu/          utilizatori, profil, unități, autentificare (și Active Directory), panou, worker
  sarcini/         Sarcini (eticheta istorică Django: taskapp)
  clasificari/     Evidență: personal, certificate, licențe, import/export Excel, notificări
  contabilitate/   Contabilitate: documente, registru, export Excel
  jurnal/          Administrare > Jurnal: activitate, evenimente, fișiere de log
config/settings/   base.py (comun), dev.py, prod.py, test.py
templates/, static/   interfața (static/vendor = biblioteci JS și fonturi, offline)
deploy/windows/    install.ps1, update.ps1, rollback.ps1, services.ps1 (servicii prin NSSM)
scripts/           build-bundle.ps1 (pachetul offline), update-lock.ps1
docs/              documentație
```

## Documentație

| Document | Conținut |
|---|---|
| [docs/deploy-offline.md](docs/deploy-offline.md) | instalare, actualizare, revenire, domeniu, probleme frecvente |
| [docs/arhitectura.md](docs/arhitectura.md) | module, notificări, jurnal, date |
| [docs/modul-contabilitate.md](docs/modul-contabilitate.md) | fluxul documentelor contabile |
| [docs/dezvoltare.md](docs/dezvoltare.md) | mediu local, teste, lint, dependențe, pachet |
| [CHANGELOG.md](CHANGELOG.md) | modificări pe versiuni și migrările fiecăreia |
