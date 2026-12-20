# Mina elever – syfte och funktion

Mina elever är ett pedagogiskt verktyg för lärare att samla in, strukturera och följa upp information om elevers arbete och utveckling. Appen bygger på en relationsdatabas där olika typer av pedagogiska händelser och bidrag kopplas samman.

Två centrala delar i datamodellen är **User** och **Response**.

**User** är den gemensamma basklassen för appens användare, med underklasserna Teacher och Student. Här hanteras bland annat användarnas identitet och inloggning. Användarna organiseras i klasser (Group) och mindre elevgrupper (Team).

**Response** är den centrala modellen för den information som samlas in om eleverna. En Response kan representera flera olika typer av händelser:

- Ett svar som en elev själv lämnar.
- En observation eller återkoppling från en lärare.
- Feedback från en annan elev.
- Svar på en fråga som eleven ställt, svaret kan komma från en lärare eller en annan elev.

Varje Response kopplas till en elev genom `student_id` och till den person som har skapat innehållet genom `author_id`. Dessa behöver inte vara samma person. Genom `parent_response_id` kan frågor och svar kopplas samman till en kedja och därmed bilda en dialog.

För att strukturera elevernas arbete används **Question**, **Template** och **Assignment**. Question representerar en fråga eller uppgift som kan skapas av både lärare och elever. Flera frågor kan samlas i en Template. En Assignment är den konkreta tilldelningen av en enskild fråga eller en Template och har en tidsmässig koppling, antingen genom ett bestämt tidsintervall eller genom att vara förberedd inför framtida användning.

Elever ska också kunna ställa frågor till varandra. Dessa frågor kan publiceras öppet eller anonymt och blir automatiskt tillgängliga för övriga elever i gruppen. På så sätt blir appen inte bara ett verktyg för lärarens insamling av information, utan även en plattform för elevinteraktion och kamratåterkoppling.

Varje elev har en egen progressionsvy där olika typer av händelser kan följas över tid. Progressionen kan delas upp i exempelvis genomförda uppgifter, elevens egna frågor och svar på dessa, kamratåterkoppling och lärarobservationer.

Till systemet finns ett poängsystem som kan uppmärksamma och belöna olika former av aktivitet. Poängen fungerar både som motivation och som ett enkelt kvantitativt sätt att synliggöra elevens aktivitet, men ska inte förväxlas med ett direkt mått på elevens kunskaper.


_______________________________________________________________________

När appen utvecklas måste sass köras: 
sass --watch static/scss:static/css --load-path=node_modules/bootstrap/scss --quiet-deps

För att installera en sqlite db körs:
flask create-db

Appen startas med:
python run.py

För att öppna den globala settings.json:
Tryck Ctrl+Shift+P.
Skriv
Preferences: Open User Settings (JSON)


HTML/Jinja beskriver UI:t. Alpine håller lokalt UI-state. HTMX pratar med Flask. Flask håller applikationslogiken. Vanlig JS används främst för bibliotek som TomSelect, MathJax och Bootstrap.

common.js
├── TomSelect-integration
├── Markdown/MathJax
├── Bootstrap/HTMX integration
├── media selection
└── några få biblioteksspecifika funktioner

Medan sådant som:

elevgrupper
taggbadges
checkbox-state
filter-state
frågetyp → vilka fält som visas
knappar som aktiveras/inaktiveras
enkla listor
modalens lokala state

flyttar närmare HTML med Alpine.

a. Och jag tycker faktiskt att du ska sluta göra förbättringar i arkitekturen nu.

Det du beskriver är egentligen tre återstående arbetsblock:

Få huvudsidorna att fungera som ett sammanhängande flöde
elever
grupper/taggar
frågor
mallar
uppgifter
rättning/återkoppling
statistik/XP
Spelregler

Gå tillbaka och snygga till UI:t med Alpine
lokal state
visa/dölj
filter
badges
val
små interaktioner
minimera special-JS
inte bygga om fungerande Flask/HTMX-flöden bara för sakens skull.
Elevflödet
Det är den sista större funktionella delen.
Vi har redan fråge/svar-modellen.
Vi har assignment → responses.
Vi har statusar.
Vi har XP/poängmodellen.
Det som återstår är framför allt att bestämma hur eleven faktiskt arbetar genom systemet.

Och där tycker jag att vi ska vara ganska disciplinerade.

Jag skulle sätta en tydlig stoppregel

Från och med nu:

Ingen ny abstraktion, modell eller generell lösning om den inte behövs för att få ett konkret användarflöde att fungera.

Exempelvis ska vi inte nu börja fundera på om ResponseType borde göras om, om PointRule behöver ytterligare en enum, eller om TomSelect borde ersättas. Det kan vänta.

Och ja — Alpine

Du har rätt i din invändning.

Vi började med en arkitektur där du uttryckligen ville ha:

Jinja → Alpine → HTMX → Flask

och sedan har vi gradvis hamnat i ganska mycket:

Jinja → HTMX → native JS → TomSelect → Bootstrap → Flask

Det är inte fel tekniskt, men det går emot den riktning du ursprungligen ville ha.

Så jag skulle ändra principen till:

Native JS endast när ett externt bibliotek kräver det.

TomSelect får alltså ha lite JS-glue. MathJax får ha JS. Bootstrap kan få den JS som verkligen behövs. Men saker som:

"är knappen aktiverad?"
"vilka badges ska visas?"
"vilka elever är filtrerade?"
"är detta element synligt?"
"vilket val är gjort?"
"öppna/stäng"
"räkna valda"

är precis sådant Alpine ska göra.

Vi behöver inte konvertera 2 000 rader JS på en gång. Vi tar det när huvudsidorna fungerar.

Elevdelen är däremot den stora frågan

Där skulle jag vilja att vi tänker mer i elevens faktiska arbetsflöde än i modeller.

Ungefär:

Elev loggar in

→ ser vad som finns att göra

→ öppnar en uppgift

→ arbetar med frågorna

→ svar sparas löpande

→ lämnar in

→ uppgiften stängs enligt reglerna

→ eleven får återkoppling/XP när det är relevant

→ kan se tidigare arbete och sin progression.

Det är där Spåren egentligen blir ett färdigt system.

Och eftersom fråge/svar-strukturen och poängstrukturen redan finns, skulle jag inte börja med databasen. Jag skulle börja med att rita upp exakt:

Vad ser eleven på varje sida och vad kan eleven göra där?

När det är klart kan vi implementera det direkt mot det du redan har.

Så ja: du är närmare slutet än vad mängden småproblem just nu får det att kännas som. Men det är dags att byta arbetsläge från "förbättra arkitekturen" till "slutför produkten".


app/
│
├── __init__.py
├── base.py
├── config.py
├── extensions.py
├── models.py
│
├── services/
│   ├── __init__.py
│   ├── auth.py
│   ├── htmx.py
│   ├── students.py
│   ├── tags.py
│   └── utils.py
│
├── routes/
    ├── __init__.py.py
    ├── assignments.py
    ├── auth.py
    ├── dashboard.py
    ├── gamification.py
    ├── groups.py
    ├── media.py
    ├── questions.py
    ├── responses.py
    ├── statistics.py
    ├── students.py
    └── templates.py

Appen MinaElever är tänkt som ett sätt att samla omdömen om elever på ett samlat ställe. Omdömena kan göras i form av "assignments" som eleverna ser när det loggar in från sin egen enhet, eller "observations" som är lärarens verktyg för att kontinuerligt följa upp elever. Elevernas inloggningen görs första gången med en elevunik kod. Därefter sparas en cookie i elevens browser som gör så att hen loggar in automatiskt nästa gång webbsidan öppnas. 

TODO:
Först lokalt:
   Installera Alembic.
   Skapa första migrationen.
   Testa att databasen kan byggas från migrationerna.

Sedan HostUp:
   Kontrollera vilken Python-version HostUps Flask/Passenger-miljö erbjuder.
   Skapa Python-applikationen i cPanel.
   Klona GitHub-repot.
   Skapa virtual environment.
   Installera requirements.txt.
   Skapa MySQL-databasen och användaren i cPanel.
   Konfigurera .env på servern, inte i GitHub.
   Kör Alembic mot den nya databasen.
   Konfigurera upload/media-katalogen.
   Starta Flask via Passenger.
   Skapa ett lärarkonto och ett elevkonto.
   Testa det befintliga flödet på riktigt.

Elevvyn
Jag ser framför mig:

Hej Anna!

XP: 320
Nivå: 4
Aktuell streak: 5 dagar

--------------------------------

Mina uppgifter

[Algebra vecka 32]
[Starta]

--------------------------------

Fråga klassen

"Jag förstår inte varför..."

Svar:
Oskar:
"Jag tänkte så här..."

--------------------------------

Min progression

Du har förbättrat:
✓ Algebra
✓ Funktioner

Öva mer:
△ Geometri



FRAMTIDA CSS-STÄDNING

1. Kartlägga vad som faktiskt finns
Gå igenom:
- Bootstrap-regler och vilka delar av Bootstrap du använder.
- Egna regler i style.scss och delfilerna.
- TomSelects CSS och eventuella anpassningar.
- Regler som överlappar eller skriver över varandra.
- Regler som inte längre används.
2. Tydliggöra ansvarsfördelningen
Exempelvis:
Fil	Ansvar
_variables.scss	Egna färger, avstånd och designvariabler
_layout.scss	Sidstruktur, navigering och övergripande layout
_forms.scss	Formulär och inmatningsfält
_tables.scss	Tabeller
_autocomplete.scss	TomSelect och autocomplete
_print.scss	Utskriftsformat

Jag skulle också överväga en separat _components.scss för återanvändbara komponenter i Spåren.
3. Leta efter tekniska problem
Särskilt intressant är:
- Selektorer som träffar fler element än avsett.
- Onödigt hög specificitet och många !important.
- Regler som konkurrerar med Bootstrap eller TomSelect.
- Tillstånd som bara fungerar efter JavaScript-initiering.
- Dubblerade regler och gamla lösningar som blivit kvar.
4. Städa stegvis
Jag vill inte rekommendera en stor omskrivning. Vi bör först förstå vad som finns och sedan göra små, verifierbara ändringar. Behålla Bootstrap och dess versionsnivå, inte handredigera leverantörernas CSS och kontrollera att varje steg fungerar i appen.

Mitt förslag: När vi gör detta börjar vi med hela style.scss och samtliga egna SCSS-filer. Sedan kan vi följa importkedjan och vid behov jämföra med den kompilerade style.css.

Ladda gärna upp hela static/scss-mappen som en zip när du vill göra genomgången. Då kan vi granska strukturen som helhet i stället för att försöka lösa isolerade CSS-problem ett i taget. 

