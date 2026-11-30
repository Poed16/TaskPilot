# Modificări

Formatul urmează [Keep a Changelog](https://keepachangelog.com/ro/1.1.0/);
versiunile urmează [SemVer](https://semver.org/lang/ro/).

## [1.3.0] - nelansat

Prima versiune publică, generică: nicio valoare din rețeaua sau datele unei instituții anume.

### Schimbat
- Numele organizației din subsolul paginilor vine din `.env` (`ORGANIZATIE=...`); gol, nu apare.
- Lista implicită de gestiuni pentru unitățile noi folosește denumiri generice (Compania 1, 2 ...).

### Eliminat
- Comanda unică de import a personalului (`import_personal_2026`), cu date reale.

## [1.2.5] - nelansat

Fără migrări.

### Schimbat
- Numele serverului nu mai au valori implicite în cod: în producție, `ALLOWED_HOSTS` și
  `CSRF_TRUSTED_ORIGINS` trebuie să fie în `shared\.env` (numele cu care e deschisă aplicația, ex.
  `ALLOWED_HOSTS=127.0.0.1,localhost,taskpilot.domain.local` și
  `CSRF_TRUSTED_ORIGINS=http://taskpilot.domain.local`). Fără ele aplicația nu pornește, cu un mesaj
  clar; `update.ps1` se oprește înainte de a opri versiunea curentă. **Înainte de actualizare,
  verificați că ambele sunt în `shared\.env`.**
- Documentația și exemplele folosesc valori generice (domain.local), nu pe cele ale rețelei.

## [1.2.4] - 2026-11-30

Fără migrări.

### Adăugat
- Comanda `converteste_conturi_ad`: transformă conturile locale în conturi de domeniu, acolo unde
  în AD există un cont cu același nume (ex. `maria.ionescu` -> `maria.ionescu@exemplu.ro`),
  inclusiv administratorii. Contul rămâne același (același id): sarcinile, partajările, grupurile,
  mementourile și drepturile rămân. Se scoate parola locală (de acum doar parola de domeniu).
  Fără `--aplica` doar arată planul; refuză dacă nu mai rămâne niciun superuser cu parolă locală.

## [1.2.3] - 2026-11-30

Fără migrări.

### Reparat
- Autentificare cu domeniul: un cont venit din domeniu, făcut apoi superuser (ex. din /admin/), nu
  se mai putea autentifica („Utilizator sau parolă incorecte”). Acum doar superuserii cu parolă
  locală (ex. `admin`) rămân exclusiv locali, iar mesajul spune clar de ce.

## [1.2.2] - 2026-11-30

Fără migrări.

### Adăugat
- **Autentificare cu contul de domeniu (Active Directory)**: pe pagina de autentificare se poate
  folosi contul de domeniu, scris ca la Windows (`nume@exemplu.ro`; merg și `nume`, `DOMAIN\nume`),
  cu parola de la Windows. TaskPilot verifică parola la controlerul de domeniu prin LDAPS (636),
  legându-se chiar cu contul utilizatorului: nu e nevoie de cont de serviciu sau de drepturi de
  administrator de domeniu. Se activează din `.env` (`AD_ACTIV=1`, `AD_DOMENIU`, `AD_SUFIXE_UPN`, `AD_SERVERE`).
  - Conturile locale funcționează în continuare (întâi se verifică parola locală).
  - Contul de domeniu folosește utilizatorul TaskPilot cu același nume (cu sau fără `@exemplu.ro`);
    dacă nu există, îl creează la prima autentificare, cu numele scris (ex. `nume@exemplu.ro`) și cu
    numele și emailul din AD, fără parolă locală. Drepturile se dau
    tot din TaskPilot.
  - Superuserii cu parolă locală nu se autentifică prin domeniu: rămân conturi locale de rezervă.
  - Mesaje clare pentru cont blocat, dezactivat, parolă expirată sau controler indisponibil.
  - Diagnostic pe server: `manage.py test_ad <utilizator>` (DNS, port, certificat, parolă, cont).
- Pachet nou: `ldap3` (Python pur, inclus în pachetul offline).

## [1.2.1] - 2026-11-30

**O migrare (backup automat înainte, prin update.ps1):**
- `clasificari/0006` - **modifică date existente**: „Valabilitate probă teoretică” pornește de la
  data susținerii probei teoretice + 4 ani (până acum: valabilitatea certificatului + 4 ani).
  Persoanele cu dată de susținere primesc valabilitatea recalculată; la cele fără dată, dar cu
  certificat, valoarea (venită din certificat) se golește; fără certificat, valoarea rămâne.
  „Valabilitate probă practică” se completează (data susținerii + 2 ani) doar unde lipsea.
  Reversibilă (înapoi: proba teoretică din certificat + 4 ani). `update.ps1` reprogramează apoi
  notificările.

### Schimbat
- Evidență, reguli noi:
  - **„Valabilitatea certificatului de atestare…” se completează din data din „deținută și data
    de aplicare a acesteia” + 4 ani** și **se poate modifica**. În formular se completează singură
    când se alege data clasei (cât timp nu a fost schimbată de mână); dacă se schimbă doar data
    clasei, se recalculează. Certificatele existente își păstrează valoarea.
  - **Valabilitatea probelor licenței se completează din data susținerii**: + 4 ani la proba
    teoretică, + 2 ani la cea practică, și **se poate modifica**. În formular se completează
    singură când se alege data (cât timp nu a fost schimbată de mână); dacă se schimbă doar data,
    se recalculează. Certificatul nu mai influențează proba teoretică. Ștergerea licenței golește
    și valabilitățile.
- Evidență: „Nr. înregistrare P.V. al probei teoretice” stă acum după „Valabilitate probă
  teoretică” (tabel, export Excel, fișa persoanei, profil, formularul licenței); probele practice
  urmează, cu P.V.-ul lor la final.
- Import Excel: coloanele licenței se recunosc după antet, deci și exporturile vechi (cu P.V.-ul
  probei teoretice la final) se importă corect. Dacă gradul din fișier diferă (persoana găsită
  după nume), gradul se actualizează din fișier. Valabilitățile din fișier (certificat, probe)
  rămân; cele lipsă sau la care s-a schimbat doar data de la care pornesc se calculează.
- Import Excel: alegerea fișierului are aspectul aplicației (zonă cu pictogramă, numele și
  mărimea fișierului ales; fișierul se poate și trage peste ea).

### Adăugat
- Import Excel din fișiere **.xls** (Excel 97-2003), pe lângă .xlsx (pachet nou: `xlrd`).
- Import Excel din **situația licențelor** (ex. foaia „SLPCI”: grad, nume, nr. certificat, datele
  și P.V.-urile probelor), cu antetul oriunde în primele rânduri: persoana se găsește după numărul
  certificatului sau după nume, și fără prenumele tatălui; certificatului fără număr i se
  completează numărul din fișier.

## [1.2.0] - 2026-11-30

**Cincisprezece migrări (backup automat înainte, prin update.ps1):**
- `clasificari/0002` - aditivă: două câmpuri noi, goale (numerele P.V. ale probelor de licență);
- `clasificari/0003` - **modifică date existente**, conform regulilor noi: „Nr. zile activități
  aeronautice” devine 30 la toate certificatele; „pentru care este propus” primește denumirile
  corecte (Obținere III/II/I, Menținere I/II); „Valabilitate probă teoretică” = valabilitatea
  certificatului + 4 ani (certificatele rămân neschimbate; persoanele fără certificat își păstrează
  valoarea); la clasa ATESTAT, data clasei devine „Data susținere probă teoretică”.
  Nu se poate inversa automat (valorile vechi „Nr. zile” se pierd) - restaurare din backup.
- `clasificari/0004` - coada nouă de notificări de expirare; „Notificare cu câte zile înainte”
  trece de la 30 (vechea valoare implicită) la 60, valorile alese altfel rămân; notificările
  încă netrimise din cozile vechi se anulează. După migrare, `update.ps1` rulează
  `reprogrameaza_notificari_evidenta`, care le programează pe cele noi. **Atenție:** datele
  care expiră în următoarele 60 de zile (și nu au expirat deja) primesc emailul imediat,
  la prima rulare a worker-ului.
- `clasificari/0005` - roluri definibile și grupuri pentru Evidență; permisiunile existente primesc
  rolul predefinit corespunzător (Superior / Operator / Doar vizualizare, cu exact drepturile de
  până acum). Coloana veche `rol` rămâne, ținută la zi, ca 1.1 să funcționeze după o revenire.
- `nucleu/0002` - setările aplicației (serverul de email din aplicație); aditivă, goală: până la
  completarea ei se folosesc setările din .env.
- `nucleu/0003` - rolul Admin (o bifă pe profil, oprită la toți); aditivă.
- `nucleu/0005` - cine aprobă documentele unității (funcție, grad, nume); aditivă, goale.
- `nucleu/0004` - opțiunea „Notifică-mă atunci când cineva partajează o sarcină cu mine”
  (pornită la toți); aditivă.
- `contabilitate/0005` - gestiuni și „Persoane în documente”; data și numele documentului devin
  opționale (schimbare de coloane: NOT NULL -> NULL). Aditivă pentru datele existente.
- `contabilitate/0006` - lista inițială de gestiuni (14 gestiuni, 10 depozite, 27 locuri de
  folosință); în antetul documentelor existente „Predător” devine „Gestionar” (la BPTR, unde
  existau ambele, rămâne gestionarul, iar dacă lipsea se ia predătorul). Reversibilă.
- `contabilitate/0007` - rolul Supervizor; gestiunile primesc unitate. Aditivă.
- `contabilitate/0008` - fiecare unitate principală primește copia ei a listei de gestiuni;
  documentele trec pe gestiunea unității lor, iar lista comună se șterge. Reversibilă.
- `contabilitate/0009` - scoate bifa „Persoane și gestiuni” adăugată în 0007 (dreptul vine
  acum doar din rolul Supervizor).
- `contabilitate/0010` - gestiunile primesc numărul din lista unității, pe categorie (1. Sanitar,
  2. Echipament ...; 1. Depozit UZ ...; numerele din lista inițială, cele adăugate ulterior după
  ele); documentele existente păstrează gestiunea cu număr („1. Sanitar”). Reversibilă.
- `jurnal/0001` - tabelele jurnalului (activitate, evenimente, starea serviciilor). Aditivă, goale.

### Adăugat
- **Administrare > Jurnal** (doar pentru administratori), cu trei file:
  - *Activitate utilizatori* - cine, când, de unde (IP) și ce a făcut în Evidență, Contabilitate
    și Administrare: adăugări, modificări (cu valoarea veche și cea nouă a fiecărui câmp
    schimbat), ștergeri, exporturi, importuri, înregistrări de documente, drepturi și setări,
    plus autentificările (și cele eșuate). Filtre pe modul, acțiune, utilizator, unitate și
    perioadă; export Excel. Parolele nu se scriu niciodată, doar faptul că s-au schimbat.
  - *Aplicație* - pornirea și oprirea serviciilor, emailurile trimise și cele eșuate, backup-urile,
    avertismentele și erorile (cu detaliile tehnice), din serverul web și din worker.
  - *Fișiere de log* - finalul fișierelor din `shared\logs` (inclusiv ce nu a putut ajunge în baza
    de date, de exemplu cât timp SQL Server nu a răspuns), cu filtru și descărcare.
  Deasupra: starea worker-ului de notificări (activ / oprit, după semnalul pe care îl dă la
  fiecare ciclu), pornirea serverului web, erorile din ultimele 24 de ore și autentificările eșuate.
  Activitatea se păstrează 2 ani, evenimentele 90 de zile (`JURNAL_ACTIVITATE_ZILE`,
  `JURNAL_APLICATIE_ZILE`); worker-ul curăță zilnic ce e mai vechi (`manage.py curata_jurnal`).
- Contabilitate: blocul **„APROB”** în colțul din dreapta-sus al fiecărui document exportat
  (BC, BPTR, BMMF, NRCD), exact ca în modelul BPTR primit: APROB, funcția, gradul și, dedesubt,
  numele (semnătura și ștampila se pun peste ele). Se completează o dată pe unitate (Persoane și gestiuni > „Cine aprobă documentele”,
  sau din /admin/); subunitățile îl folosesc pe al unității. La înregistrare, comandantul rămâne
  pe document, ca exportul ulterior să arate cine aproba atunci. Câmpurile „aprobatorului” din
  formularele BPTR și NRCD au fost scoase.
- Fereastră de confirmare în stilul aplicației (în locul celei a browserului) la înregistrarea unui
  document contabil: arată numărul care urmează, documentul, unitatea, data, numărul de poziții și
  cine aprobă; un document fără poziții nu poate fi confirmat. Aceeași fereastră, cu buton roșu,
  la ștergerea unei ciorne și a unui grup de sarcini.
- Contabilitate, Excel: coloana **„Gestiune”** între „Număr document” și „Data”, în toate cele
  patru documente (ex. „1. Sanitar”); în celula UNITATEA apare indicativul unității (ex. UM00000),
  iar la o subunitate fără indicativ, cel al unității. Gestiunile au număr în lista unității,
  modificabil din Persoane și gestiuni.
- Contabilitate: filtru **Gestiune** în lista Documente contabile.
- Contabilitate: **Registru documente** (general, numerotare cronologică unică) și câte un
  registru pe tip de document (BC, BPTR, BMMF, NRCD), cu filtre pe unitate și gestiune.
- Contabilitate: câmpul **Gestiune** lângă „Unitate / subunitate” (Gestiuni / Depozite / Locuri
  de folosință), tipărit în Excel lângă unitate. **Fiecare unitate are lista ei** (pornește de la
  lista implicită de 51 de intrări; unitățile noi o primesc automat).
- Contabilitate: **Persoane în documente** - lista de nume pe unitate pentru Gestionar,
  Primitor și Membrii comisiei de recepție (listă + text liber; membrii comisiei - mai multe
  nume).
- Contabilitate: rolul **Supervizor** - tot ce face operatorul, plus pagina
  **„Persoane și gestiuni”** a unității (Administrare > Utilizatori > utilizator > Contabilitate).
  Pagina o văd doar supervizorii, numai pentru unitățile lor.
- Contabilitate: operatorii și supervizorii pot **șterge ciornele** (documentele înregistrate nu).
- Calendar nou pentru toate câmpurile de dată și dată + oră (în locul celui al browserului):
  în română, săptămâna de luni, alegere rapidă a lunii și anului, ora cu presetări, scurtături
  (Azi, Mâine, +7 zile); data se poate și scrie (zz.ll.aaaa).
- Email la partajarea unei sarcini (cu un utilizator sau cu un grup): cel cu care s-a partajat
  află cine a partajat, ce și până când. Se poate opri din Setări: „Notifică-mă atunci când
  cineva partajează o sarcină cu mine”. Nu se trimite owner-ului, conturilor dezactivate și
  celor care aveau deja acces.
- Notificări de expirare pentru **valabilitatea certificatului, a probei teoretice și a probei
  practice**: email către persoană și către superiorii unității (rol Superior pe unitate sau pe
  o unitate părinte), cu „Notificare cu câte zile înainte” zile înainte (implicit 60, editabil
  la persoană). Înlocuiesc notificările vechi (doar certificatul; superiorii la 90/30/7/1 zile -
  setarea `CLASSIFICATION_REMINDER_DAYS` nu mai este folosită).
- Interfață nouă: bară laterală cu pictograme și meniul contului, temă luminoasă / întunecată,
  animații (GSAP, Lenis), font Poppins - toate incluse local, fără internet.
- Rulare ca servicii Windows (`TaskPilot-Web`, `TaskPilot-Notificari`) cu pornire la boot și
  repornire automată; scripturi `install.ps1`, `update.ps1`, `rollback.ps1`, `services.ps1`.
- Pachet offline unic construit cu `scripts/build-bundle.ps1`, cu sume de control SHA256.
- `manage.py run_workers`: un singur worker pentru toate notificările (sarcini + clasificări).
- `manage.py backup_db`: backup COPY_ONLY înainte de fiecare actualizare.
- `/health/`: verificarea stării aplicației și a bazei de date.
- Teste de regresie pentru notificări; lint (ruff), pytest, CI GitHub Actions, pre-commit.
- Tabelul de evidență (/unitati) are exact coloanele machetei oficiale (21, cu grupurile
  „Clasa” și „Licență”), câte un rând pe persoană și titluri pe subunități; click pe rând
  deschide pagina nouă de detalii a persoanei (cont TaskPilot, notificări, licență,
  certificate, date suplimentare și toate acțiunile).
- Câmpurile „Nr. înregistrare al P.V. al probei practice / teoretice” la persoană.
- Evidență: import Excel în macheta oficială (actualizează persoanele/certificatele existente,
  adaugă persoanele noi; tot sau nimic, cu lista erorilor pe rânduri), „Export pentru anul viitor”
  (vechime +1 an, clasa propusă calculată după vechime: ATESTAT->Obținere III de la 2 ani,
  III->Obținere II de la 3, II->Obținere I de la 4, I->Menținere I; altfel „Nu îndeplinește nr. ani
  de vechime în activitatea aeronautică”) și „Export complet” (valorile actuale).
- Formulare evidență: clasa deținută + data (obligatorie), vechimea pe bucăți (ani, PV, data),
  liste cu „Altă opțiune…” (text liber) pentru grad, clasă și clasa propusă; „Nr. zile” implicit 30.
- Persoana, Licența și Certificatul se editează în formulare separate (pagina de detalii are câte
  un buton pentru fiecare). Se introduce valabilitatea certificatului; „Valabilitate probă
  teoretică” se calculează: certificat + 4 ani. Valabilitatea unei probe nu poate fi înaintea datei
  de susținere (formulare și import).
- Rolul **Admin** (administrator TaskPilot), dat din aplicație: vede și modifică tot și singur vede
  meniul Administrare. Superuser-ul rămâne administrator implicit.
- **Administrare reorganizată:** Utilizatori (o pagină pentru fiecare om: cont, Admin, parolă nouă,
  roluri și grupuri în Evidență, acces în Contabilitate, grupuri pentru sarcini), Acces pe unități
  (arborele unităților; pentru unitatea aleasă: acces direct, adăugare, ce se moștenește de
  deasupra), Roluri și grupuri (o pagină, două file), Grupuri sarcini, Setări aplicație. Vechea
  pagină Permisiuni duce la Utilizatori.
- Roluri definibile pentru Evidență (Administrare > Roluri și grupuri): drepturi separate pentru
  adăugare, modificare, ștergere, import, export, primirea notificărilor de expirare și
  administrarea accesului. Grupuri de utilizatori doar pentru Evidență (Administrare > Grupuri
  evidență); un grup primește un rol pe o unitate, iar membrii lui primesc drepturile (și
  notificările, dacă rolul le are). Rolurile cu „Administrează accesul” lucrează din pagina
  unității lor (butonul „Acces”), doar pe unitățile lor și fără să poată da mai mult decât au.
  Contabilitatea își păstrează permisiunile de până acum.
- Arborele unităților arată și unitățile de deasupra celor accesibile, doar ca structură (fără acces).
- Setări aplicație (Administrare): serverul de email on-premise (parola păstrată criptată), cu
  email de test, și numărul implicit de zile pentru notificări la persoanele noi.
- Setări aplicație: conexiunea la SQL Server (server, port, bază, utilizator, parolă, driver ODBC).
  Se testează înainte de salvare, se scrie în fișierul .env al serverului (copia veche se păstrează)
  și se aplică după repornirea serviciilor.
- Tema luminoasă este implicită (cea întunecată rămâne la cine a ales-o); tema întunecată
  este acum albastru-marin în loc de gri.
- Calendar reproiectat: lunile și zilele în română, zile ca plăci rotunjite, ziua de azi marcată,
  zilele lunilor vecine estompate, sarcinile cu ora (depășitele în roșu), „+” pentru adăugare,
  „Azi”; ziua: cronologie cu stare, owner și memento.
- Profil și pagina persoanei: date personale, certificat de atestare, apoi licență. Licența este
  opțională, ca certificatul: „+ Licență”, Editează, Șterge (proba teoretică din certificat rămâne).
- Cardul „Expiră în N zile” filtrează și tabelul la alegerea intervalului.
- Tabelul de evidență: antetul rămâne vizibil la derulare.
- Cardul „Expiră în N zile”: intervalul se alege (7, 30, 60, 90, 180, 360 zile); numărul
  filtrează tabelul. Filtrul „Valabilitate” are aceleași intervale.
- „Export pentru anul viitor”: doar coloanele A-O (până la „Observații”), fără grupul „Licență”;
  importul acceptă și acest fișier (datele de licență rămân neschimbate).
- Interfața Django (/admin/): formularele de persoană și certificat folosesc regulile aplicației
  (clasă + dată, vechime pe bucăți, valabilitatea certificatului calculată, fără câmpurile
  scoase); cozile de notificări sunt doar de consultat (se poate schimba doar starea);
  sarcinile și partajările editate din admin își reprogramează mementourile; o unitate nu
  poate fi subordonată propriei subunități, iar mutarea ei reprogramează notificările.
- Listele derulante din toată aplicația au aspectul interfeței (și în tema deschisă).

### Eliminat (din formulare și pagini; coloanele rămân în baza de date)
- „Marcă personală / identificator intern” și „Gradul de specialist obținut” (nefolosite).
- Butoane dinamice: fiecare acțiune (ștergere, editare, salvare, export, delogare...) are
  pictograma ei și o micro-animație; efect de apăsare la click.

### Reparat
- Contabilitate: exportul Excel al unui document înregistrat fără dată dădea eroare (500);
  numele fișierului folosește acum ziua înregistrării.
- Fișierul de log comun (`taskpilot.log`) era scris de serverul web și de worker în același timp;
  pe Windows, rotirea lui eșua cât timp celălalt proces îl ținea deschis. Acum fiecare proces are
  fișierul lui: `taskpilot-web.log`, `taskpilot-worker.log`, `taskpilot-comenzi.log`.
- Exportul NRCD ascundea pozițiile 7-14 (rânduri ascunse în macheta Excel); la BPTR, unele
  rânduri pierdeau „Cantitate necesară”, iar coloana Valoare era tăiată la tipărire; cantitățile
  întregi apăreau ca „2.”. Toate rândurile de poziții au acum același format.
- **Sarcini: editarea ștergea scadența.** Câmpurile „Începe la” și „Scadență” apăreau goale la
  editare (formatul românesc nu e acceptat de câmpul de dată al browserului), iar salvarea
  ștergea datele și anula mementoul. Data venită din calendar nu se completa nici ea.
- Sarcini partajate doar cu un grup apăreau și la „Sarcinile mele”, și la „Sarcini comune”.
- Owner-ul unei sarcini partajate o poate șterge din lista „Sarcini comune”.
- Coloana „Memento” arată valoarea care se aplică celui care se uită (fără scadență: „-”).
- Nu se mai programează mementouri pentru sarcini cu scadența deja trecută.
- Emailul către owner la schimbarea stării: aceeași adresă ca peste tot, nu și conturilor
  dezactivate; o problemă cu serverul de email nu mai blochează salvarea stării.
- Grupurile de sarcini activate/dezactivate din /admin/ își reprogramează mementourile.
- Worker-ele se opreau definitiv la o eroare de bază de date.
- Mementouri trimise de două ori după o reîncercare SMTP sau la editare în timpul trimiterii.
- Notificări de clasificări blocate permanent „în curs” după oprirea worker-ului.
- Utilizatorii care își adăugau emailul ulterior nu primeau mementouri; minutele implicite
  schimbate nu se aplicau mementourilor programate.
- Superiorii adăugați pe o unitate părinte nu primeau notificări pentru subunități.
- Persoanele mutate în altă unitate rămâneau în notificările vechilor superiori.
- Membrii unui grup șters primeau în continuare mementouri.
- Conturile dezactivate primeau în continuare notificări.
- Notificările de clasificări nu erau trimise în producție (worker-ul lor nu era pornit).
- Liniile alternante ale tabelelor ascundeau evidențierea expirărilor.
- Bara orizontală a tabelelor rămânea în urma mouse-ului la tragere (ecoul sincronizării
  bară-tabel o trăgea înapoi la fiecare cadru).

### Modificat
- Pagina **Adaugă / Editează sarcina**, reproiectată: titlul în față, memento ales din presetări
  (La scadență, 15 min, 1 oră, 1 zi...) și un rezumat care arată când pleacă memento-ul.
- Contabilitate: număr **nelimitat** de poziții (în Excel tabelul se lungește, semnăturile
  coboară, iar la tipărire capul de tabel se repetă pe fiecare pagină); orice câmp al
  documentului poate rămâne gol, în afară de unitate (ciorna se poate salva și fără poziții;
  înregistrarea cere cel puțin una). „Predător” se numește acum „Gestionar”.
- Contabilitate: „Registru înregistrări” se numește „Registru documente”.
- Structură: `apps/` (module), `config/` (setări pe medii: dev / prod / test), `deploy/`,
  `scripts/`, `docs/`. Etichetele aplicațiilor și tabelele rămân neschimbate.
- Dependențe declarate în `pyproject.toml`, listă exactă în `requirements.lock`.
- Șabloanele de email ale utilizatorilor nu mai folosesc `str.format`.
- Versiunea afișată în subsol vine din `pyproject.toml`.

### Eliminat
- Codul vechi `core_old/`, `settings_old.py`, notițele `write-ups/` (înlocuite de `docs/`),
  folderul `wheels_taskpilot/` din git (pachetele vin acum în pachetul offline).

## [1.1] - anterior
Versiunea instalată manual în rețeaua offline (în subsolul aplicației apărea, greșit, „versiunea 2.1”).
