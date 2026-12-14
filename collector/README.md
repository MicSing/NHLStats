# NHLStats Collector

Program na PC/Macu pri konzole, ktorý počas zápasu zapisuje udalosti do NHLStats cez API kľúč.
V ostrom režime sa udalosti zapíšu do NHLStats hneď (opraviť ich vieš v detaile zápasu ako ručný zápis).
S `--test` prídu iba ako **návrhy**: skóre, body ani štatistiky sa nezmenia, kým ich admin nepotvrdí.

Udalosti rozpoznáva z obrazu (OCR scoreboardu a bannerov, pozri `AUTOMATION_PLAN.md`, Fáza 4)
a dajú sa zadať aj krátkymi príkazmi z klávesnice.

```
Xbox ──HDMI──► capture karta ──USB──► OBS (stream/záznam, Replay Buffer)
                                        │ obs-websocket (screenshot + klip pri udalosti)
                                        ▼
                                   Collector ──HTTPS + X-Api-Key──► NHLStats API (návrhy)
                                                                         │
                                                         admin potvrdí / zamietne
```

## Inštalácia

Potrebuješ Python 3.11 alebo novší. Na Macu je `python3` zo systému (Xcode) často 3.9: vtedy
`pip install -e` skončí chybou „editable mode currently requires a setuptools-based build“. Nainštaluj
novší (`brew install python@3.12`) a venv vytvor ním.

```bash
cd collector
python3.12 -m venv .venv         # alebo iný Python 3.11+
python -m pip install --upgrade pip
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[ocr]"         # Pillow + pytesseract; Tesseract nainštaluj zvlášť (časť OCR)
cp config.example.toml config.toml
```

## Nastavenie

1. **API kľúč.** V NHLStats ako admin otvor *Admin → API kľúče* (`/admin/api-keys`) a vytvor kľúč
   (napr. „Collector PC“). Kľúč (`nhls_…`) sa ukáže **iba raz**. Vlož ho do `config.toml` alebo do
   premennej prostredia `NHLSTATS_API_KEY`. Tam ho aj zrušíš.
2. **Adresa API** v `config.toml` (`[api].url`).
3. **OBS (voliteľné).**
   - Xbox: *Settings → General → TV & display options → Video modes* → vypni *Allow HDCP*, inak capture karta ukáže čierny obraz.
   - OBS: pridaj capture kartu ako *Video Capture Device*.
   - OBS: *Nástroje → Nastavenia WebSocket servera* → zapni server, port 4455, heslo daj do `config.toml` (alebo `NHLSTATS_OBS_PASSWORD`).
   - OBS: *Nastavenia → Výstup → Replay Buffer* → zapni (napr. 20 s) a spusti *Start Replay Buffer*. Pri každej udalosti sa uloží klip.
   - Screenshoty sa ukladajú do `collector-data/match-<id>/`. Ukladá ich OBS, takže OBS musí bežať na tom istom počítači ako Collector.

## Spustenie

```bash
nhlcollector                 # ostrý režim: udalosti sa zapisujú priamo do NHLStats
nhlcollector --test          # testovací režim: udalosti idú iba ako návrhy na potvrdenie
```

**Ktorý zápas.** Collector sa spýta NHLStats na ďalší zápas (`GET /api/ingest/matches/next`, najprv
rozohraný, potom podľa dátumu a čísla zápasu) a čaká, kým sa objaví na obrazovke. Zo scoreboardu prečíta
skratky tímov (oblasť *Tímy*) a porovná ich s domácimi a hosťami zápasu:

- sedia → zápas sa začne a udalosti sa zapisujú do neho,
- nesedia → **chyba** („na obrazovke je TOR – MTL, ale ďalší zápas v NHLStats je #12 ITC – WIZ“), nič sa nezapisuje a čaká ďalej,
- po konci zápasu (FINAL) vypíše súhrn a čaká na ďalší zápas.

Ak hra ukazuje iné skratky ako NHLStats, nastav ich v `config.toml` v časti `[teams]`.
`--match 101,102,103` určí zápasy a ich poradie ručne (napr. na test nahrávky už odohraných zápasov);
tímy sa overujú aj vtedy. `--no-verify` overovanie vypne.

**Automatický zápis.** Keď appka vie, čo sa stalo (zmena skóre, banner gólu a asistencií, nájazd), zapíše
to sama po `--auto-after` sekundách hry (predvolene 20 s; dovtedy môže tip na stránke opraviť a banner
asistencií ho doplniť). Každá udalosť má istotu (High / Medium / Low): gól bez istého strelca sa zapíše
bez hráča a doplníš ho v detaile zápasu. `--auto-after 0` automatický zápis vypne.

## Test na nahrávke

```bash
nhlcollector --test --video zapasy.mp4 --match 101,102,103,104,105,106 --speed 0
```

- `--video` číta súbor cez **ffmpeg** (`brew install ffmpeg`, `apt install ffmpeg`, ffmpeg.org) namiesto OBS.
- `--speed 1` reálny čas, `4` štyrikrát rýchlejšie, `0` tak rýchlo, ako stíha OCR. Logika (čakanie na
  banner, 20 s do zápisu) beží v čase videa, takže rýchlosť výsledok nemení.
- `--start 1:23:45` začne od daného času, `--step 1` = sekundy videa medzi analyzovanými snímkami.
- Lokálna stránka ukazuje pozíciu vo videu a stav (čakám na zápas / chyba / hrá sa).

**Čierna skrinka.** Collector drží v pamäti posledných `--clip-seconds` (60) sekúnd obrazu, `--clip-fps` (5)
snímok za sekundu; OCR z nich analyzuje jednu za `--step` sekúnd. Pri každej zapísanej udalosti uloží klip okolo momentu, keď ju spoznal (nie keď sa zapísala),
20 s pred a 10 s po do `match-<id>/clips/` (mp4 cez ffmpeg, inak priečinok snímok): je na ňom aj to, kto mal
akú farbu krúžku pred gólom. `--clip-fps 0` čiernu skrinku vypne.

Každý beh si uloží výstup do `collector-data/run-<dátum-čas>/`: `log.txt` (všetky hlásenia s časom vo videu),
`readings.jsonl` (čo OCR prečítalo na každej snímke), `frames/` (snímka pri každej zmene skóre, tretiny,
tímov a pri banneri, plus vzorka každé 2 minúty), `summary.txt` (zapísané udalosti po zápasoch) a
`events.jsonl` (každá zapísaná udalosť s časom vo videu, keď sa stala). Má pár MB: keď niečo nesedí,
pošli tento priečinok a OCR sa doladí podľa neho.

### Test bez backendu (`--offline`)

Na test nahrávky netreba NHLStats, databázu ani žiadny súbor. Všetko sa zistí z videa:

```bash
nhlcollector --offline --video zaznam.mp4 --speed 0
```

- **Zápasy:** podľa tímov na scoreboarde. Tímy sa berú v poradí, v akom idú na zázname, a hostia sú
  hore. Keď sa na obrazovke objavia iné tímy, začne sa ďalší zápas. Keď sa tímy nedajú prečítať, zápas
  sa zapíše ako „? – ?“.
- **Používatelia:** každá farba krúžku je jeden používateľ (*žltý*, *zelený*, *tyrkysový*, …). Krúžok je
  používateľ, nikdy sa neurčuje podľa postu.
- **Hráči:** meno, ktoré sa pod krúžkom prečíta dvakrát po sebe, sa stane hráčom toho krúžku. V logu sa
  objaví „Nový hráč spod krúžku zelený: Roy“.
- **Náš tím:** zistí sa z prvého gólu, ktorý dá hráč spod krúžku. V logu: „Zistené: náš tím COL (gól Roy
  spod krúžku zelený)“. Dovtedy sa za náš berú domáci.
- Hráč nášho tímu, ktorého krúžok nebol videný, je spoluhráč ovládaný počítačom (AI). Jeho gól alebo asistencia
  sa zapíše s hráčom zo súpisky, ale bez používateľa, napr. „Mackenzie Blackwood (AI)“ – v NHLStats len ako
  štatistika (žiadne body ani peniaze). Meno, ktoré nie je na súpiske, ostane len v zhrnutí s poznámkou
  „(bez krúžku)“. Aj pri góloch súpera zostane meno strelca z bannera.

Na konci každého zápasu je v `summary.txt` riadok *Zistené z videa*: náš tím a hráči pod každým krúžkom.
Potom všetko skontroluj na videu (`nhlcollector label zaznam.mp4 --run collector-data/run-…`). Správne
potvrdíš, zlé označíš a čo chýba, doplníš.

Kto chce, môže dať aj súbor s tým, čo už vie (`--offline offline.json`): mená používateľov s farbami
(`users`), súpisku (`roster`), tím, za ktorý hráte (`hosted`), prípadne zoznam zápasov (`matches`).
Súbor sa dá stiahnuť z NHLStats: `nhlcollector offline-export --match 101,102 --out offline.json`.
S `--match` sa zápasy berú v poradí zo súboru.

### Celý postup: nechať to bežať a skontrolovať neskôr

1. Na lokálnej DB resetni zápasy z nahrávky (detail zápasu → *Resetovať*). Resetnutý zápas nemá dátum,
   preto ich Collectoru vymenuj cez `--match` v poradí, v akom sú na nahrávke. Inak by ako ďalší ponúkol
   iný otvorený zápas sezóny.
2. Spusti ostrý zápis bez `--test`, čo najrýchlejšie:
   `nhlcollector --video zapasy.mp4 --match 101,102,103,104,105,106 --speed 0`
   Collector všetko, čo spozná, po 20 s (v čase videa) zapíše sám. Na konci vypíše priečinok behu.
3. Kontrola na tom istom videu:
   `nhlcollector label zapasy.mp4 --run collector-data/run-<dátum-čas>`
   Udalosti, ktoré Collector zapísal (góly, tresty, bitky), sú v zozname modré. Kláves **N** skočí na ďalšiu
   neskontrolovanú, **Enter** = správne, **X** = zle (opýta sa, čo bolo zle). Čo Collector vynechal (aj
   hity), označ ako vždy klávesom **G**, **P**, **F**, **H**, ideálne aj s farbou krúžku **1–7**.
4. `nhlcollector label zapasy.mp4 --report` vypíše, koľko bolo správne, zle a vynechané. Pošli mi súbor
   `collector-data/labels/<video>.json` a priečinok behu. Podľa nich sa doladí OCR a z hitov sa začne
   učiť detektor hitov (ten zatiaľ nie je, hity sú zatiaľ iba tvoje značky).

Chyby oprav v NHLStats v detaile zápasu ako doteraz. Značky sú iba na meranie, do NHLStats nič neposielajú.

Hráčov zápasu (používateľov) treba mať v NHLStats pridaných do zápasu („Inicializovať používateľov“),
inak sa gól používateľa nedá potvrdiť.

## Lokálna stránka: čo appka vidí

**Prehrávanie záznamu (`--video`).** Pod obrazom je prehrávač:
- **Pauza / Prehrať** (aj medzerník). Pri pauze appka stojí, takže máš čas zareagovať na otázky.
- **±10 s, ±1 min** (aj šípky vľavo a vpravo, so Shiftom po minúte), posuvník a pole *skok na 1:23:45*.
  Po skoku sa scoreboard prečíta nanovo, takže skok sám nevytvorí gól ani periódu.
- **Rýchlosť** 0,5× až 4× alebo max.
- **Štítky hráčov** (aj kláves L): pri každom krúžku farba a meno hráča, ktorý sa pod ním počíta,
  napr. *červený: Roy*. Ak sa práve prečítalo niečo iné, je to v zátvorke (*čítam ROV*). *?* znamená,
  že meno sa ešte nepodarilo prečítať. Štítky sa dajú vypnúť.

Krúžky a mená sa čítajú 2,5× za sekundu videa (`--ring-fps`), scoreboard raz za sekundu (`--step`).
Čítania jednej snímky (tretina, čas, skóre, pásy presilovky, mená pod krúžkami) bežia naraz na viacerých
jadrách: `--ocr-threads 4` (predvolene). Každý Tesseract používa jedno jadro; pri streamovaní nechaj aspoň
polovicu jadier pre OBS (v OBS *Zobraziť → Štatistiky* majú „preskočené“ a „oneskorené“ snímky ostať na nule).
Z OBS sa berie obraz v plnom 1080p (`[obs] grab_width/grab_height`): mená pod krúžkami sú malé.
Meno sa hráčovi priradí, keď je rovnaké aspoň v 3 z posledných 7 čítaní. Krúžky sa hľadajú podľa
zeleného pásu výdrže pod každým z nich. Farby: modrá, červená, žltá (môže vyzerať ako oranžová),
zelená a tyrkysová.

Po spustení otvor **http://localhost:8787** (iný port: `--port 9000`, vypnúť: `--port 0`). Stránka beží iba na tvojom počítači.

- **Živý obraz z OBS** (asi 1 snímka za sekundu) s vyznačenými oblasťami, ktoré appka sleduje.
- **Kalibrácia:** klikni na oblasť (*Skóre*, *Čas*, *Tretina*, *Banner*, *Tímy*) a ťahaj myšou po obraze. Skóre označ tesne okolo čísel oboch tímov, bez času zápasu. Východzie oblasti sedia na scoreboard EA NHL vľavo hore (dva riadky tímov pod sebou, vpravo čas a pod ním tretina). Uloží sa do `collector-data/regions.json`.
- **Zmena skóre:** pruh ukazuje, ako veľmi sa oblasť skóre líši od posledného stabilného stavu. Keď prekročí prah (červená čiara, dá sa zmeniť) aspoň na 2 snímky, appka sa opýta.
- **Otázky:** karta so snímkou z toho momentu a tlačidlami *Náš gól / Gól súpera / Náš trest / Trest súpera*. Pri našej udalosti vyberieš používateľa a hráča (hráči na jeho pozícii sú prví), pri góle typ (bežný, presilovka, oslabenie) a voliteľne čas. *Nič sa nestalo* otázku zahodí. *Zapísať udalosť* otvorí otázku ručne.
- **Zapísané udalosti** so stavom: *neodoslané*, *čaká na potvrdenie*, *potvrdené*, *zamietnuté* (stav sa ťahá z NHLStats každých 5 s).
- Periódy, koniec zápasu a príkazy ako v termináli.

V testovacej fáze appka nerozpoznáva, kto skóroval: iba zistí, že sa skóre zmenilo, a opýta sa teba.
Tvoje odpovede sú zároveň podklad na neskoršie automatické rozpoznávanie.

## Čítanie scoreboardu (OCR)

S Tesseractom appka sama číta skóre, čas a tretinu a bannery gólov:

1. Nainštaluj Tesseract: Windows inštalátor z github.com/UB-Mannheim/tesseract/wiki, `brew install tesseract` alebo `apt install tesseract-ocr`.
2. `pip install -e ".[ocr]"`
3. Po spustení stránka ukáže, čo appka prečítala (časť *OCR*). Ak čísla nesedia, dolaď oblasti v kalibrácii.

**Automatická kalibrácia.** Na rôznych nahrávkach býva scoreboard posunutý o pár pixelov, a to stačí na
to, aby sa číslica orezala. Keď sa čas alebo skóre niekoľkokrát po sebe neprečítajú, Collector skúsi
oblasti scoreboardu posúvať po 4 px a nechá posun, pri ktorom sa čas aj skóre prečítajú. V logu sa
objaví „Oblasti scoreboardu som nastavil automaticky (posun …)“ a oblasti sa uložia.

Čo z toho vyplýva:

- Každá udalosť dostane presný čas a tretinu. Zmena tretiny, predĺženie, nájazdy a koniec zápasu sa zapíšu samé.
- **Tretina** sa nemení podľa jedného čítania nápisu (je drobný, „1ST“ sa občas prečíta ako „28T“). Ďalšia
  tretina platí, až keď čas dobehol (dvakrát 1:00 alebo menej), alebo keď hodiny po konci tretiny začnú znova
  od 20:00 (predĺženie od 5:00, iba pri nerozhodnom stave). Ide sa vždy iba o jednu tretinu dopredu.
- **Gól** je zmena skóre o +1 na jednej strane, a to iba keď scoreboard zároveň ukazuje tímy zápasu (na
  pauze a štatistikách sú na mieste skóre iné čísla). Iná zmena skóre, ktorá vydrží, sa iba zosynchronizuje
  a v logu je upozornenie.
- **Pauza a prestávka** („PAUSE COL 3 - VAN 1 / 1ST INTERMISSION“) sú kontrolný bod: tretina a skóre sa
  podľa nich opravia, gól, ktorý scoreboard nezachytil, sa doplní. V logu: „Kontrola podľa prestávky…“.
- **Bitky sa zatiaľ nezapisujú automaticky:** rozpoznávanie bitiek ešte nie je overené (na nahrávke z 8. 12.
  boli všetky nájdené bitky falošné – tresty, hity). Ukážu sa ako otázka na lokálnej stránke a zapíšu sa,
  iba keď ich potvrdíš; nepotvrdené ostanú v `events.jsonl` behu. `--auto-fights` automatický zápis zapne.
- **Formácia pri buly** (panel vľavo dole „LW B. NELSON / C N. KADRI / RW V. NICHUSHKIN“): hráči idú pod
  krúžky podľa farby postu – LW modrý, C žltý, RW červený, LD zelený, RD tyrkysový. Iba celá formácia
  (traja útočníci alebo dvaja obrancovia, všetci zo súpisky); oslabenie s dvomi útočníkmi sa nepoužije.
- **Strelec** z bannera gólu; keď ho banner nestihne, z karty „GOAL N. KADRI C#91“ nad hráčom (hľadá sa
  v celom obraze 12 s po veľkom nápise GOAL). Banner asistencií sa po góle číta zo všetkých snímok.
- Zápas sa začína 1. tretinou hneď, ako ho Collector spozná (púšťa sa od začiatku zápasu).
- **Tresty** podľa pásu vedľa scoreboardu: „POWER PLAY 2:00“ pri riadku tímu = trest druhého tímu (2, 4
  alebo 5 min podľa času). Kto ho dostal, doplní banner trestu, ak sa ukáže.
- Keď sa zmení skóre, appka vie, ktorý tím skóroval. Pri našom góle predvyplní strelca a asistencie z bannerov (gól a potom asistencie) a čas z okamihu, keď sa banner ukázal.
- **Ovládaný hráč (voliteľné):** niektoré herné režimy ukazujú vľavo dole box s číslom a menom ovládaného hráča. Ak ho máte, zapni `[vision] controlled_box = true`; appka ho potom stále číta. Keď banner strelca nemá alebo ho neprečíta, navrhne hráča, ktorý bol ovládaný tesne pred gólom.
- **Farby používateľov:** každý post má predvolenú farbu krúžku (C žltá, LD zelená, RD tyrkysová, LW modrá, RW červená). V sezóne ju môžeš používateľovi zmeniť (záložka *Používatelia*) a v detaile zápasu ešte raz len pre ten zápas. Collector dostane výslednú farbu s kontextom zápasu; výnimku pre jeden počítač dáš do `config.toml` v časti `[colors]`.
- Meno v banneri hľadá na súpiske sezóny. Používateľa určí podľa farieb, a keď ich nepozná, podľa pozície. Ak banner ukazuje prezývky, nastav ich v `config.toml` v časti `[aliases]`.
- Ktorý riadok scoreboardu patrí ktorému tímu, Collector zistí zo skratiek tímov pri overení zápasu.
  `[vision] home_first` je iba predvoľba (napr. pre `--no-verify`).
- Banner gólu a asistencií ukazuje čas **uplynutý** v tretine (13:13), scoreboard čas **zostávajúci**
  (6:47). Čas udalosti sa preto berie z posledného času prečítaného so skóre na obrazovke.
- V nájazdoch sa pri góle z bannera opýta, či skóroval náš hráč, a predvyplní ho.

Všetko sú len návrhy: na stránke ich potvrdíš alebo opravíš a v NHLStats ich ešte schváli admin.

## Bitky

Keď sa schyľuje k bitke, hra ukáže v dolnom rohu mená hráčov. Appka ten roh sleduje (oblasť *Bitka* v
kalibrácii; predvolene vľavo dole, nastav ju podľa nahrávky):

1. Keď v rohu dvakrát po sebe prečíta dve mená (alebo meno z našej súpisky), začne sledovať možnú bitku.
2. Počas nasledujúcich 25 sekúnd zaznamenáva na každom snímku polohu krúžkov používateľov.
3. Bije sa používateľ, ktorého krúžok bolo vidno najčastejšie. Ak krúžok nevidno, rozhodne podľa mena v rohu.
4. Výsledok sa odhadne z pohybu krúžku po bitke. Víťaz hneď odchádza na trestnú lavicu, takže sa krúžok
   rýchlo pohne. Porazený leží na ľade a dvíha sa pomaly, takže krúžok ešte chvíľu stojí.
5. Appka položí otázku *Bitka: Michal (Makar), vyhral?*. Uloží aj klip z čiernej skrinky s celou bitkou.

Keď je výsledok známy, bitka sa zapíše po čase sama ako ostatné udalosti, s istotou *Medium* (krúžok
videný) alebo *Low* (iba meno). Keď výsledok nevidno, otázka počká na teba. Ten istý nápis hneď po
bitke sa nepočíta ako ďalšia bitka. Ak výsledok nikto nedoplní do konca zápasu, bitka sa nezapíše
(NHLStats výsledok potrebuje). Zostane však v `events.jsonl` (`fightOutcome: null`) aj s krúžkom a menom
súpera, takže ju v `label` doplníš.

## Kto čo urobil: krúžky, presilovky, mínusy

Každá udalosť nesie používateľa aj farbu jeho krúžku, napríklad
`Michal (žltý, Nathan Roy), asist. Jano (zelený, Cale Makar) · v presilovke`. Používateľ sa určí vždy
podľa krúžku: podľa mena, ktoré bolo pod krúžkom prečítané naposledy, nikdy podľa postu. Asistencia sa
používateľovi pripíše, len ak jeho krúžok bol s tým hráčom videný.

| Udalosť | Čo sa zapíše |
|---|---|
| Gól | strelec, používateľ a farba; asistencie s farbami; či bol gól v presilovke alebo v oslabení |
| Gól súpera | či bol v našom oslabení a **komu mínus**: používateľ (a farba), ktorý vtedy sedel na trestnej lavici |
| Trest | náš (používateľ podľa krúžku) alebo súpera, počet minút (z nápisu, inak 2) |
| Bitka | kto sa bil (farba krúžku), proti komu (meno z rohu), výsledok |

Presilovka sa počíta z trestov prečítaných na obrazovke: trest trvá svoje minúty herného času (podľa
periódy a času na hodinách). Gól v presilovke ukončí prvý dvojminútový trest. Ak súper dá gól, kým
náš hráč sedí na trestnej lavici, mínus sa pripíše jeho používateľovi.

Všetko je v `summary.txt` aj v `events.jsonl`. Polia: `who`, `assists`, `opponent`, `strength`
(PP/SH/EV), `minusFor` (userId), `minus` (meno s farbou), `minutes`. Pri `--offline` bez súboru je
používateľ priamo farba krúžku.

Zatiaľ sa nerozpoznáva:
- **Hity.** Hra ich neohlasuje nápisom. Značkuj ich na stránke `label` (H) a z tých značiek sa neskôr
  dá naučiť detektor.
- **Kto bol faulovaný.** Hra ukazuje iba previnilca, nie obeť. Plusko za vybojovanú presilovku si
  označ ručne.
- **Presný tvar nápisu trestu v EA NHL.** Rozpoznáva sa podľa slov PENALTY / MINOR / MAJOR / TRIPPING /
  HOOKING / SLASHING / ROUGHING / INTERFERENCE / HOLDING. Ak hra píše iné, treba screenshot.

## Značkovanie hitov a bitiek

Hit ani bitka nemusia mať na obrazovke nápis. Aby sa ich appka naučila rozpoznať (a vedeli sme merať,
ako presne), treba príklady:

```bash
nhlcollector label zapasy.mp4          # stránka s prehrávačom na http://localhost:8788
nhlcollector label zapasy.mp4 --cut    # klip okolo každej značky (6 s pred, 3 s po, so zvukom)
```

Klávesy: **H** hit, **F** bitka, **G** gól, **P** trest, **O** iné, v momente, keď sa to stane (pokojne pauza
a krok späť). **1–7** priradí poslednej značke farbu krúžku hráča, ktorý to spravil. Medzera pauza,
←/→ ±5 s, `,`/`.` ±0,2 s, `[`/`]` rýchlosť, Backspace zmaže poslednú značku. Značky sú v
`collector-data/labels/<video>.json`, klipy v `collector-data/labels/<video>/`. NHLStats ani API kľúč netreba.
Ak prehliadač video neprehrá (napr. .mkv), prebaľ ho bez prekódovania: `ffmpeg -i in.mkv -c copy out.mp4`.

## Príkazy

| Príkaz | Význam |
|---|---|
| `g 2 mack` | náš gól: používateľ č. 2, hráč podľa časti mena (`pp` / `sh` pre presilovku / oslabenie) |
| `g` | náš gól bez strelca, doplníš ho pri potvrdení |
| `o` | gól súpera (`o pp`, `o sh`) |
| `g 2 mack a 1 kadri a 3 rant` | gól s asistenciami (najviac 2, `a <používateľ> <hráč>`) |
| `f 2 makar w` | bitka: `w` vyhral, `l` prehral, `d` nerozhodne (hráč je nepovinný) |
| `p 3 kadri` | náš trest |
| `po` | trest súpera |
| `so 1 rantanen` / `soo` | gól v nájazdoch náš / súpera |
| `n` | ďalšia perióda (P1 → P2 → P3 → OT) |
| `end`, `end ot`, `end so` | koniec zápasu |
| `@12:34` | čas z obrazovky, pridáš ku ktorémukoľvek príkazu |
| `x` | zruší poslednú ešte neodoslanú udalosť |
| `s` | stav: odoslané, čakajúce, potvrdené/zamietnuté na serveri |
| `u`, `h`, `q` | používatelia a súpiska, pomoc, koniec |

Ak hráč v mene nie je jednoznačný, Collector uprednostní hráča na pozícii používateľa (center → center).

## Keď vypadne internet

Každá udalosť sa najprv zapíše do `collector-data/match-<id>/outbox.json` a až potom sa odošle.
Neodoslané sa skúšajú znova každých 15 s a pri ďalšom spustení. Server rozpozná opakované odoslanie
(podľa `clientEventId`), takže nevzniknú duplicity.

## Potvrdzovanie v NHLStats

Kým nie je hotová obrazovka vo frontende, dá sa to cez API (JWT admina):

- `GET /api/matches/{matchId}/proposals?status=Proposed`
- `POST /api/matches/{matchId}/proposals/{id}/confirm` s voliteľnými opravami
  `{ "userId": 1, "rosterPlayerId": 2, "isOpponent": false, "goalType": "PowerPlay", "clearUser": false }`
- `POST /api/matches/{matchId}/proposals/{id}/reject`

Potvrdenie ide rovnakou cestou ako ručný zápis v aplikácii: gól používateľa vytvorí gól hráča a zvýši skóre,
trest vytvorí trest, gól a trest súpera a periódy idú ako udalosti tímu.
Body za gól v presilovke alebo oslabení (výber príjemcu bodu) zatiaľ treba pridať ručne.

**Asistencie a bitky sú iba štatistika**: nevytvárajú body ani peniaze. Súčty (góly, asistencie,
kanadské body G + A, bitky vyhraté/prehraté/nerozhodné) sú na `GET /api/seasons/{seasonId}/collector-stats`.
Tretina a čas z hodín sa po potvrdení uložia aj k udalosti v NHLStats.

## Testy

```bash
pip install -e ".[dev]"
pytest
```
