/**
 * Release notes shown to signed-in users ("Čo je nové").
 *
 * Write them for players, not developers: short, plain language, only what
 * changed for users (new features, fixes on the web). Leave out internal or
 * admin-only work (e.g. the Collector, API keys, admin match entry tools).
 *
 * Add a new entry at the TOP. `id` must be unique and sort chronologically
 * (use the release date, YYYY-MM-DD). An entry is shown only after a game night
 * has been played on or after its `date` (one "played week" of news); users then
 * see every such entry newer than the last one they closed. If no game night is
 * played, nothing new is shown and the entries wait for the next one.
 */
export interface ReleaseNote {
    id: string
    date: string
    items: { sk: string[]; en: string[] }
}

export const releaseNotes: ReleaseNote[] = [
    {
        id: '2026-12-14',
        date: '2026-12-14',
        items: {
            sk: [
                'Nové stávky na tretiny: môžeš staviť na gól alebo trest hráča či tímu v konkrétnej tretine aj v predĺžení. Ponuka stávok je rozdelená na karty Zápas, Hráči a Tretiny.',
                'Rozpísaný tiket sa už nestratí – zostane uložený aj po obnovení stránky alebo zmene kurzov.',
                'Maximálna výhra je obmedzená sumou, ktorú ti ešte zostáva vyzbierať. Ak sa práve nedá staviť, stránka stávok ti vysvetlí prečo.',
                'Na mobile sa v stávkach zobrazuje len najbližší zápas, ďalšie zápasy si rozbalíš tlačidlom.',
                'Prehľad: sezóny bez plus/mínus bodov sú predvolene skryté, zobraziť ich môžeš prepínačom.',
                'V tabuľke sezóny a zápasu pribudol stĺpec bitiek (vyhrané – prehraté).',
                'Financie: ak máš po vyplatení viac plusiek ako čiarok, rozdiel sa zobrazí ako tvoj kredit a odpočíta sa z ďalších čiarok.',
            ],
            en: [
                'New period bets: bet on a player or team scoring or taking a penalty in a specific period, including overtime. Betting markets are now split into Match, Players and Periods tabs.',
                'Your unfinished ticket is no longer lost – it stays saved after a page reload or odds change.',
                'The maximum win is limited to the amount you still have left to collect. If you can\'t bet right now, the betting page tells you why.',
                'On mobile, betting shows only the next match; tap the button to show the rest.',
                'Dashboard: seasons without plus/minus points are hidden by default; turn them on with a switch.',
                'The season and match tables have a new fights column (won – lost).',
                'Finance: if, after payouts, you have more plus points than minus points, the difference is shown as your credit and is taken off your next minus points.',
            ],
        },
    },
]
