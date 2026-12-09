export type BetStatus = 'Pending' | 'Won' | 'Lost' | 'Cancelled'
export type LegStatus = BetStatus
export type ApiBetType =
    | 'TeamWin' | 'UserGoal' | 'UserPenalty' | 'TeamWinOrDraw' | 'UserPlusPoint' | 'UserMinusPoint' | 'TeamDraw'
    | 'MatchTotalGoals' | 'HostedShutoutWin' | 'OpponentShutoutWin'
    | 'UserPeriodGoal' | 'UserPeriodPenalty' | 'TeamPeriodGoal' | 'TeamPeriodPenalty'

/** Period of a period market: 1–3, 4 = overtime. */
export type MatchPeriod = 1 | 2 | 3 | 4

export type PeriodMarket = 'UserPeriodGoal' | 'UserPeriodPenalty' | 'TeamPeriodGoal' | 'TeamPeriodPenalty'

/** Odds that the target (user for UserPeriod*, team for TeamPeriod*) has at least one goal/penalty in the period. */
export interface PeriodOddsDto {
    market: PeriodMarket
    targetId: number
    period: MatchPeriod
    odds: number
}

export interface TeamWinOddsDto {
    homeTeamId: number
    homeOdds: number
    awayTeamId: number
    awayOdds: number
    drawOdds: number | null
    home1XOdds: number | null
    away1XOdds: number | null
}

export interface UserOddsDto {
    userId: number
    userName: string | null
    odds: number
    minOccasions: number
    effectiveOdds: number
    maxOccasions: number
}

export interface MatchTotalGoalsOddsDto {
    threshold: number
    odds: number
}

export interface MatchOddsDto {
    teamWin: TeamWinOddsDto | null
    userGoal: UserOddsDto[]
    userPenalty: UserOddsDto[]
    userPlusPoint: UserOddsDto[]
    userMinusPoint: UserOddsDto[]
    matchTotalGoals: MatchTotalGoalsOddsDto[]
    hostedShutoutWinOdds: number | null
    opponentShutoutWinOdds: number | null
    computedOn: string
    /** Only bettable period selections; empty until the season has enough period-tracked matches. */
    periodOdds?: PeriodOddsDto[] | null
}

export interface BettingBalanceDto {
    availableBalance: number
    maxWinCap: number
    totalPositiveCash: number
    totalWonProfit: number
    totalPendingStake: number
    totalLostStake: number
}

export interface BetLegDto {
    id: number
    matchId: number
    matchNumber: number
    seasonId: number
    homeTeamName: string | null
    awayTeamName: string | null
    betType: ApiBetType
    userId: number | null
    teamId: number | null
    targetName: string | null
    odds: number
    occasions: number
    status: LegStatus
    evaluatedOn: string | null
    isAnonymized?: boolean
    period?: number | null
}

export interface BetDto {
    id: string
    shortId: string
    createdBy: string
    createdByName: string
    stake: number
    totalOdds: number
    status: BetStatus
    wonAmount: number | null
    createdOn: string
    updatedOn: string | null
    evaluatedOn: string | null
    legs: BetLegDto[]
}

export interface CreateBetLegDto {
    matchId: number
    betType: ApiBetType
    userId?: number | null
    teamId?: number | null
    occasions?: number
    /** Odds shown to the user; the server rejects the ticket (409) if its current odds differ. */
    expectedOdds?: number
    period?: number
}

/** One leg whose odds moved between building the ticket and placing it (409 response body). */
export interface OddsChangedLegDto {
    legIndex: number
    matchId: number
    betType: ApiBetType
    userId: number | null
    teamId: number | null
    occasions: number
    expectedOdds: number
    currentOdds: number
    period?: number | null
}

export interface CreateBetDto {
    stake: number
    legs: CreateBetLegDto[]
}
