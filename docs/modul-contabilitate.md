# Modulul Contabilitate

Modulul adaugă patru formulare: bon de consum colectiv (BC), bon de predare-transfer restituire (BPTR), bon de mișcare a mijloacelor fixe (BMMF) și notă de recepție și constatare diferențe (NRCD).

## Pornire

Modulul se instalează odată cu aplicația (vezi [deploy-offline.md](deploy-offline.md)); nu necesită pași separați.

Accesul se dă pe unitate, din **Administrare > Utilizatori > utilizator > Contabilitate**. Fiecare utilizator vede doar documentele unităților lui. Rolurile:

| Rol | Poate |
|---|---|
| Doar vizualizare | vede documentele și registrul unității, exportă în Excel |
| Operator | în plus: creează, modifică și înregistrează documente, șterge ciorne |
| Supervizor | în plus: pagina **Persoane și gestiuni** a unității (numele din documente și gestiunile) |

Administratorul are toate drepturile pe toate unitățile. Utilizatorii fără acces nu văd modulul în meniu.

Înaintea primei înregistrări, un superuser poate seta în Django Admin valoarea **ultimul_numar** din „Contor registru contabilitate” dacă seria trebuie continuată de la un număr existent. Valoarea inițială este 0, deci primul document primește numărul 1. Contorul nu mai poate fi editat din admin după prima înregistrare.

## Blocul „APROB”

Fiecare document exportat are în colțul din dreapta-sus blocul de aprobare, exact ca în modelul
BPTR primit: „APROB”, funcția (ex. COMANDANTUL UM 00000), gradul și, pe rândul următor, numele;
semnătura și ștampila se pun peste ele. Datele se
completează o dată pe unitate, de supervizor (Persoane și gestiuni > „Cine aprobă documentele”)
sau de administrator (/admin/ > Unități militare). Funcția goală devine „COMANDANTUL UM
<indicativ>”. Subunitățile fără date proprii le folosesc pe ale unității de deasupra. Dacă nu
sunt completate, gradul și numele rămân necompletate (se scriu de mână).

La înregistrare, datele comandantului se copiază pe document: exportat mai târziu, documentul
arată cine aproba la data înregistrării, chiar dacă între timp comandantul s-a schimbat.

## Gestiune și unitate în documente

Fiecare unitate are lista ei de gestiuni, depozite și locuri de folosință, numerotate pe categorie
(1. Sanitar, 2. Echipament ...). Numărul și denumirea se modifică din Persoane și gestiuni.
În Excel, gestiunea are coloana ei, între „Număr document” și „Data” (ex. „1. Sanitar”), iar
celula UNITATEA arată indicativul unității (ex. UM00000). Documentul păstrează gestiunea așa cum
era la salvare, chiar dacă lista se schimbă ulterior. Lista Documente contabile și Registrul se
pot filtra după gestiune.

## Flux

1. Operatorul alege tipul documentului și completează antetul și cel puțin o poziție.
2. Salvează ciorna. Poate reveni pentru corecturi; ciorna nu are număr.
3. Prin **Înregistrează și atribuie număr**, aplicația rezervă următorul număr dintr-o singură serie continuă pentru toate tipurile. Înregistrarea este tranzacțională; numărul, operatorul și ora rămân în registru.
4. Documentul înregistrat rămâne nemodificabil în interfață și poate fi exportat în Excel în macheta corespunzătoare.

Numărul de poziții nu este limitat: la export, rândurile care nu încap în machetă se inserează în tabel, iar antetul tabelului se repetă pe fiecare pagină tipărită. Sumele din BC, BPTR și NRCD sunt calculate din cantitatea efectivă și prețul unitar, la două zecimale. Semnăturile rămân pentru completare pe exemplarul exportat.

Pentru testare fără SQL Server se poate suprascrie baza de date cu SQLite într-un fișier de setări local. Testele noi verifică seria, permisiunile, ciornele și cele patru exporturi. Instanța SQL Server a VM nu a fost accesibilă în timpul dezvoltării.
