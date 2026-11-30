# Arhitectură

## Module

```
apps/nucleu          comun: UserProfile, UnitateMilitara, autentificare, panou, permisiuni,
                     coada de notificări, worker, health check, backup
apps/sarcini         Task, Notification, TaskShare, TaskGroup*         (eticheta: taskapp)
apps/clasificari     AccesUnitate, PersoanaUnitate, Clasificare, Notificare*
apps/contabilitate   Document, Registru, Inregistrare, AccesContabilitate, Gestiune, PersoanaDocument
apps/jurnal          Activitate, EvenimentAplicatie, StareServiciu    (Administrare > Jurnal)
```

Modulele depind doar de `nucleu`. Nucleul nu cunoaște modulele: fiecare modul
își declară contribuțiile prin `ModulTaskPilot` (`apps/nucleu/module.py`):

| Metodă | Folosită de |
|---|---|
| `context_panou(user)` | panoul principal |
| `context_profil(user)` | pagina de profil |
| `sectiune_utilizator(request, user)` / `salveaza_utilizator(request, user)` | Administrare → Utilizatori → pagina utilizatorului (drepturile din modul) |
| `rezumat_utilizator(user)` | Administrare → Utilizatori (coloana modulului) |
| `reprogrameaza_notificari()` | `manage.py rebuild_all_reminders` |
| `proceseaza_notificari()` | worker-ul `manage.py run_workers` |

Tabelele bazei de date păstrează numele istorice (`taskapp_*`), din perioada în care
toate modelele erau într-o singură aplicație; etichetele aplicațiilor nu se schimbă.

## Notificări prin email

```
evenimente (salvare sarcină, partajare, setări, permisiuni, persoană mutată...)
      │  semnale Django / apeluri din view-uri
      ▼
reprogramare  ── apps/sarcini/utils.py, apps/clasificari/utils.py
      │  rânduri PENDING cu send_at
      ▼
coadă în baza de date (Notification, NotificareClasificare, NotificarePersoanaClasificare)
      │
      ▼
worker  run_workers (serviciul TaskPilot-Notificari) ── apps/nucleu/notificari.py
      PENDING → PROCESSING → SENT / reîncercare / FAILED
```

Reguli:

- **Sarcini:** destinatarii sunt owner-ul, utilizatorii partajați și membrii grupurilor
  active, doar conturile active cu email. Un utilizator care a primit deja mementoul
  pentru termenul curent nu îl primește din nou (nici după reîncercări, nici la editare).
- **Evidență:** pentru valabilitatea certificatului, a probei teoretice și a probei
  practice pleacă câte un email către persoană și către fiecare superior al unității ei
  și al unităților părinte, cu `zile_notificare_expirare` zile înainte (implicit 60,
  editabil la persoană). O dată care intră în fereastră prea târziu pleacă imediat;
  pentru aceeași dată nu se trimite de două ori. O persoană al cărei cont TaskPilot
  este dezactivat nu mai generează notificări. Coada: `NotificareExpirare`
  (`apps/clasificari/utils.py: reprogrameaza_notificari_persoana`).
- **Schimbări care reprogramează automat:** emailul / minutele implicite / activarea
  contului unui utilizator (semnalul `date_notificare_modificate` din nucleu),
  permisiunile pe unități (inclusiv subunitățile), mutarea unei persoane, ștergerea
  unui grup.
- **Worker:** un singur proces pentru toate modulele. Erorile (SQL Server indisponibil,
  SMTP căzut) sunt jurnalizate, iar bucla continuă la ciclul următor. Rândurile rămase
  în PROCESSING după o oprire bruscă sunt reluate după
  `REMINDER_PROCESSING_TIMEOUT_MINUTES`.

## Jurnal

`apps/jurnal` (pagina Administrare > Jurnal, doar administratorii):

- **Activitate** - scrisă explicit din view-uri, după acțiune, cu
  `activitate(Modul.X, Actiune.Y, obiect, unitate=..., modificari=...)` din `apps/jurnal/jurnal.py`.
  Utilizatorul și IP-ul vin din cererea curentă (`JurnalMiddleware`). Pentru modificări:
  `inainte = fotografie(obj)` înainte de salvare, apoi `compara(inainte, fotografie(obj))`.
  Scrierea are punctul ei de salvare (savepoint) și nu ridică excepții: o problemă a jurnalului
  nu blochează acțiunea. Autentificările vin din semnalele Django (`apps/jurnal/signals.py`).
- **Aplicație** - handler-ul de logging `HandlerBazaDeDate` (în `LOGGING`): păstrează
  avertismentele și erorile de oriunde și mesajele INFO ale logger-elor `apps.*`, `taskpilot.*`
  și waitress; ignoră interogările SQL, cererile runserver și paginile 404. Dacă baza de date nu
  răspunde, renunță un minut (evenimentele rămân în fișierele de log).
- **Stare servicii** - serverul web își notează pornirea din `config/wsgi.py`; worker-ul dă un
  semnal la fiecare ciclu și curăță zilnic jurnalul (`apps/jurnal/servicii.py`).
- **Fișiere** - `LOG_DIR`: un fișier rotativ pe proces (`taskpilot-web.log`,
  `taskpilot-worker.log`, `taskpilot-comenzi.log`) plus ieșirea serviciilor NSSM.

## Configurație

`config/settings/base.py` citește `.env` (pe server `shared\.env`, prin
`TASKPILOT_ENV_FILE`). `prod.py` adaugă: `DEBUG=False`, `SECRET_KEY` obligatoriu,
statice cu hash (WhiteNoise), cookie-uri `HttpOnly`, jurnale rotative în `LOG_DIR` (unul pe proces).

## Interfață

Șabloane Django + CSS/JS fără pas de build. `static/css/theme.css` (temă luminoasă /
întunecată), `static/js/motion.js` (animații GSAP, derulare Lenis, efecte portate din
React Bits în JS simplu). Totul local, în `static/vendor/`.
