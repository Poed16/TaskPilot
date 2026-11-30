# Instalare și actualizare pe serverul offline

Serverul nu are acces la internet. Tot ce trebuie instalat vine într-un singur
pachet, `TaskPilot-<versiune>.zip`, construit pe laptopul de dezvoltare.

## Ce conține pachetul

```
TaskPilot-1.2.0\
  app\             codul aplicației
  wheels\          pachetele Python (Windows x64, Python 3.14)
  tools\nssm.exe   administrarea serviciilor Windows
  python\          (opțional) installerul Python 3.14
  install.ps1  update.ps1  rollback.ps1  services.ps1  common.ps1
  VERSION  SHA256SUMS.txt
```

Scripturile verifică sumele SHA256 înainte de orice modificare: un pachet
incomplet sau modificat pe drum este refuzat.

## Structura pe server

```
D:\TaskPilot\
  app\              versiunea curentă (înlocuită la actualizare)
  app.previous\     versiunea anterioară (pentru rollback)
  venv\             mediul Python
  wheels\           pachete Python (se acumulează, pentru rollback)
  tools\nssm.exe
  shared\.env       configurația - NU se atinge la actualizări
  shared\logs\      taskpilot-web.log, taskpilot-worker.log, taskpilot-comenzi.log,
                    TaskPilot-Web.log, TaskPilot-Notificari.log (rotative; vizibile și în
                    Administrare > Jurnal > Fișiere de log)
  shared\deploy.json
  install.ps1 update.ps1 rollback.ps1 services.ps1 common.ps1
```

Servicii Windows (pornire automată întârziată la boot, repornire automată la eroare):

| Serviciu | Ce face |
|---|---|
| `TaskPilot-Web` | serverul web waitress, implicit pe `127.0.0.1:8000` |
| `TaskPilot-Notificari` | `manage.py run_workers`: mementourile de sarcini **și** notificările de clasificări |

Dacă SQL Server este pe aceeași mașină, serviciile depind de el (pornesc după el).

## Construirea pachetului (pe laptop, cu internet)

```powershell
.\scripts\build-bundle.ps1                  # verifică lint, teste, migrări, apoi construiește
.\scripts\build-bundle.ps1 -IncludePython   # include și installerul Python 3.14
```

Rezultat: `dist\TaskPilot-<versiune>.zip`. Pachetul se construiește dintr-un commit
(fără modificări necomise), ca să se știe exact ce rulează pe server.

## Prima trecere de la instalarea veche (pornită manual)

Instalarea veche (`D:\taskpilot_local`, cu waitress și `run_reminders` pornite în
ferestre PowerShell) se înlocuiește cu cea nouă. **Baza de date rămâne aceeași**:
sarcinile, mementourile programate și evidența nu sunt mutate și nu se pierd.

1. Copiați `TaskPilot-<versiune>.zip` pe server și dezarhivați-l (ex. `D:\Kituri\TaskPilot-1.2.0`).
2. Închideți ferestrele PowerShell în care rulează waitress și `run_reminders`.
3. PowerShell **ca Administrator**, în folderul dezarhivat:

   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   .\install.ps1 -InstallDir D:\TaskPilot -LegacyDir D:\taskpilot_local
   ```

   Scriptul:
   - preia `.env`-ul vechi în `D:\TaskPilot\shared\.env`;
   - verifică driverul ODBC: dacă `DB_DRIVER` nu este instalat pe server, folosește cel mai nou
     „ODBC Driver NN for SQL Server” găsit (18, apoi 17); fără niciun driver se oprește cu instrucțiuni;
   - generează un `SECRET_KEY` dacă lipsea, era cel implicit sau era slab (utilizatorii se reautentifică o dată);
   - creează mediul Python din pachetele offline;
   - face **backup complet** al bazei de date (`..._pre-install-<versiune>.bak`, în
     directorul de backup al SQL Server);
   - rulează `migrate` (aplică doar migrările noi; în 1.2.0: `clasificari/0002` adaugă două câmpuri
     goale, `clasificari/0003` aplică regulile noi ale evidenței pe datele existente, iar
     `clasificari/0004` creează coada nouă de notificări, `clasificari/0005` rolurile și grupurile
     pentru Evidență, `nucleu/0002` setările aplicației, `nucleu/0003` rolul Admin, `nucleu/0004` opțiunea de anunț la partajare - vezi CHANGELOG.md; de aceea backup-ul
     de dinainte este important);
   - rulează `reprogrameaza_notificari_evidenta` (programează notificările de expirare; datele
     care expiră în următoarele 60 de zile primesc emailul imediat);
   - instalează și pornește serviciile, apoi verifică `http://127.0.0.1:8000/health/`.
4. Verificați în browser că aplicația și sarcinile existente apar normal.
5. După câteva zile fără probleme, `D:\taskpilot_local` poate fi arhivat.

Dacă waitress asculta pe altă adresă, folosiți `-Listen 0.0.0.0:8000` (sau ce era înainte).

> Instalarea veche pornea doar `run_reminders`; notificările de clasificări nu erau
> trimise. Serviciul `TaskPilot-Notificari` le trimite pe ambele. După prima pornire,
> notificările de clasificări restante (cu data în trecut, netrimise) pot pleca imediat.

## Actualizare la o versiune nouă

PowerShell ca Administrator, în folderul pachetului nou dezarhivat:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\update.ps1 -InstallDir D:\TaskPilot
```

Pași automați: verificare pachet → pachete Python → oprire servicii → **backup bază de
date** (`..._pre-update-<versiune>.bak`) → codul vechi mutat în `app.previous` →
`migrate` → fișiere statice → pornire servicii → verificare `/health/`.
Dacă backup-ul eșuează, actualizarea se oprește și versiunea curentă repornește.

## Revenire la versiunea anterioară

```powershell
D:\TaskPilot\rollback.ps1 -InstallDir D:\TaskPilot
```

Revine codul și pachetele Python. Baza de date nu se modifică automat. Dacă versiunea
nereușită a avut migrări noi (scrie în CHANGELOG.md), restaurați și backup-ul:

```sql
-- în SQL Server Management Studio, cu serviciile TaskPilot oprite
RESTORE DATABASE [TaskPilot]
  FROM DISK = N'C:\Program Files\Microsoft SQL Server\MSSQL16.MSSQLSERVER\MSSQL\Backup\TaskPilot_<data>_pre-update-<versiune>.bak'
  WITH REPLACE;
```

Calea exactă este afișată de `update.ps1` la pasul de backup.

## Autentificare cu contul de domeniu (Active Directory)

Utilizatorii se pot autentifica în TaskPilot cu contul și parola de domeniu. Nu e nevoie de cont
de serviciu sau de drepturi de administrator: TaskPilot verifică parola legându-se la controlerul
de domeniu (LDAPS, portul 636) chiar cu contul celui care se autentifică. Conturile locale rămân.

1. În `D:\TaskPilot\shared\.env`:

   ```
   AD_ACTIV=1
   AD_DOMENIU=domain.local
   AD_SUFIXE_UPN=exemplu.ro
   AD_SERVERE=dc1.domain.local
   ```

   Utilizatorii se autentifică așa cum o fac în domeniu: `nume@exemplu.ro` (`AD_SUFIXE_UPN`);
   merg și `nume` sau `DOMAIN\nume`.

   `AD_SERVERE` primește numele complet al controlerului (cel din certificatul lui); mai multe
   controlere, separate prin virgulă, se încearcă în ordine.
2. Verificare, înainte de activarea în pagină (PowerShell, pe server):

   ```powershell
   cd D:\TaskPilot\app
   $env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'
   ..\venv\Scripts\python manage.py test_ad ion.popescu@exemplu.ro
   ```

   Comanda verifică pas cu pas numele controlerului (DNS), portul, certificatul, parola și
   contul TaskPilot care va fi folosit; nu creează nimic.
3. `.\services.ps1 restart`, apoi autentificare din browser cu contul de domeniu.

| Mesaj la `test_ad` | Ce se face |
|---|---|
| Certificatul nu poate fi verificat | numele din `AD_SERVERE` trebuie să fie cel din certificat (numele complet); altfel autoritatea de certificare a domeniului nu e de încredere pe server. Doar pentru teste: `AD_VERIFICA_CERTIFICAT=0` |
| Portul 636 nu răspunde | firewall sau controler fără LDAPS; `AD_SSL=0` folosește portul 389, dar domeniul refuză de obicei parola necriptată |
| Parola sau contul nu sunt corecte | parola de domeniu; contul se scrie ca la Windows (ex. `ion.popescu@exemplu.ro`) |
| nu este un cont de domeniu | sufixul de după „@” lipsește din `AD_SUFIXE_UPN` |

Cum se leagă conturile: contul de domeniu folosește utilizatorul TaskPilot cu același nume, fără
diferență între litere mari și mici: întâi exact cum a fost scris (`andrei.stan2@exemplu.ro`),
apoi fără sufix (`ion.popescu`), cu toate drepturile lui; dacă nu există, se creează la prima
autentificare cu numele scris (ex. `nume@exemplu.ro`), fără drepturi în module (se dau din Administrare). Utilizatorul poate folosi în
continuare și parola locală, dacă are una. Un superuser cu parolă locală (ex. `admin`) se
autentifică doar cu ea; conturile venite din domeniu pot fi făcute superuser și intră în continuare
cu parola de domeniu.

### Transformarea conturilor locale în conturi de domeniu

Conturile locale care au un corespondent în AD (ex. `maria.ionescu` -> `maria.ionescu@exemplu.ro`)
pot deveni conturi de domeniu, fără să-și piardă sarcinile, partajările, grupurile sau drepturile
(contul rămâne același, doar numele se schimbă și parola locală se scoate):

```powershell
cd D:\TaskPilot\app
$env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'
..\venv\Scripts\python manage.py converteste_conturi_ad --cont nume@exemplu.ro           # doar planul
..\venv\Scripts\python manage.py converteste_conturi_ad --cont nume@exemplu.ro --aplica  # transformarea
```

`--cont` este un cont de domeniu oarecare (cel al administratorului), cu care se caută în AD.
Rămâneți cu cel puțin un superuser local care nu e în AD (ex. `admin`, creat cu `createsuperuser`):
dacă domeniul nu răspunde, doar el mai poate intra; comanda refuză altfel.

## Operare zilnică

```powershell
cd D:\TaskPilot
.\services.ps1 status      # starea serviciilor + /health/
.\services.ps1 restart
Get-Content shared\logs\TaskPilot-Notificari.log -Tail 50 -Wait -Encoding UTF8
```

Comenzi Django manuale (variabila `TASKPILOT_ENV_FILE` este setată de install.ps1):

```powershell
cd D:\TaskPilot\app
$env:DJANGO_SETTINGS_MODULE = 'config.settings.prod'
..\venv\Scripts\python manage.py backup_db --eticheta manual
..\venv\Scripts\python manage.py rebuild_all_reminders
..\venv\Scripts\python manage.py createsuperuser
```

`rebuild_all_reminders` este sigur de rulat oricând: nu retrimite mementourile deja trimise.

**Schimbarea serverului SQL:** Administrare > Setări aplicație > „Conexiunea la SQL Server”.
Conexiunea se testează, valorile se scriu în `shared\.env` (vechiul fișier rămâne ca
`.env.bak-<data>`), apoi `.\services.ps1 restart` le aplică. Dacă serverul nou nu răspunde după
repornire, readuceți copia `.env.bak-…` peste `.env` și reporniți din nou.

## Probleme frecvente

| Simptom | Verificare |
|---|---|
| Aplicația nu pornește: „Completați în .env ... ALLOWED_HOSTS / CSRF_TRUSTED_ORIGINS” | adăugați-le în `shared\.env` cu numele sub care e deschisă aplicația, apoi `.\services.ps1 restart` |
| `/health/` răspunde 503 | SQL Server pornit? datele `DB_*` din `shared\.env` corecte? |
| Emailurile nu pleacă | `shared\logs\TaskPilot-Notificari.log`; datele `EMAIL_*`; pagina *Mementouri* arată ultima eroare |
| Pagina nu are stiluri | rulați din nou `update.ps1` (refacere `collectstatic`) |
| Serviciul repornește continuu | ultimele rânduri din jurnalul serviciului (`shared\logs`) |
