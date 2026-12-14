import type { PointType } from './pointReason'

export type GoalType = 'Regular' | 'PowerPlay' | 'ShortHanded' | 'Shootout'

export interface UserMatch {
    id: number
    userId: number
    userName: string | null
    matchId: number | null
    seasonId: number
}

export interface UserMatchPoint {
    id: number
    userMatchId: number
    pointReasonId: number
    pointReasonName: string | null
    pointType: PointType
    count: number
}

export interface UserMatchGoal {
    id: number
    userMatchId: number
    rosterPlayerId: number
    playerFirstName: string | null
    playerSurname: string | null
    count: number
    goalType: GoalType
}

export interface UserMatchPenalty {
    id: number
    userMatchId: number
    rosterPlayerId: number
    playerFirstName: string | null
    playerSurname: string | null
    count: number
}

export type FightOutcome = 'Won' | 'Lost' | 'Draw'

/** A fight a user's player took part in during a match (statistics only). */
export interface UserMatchFight {
    id: number
    userMatchId: number
    rosterPlayerId: number | null
    playerFirstName: string | null
    playerSurname: string | null
    outcome: FightOutcome
}

export interface CreateUserMatchFightDto {
    rosterPlayerId: number
    outcome: FightOutcome
}

export interface CreateUserMatchPointDto {
    pointReasonId: number
    count: number
}

export interface CreateUserMatchGoalDto {
    rosterPlayerId: number
    count: number
    goalType: GoalType
}

export interface CreateUserMatchPenaltyDto {
    rosterPlayerId: number
    count: number
}

/** GET /api/seasons/{seasonId}/matches/{matchId}/usermatches/details — one entry per user match. */
export interface UserMatchDetails {
    userMatch: UserMatch
    points: UserMatchPoint[]
    goals: UserMatchGoal[]
    penalties: UserMatchPenalty[]
    fights: UserMatchFight[]
}
