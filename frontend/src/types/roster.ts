export interface RosterPlayer {
    id: number
    firstName: string
    surname: string
    position: string | null
    teamId: number
    teamName: string | null
    teamShortName: string | null
    seasonId: number
    isActive: boolean
}

export interface CreateRosterPlayerDto {
    firstName: string
    surname: string
    position?: string | null
    teamId: number
}

export interface UpdateRosterPlayerDto {
    firstName: string
    surname: string
    position?: string | null
    teamId: number
    isActive: boolean
}

export interface CsvImportResultDto {
    imported: number
    errors: string[]
}

/** A roster player a user records most often in the current season (goals + penalties). */
export interface FrequentRosterPlayer {
    rosterPlayerId: number
    firstName: string
    surname: string
    count: number
}

/** GET /api/seasons/{seasonId}/stats/frequent-players — one entry per user. */
export interface UserFrequentPlayers {
    userId: number
    players: FrequentRosterPlayer[]
}
