import type { ApiBetType, BetDto, PeriodMarket } from '../../types/bet'

export interface DraftLeg {
    key: string
    matchId: number
    matchNumber: number
    betType: ApiBetType
    userId: number | null
    teamId: number | null
    label: string
    odds: number
    occasions: number
    minOccasions: number
    maxOccasions: number
    /** Period markets only: 1–3, 4 = overtime. */
    period?: number | null
}

export const teamOutcomeTypes: ApiBetType[] = ['TeamWin', 'TeamWinOrDraw', 'TeamDraw']
export const shutoutWinTypes: ApiBetType[] = ['HostedShutoutWin', 'OpponentShutoutWin']

// One MatchTotalGoals leg, and separately one UserPlusPoint / one UserMinusPoint leg, are allowed
// per match per ticket. Plus and minus are capped independently (a match can carry one of each).
export function matchHasLegOfType(draftLegs: DraftLeg[], matchId: number, betType: ApiBetType): boolean {
    return draftLegs.some((l) => l.matchId === matchId && l.betType === betType)
}

export function legKey(matchId: number, betType: ApiBetType, target: number | null, occasions = 1, period?: number | null): string {
    const base = `${matchId}:${betType}:${target ?? '-'}:${occasions}`
    return period != null ? `${base}:P${period}` : base
}

export const periodMarketTypes: PeriodMarket[] = ['UserPeriodGoal', 'UserPeriodPenalty', 'TeamPeriodGoal', 'TeamPeriodPenalty']
export const PERIODS = [1, 2, 3, 4] as const

export function isPeriodBetType(betType: ApiBetType): betType is PeriodMarket {
    return (periodMarketTypes as ApiBetType[]).includes(betType)
}

export type MarketTab = 'match' | 'players' | 'periods'

export const MARKET_TABS: MarketTab[] = ['match', 'players', 'periods']

/** Which market tab a ticket leg's market lives on — drives the per-tab "picked" counters. */
export function marketTabOf(betType: ApiBetType): MarketTab {
    if (isPeriodBetType(betType)) return 'periods'
    if (teamOutcomeTypes.includes(betType) || shutoutWinTypes.includes(betType) || betType === 'MatchTotalGoals') return 'match'
    return 'players'
}

type TFn = (k: string, opts?: Record<string, unknown>) => string

/** "P1", "P2", "P3", "OT" — short column header of a period. */
export function periodShortLabel(period: number, t: TFn): string {
    return period === 4 ? t('betting.periods.otShort') : t('betting.periods.short', { period })
}

/** "1. tretina" / "Predĺženie". */
export function periodLabel(period: number, t: TFn): string {
    return period === 4 ? t('betting.periods.overtime') : t('betting.periods.long', { period })
}

/** "Gól v 1. tretine: Jano" — label for a period leg. */
export function periodLegLabel(betType: PeriodMarket, period: number, targetName: string, t: TFn): string {
    const isGoal = betType === 'UserPeriodGoal' || betType === 'TeamPeriodGoal'
    const what = t(isGoal ? 'betting.periods.goalIn' : 'betting.periods.penaltyIn', { period: periodLabel(period, t) })
    return `${what}: ${targetName}`
}

type LegShape = Pick<DraftLeg, 'matchId' | 'betType' | 'userId' | 'teamId' | 'period'>

/**
 * Mirrors the server rule: a period leg can't sit on a ticket next to a leg of the same match that
 * (nearly) implies it — the same period selection, the same player's whole-match goal/penalty, or
 * the hosted team's goal/penalty in the same period. Returns the i18n key of the reason, or null.
 */
export function findPeriodConflict(draftLegs: LegShape[], leg: LegShape, hostedTeamId: number | null | undefined): string | null {
    const family = (bt: ApiBetType) =>
        bt === 'UserGoal' || bt === 'UserPeriodGoal' || bt === 'TeamPeriodGoal' ? 'goal'
            : bt === 'UserPenalty' || bt === 'UserPeriodPenalty' || bt === 'TeamPeriodPenalty' ? 'penalty'
                : null
    const fam = family(leg.betType)
    if (fam == null) return null
    const whole = fam === 'goal' ? 'UserGoal' : 'UserPenalty'
    const userPeriod = fam === 'goal' ? 'UserPeriodGoal' : 'UserPeriodPenalty'
    const teamPeriod = fam === 'goal' ? 'TeamPeriodGoal' : 'TeamPeriodPenalty'

    for (const other of draftLegs) {
        if (other.matchId !== leg.matchId || family(other.betType) !== fam) continue
        const pair = (a: ApiBetType, b: ApiBetType) =>
            (leg.betType === a && other.betType === b) || (leg.betType === b && other.betType === a)

        if (isPeriodBetType(leg.betType) && other.betType === leg.betType && other.period === leg.period
            && other.userId === leg.userId && other.teamId === leg.teamId) {
            return 'betting.periods.conflictSame'
        }
        if (pair(userPeriod, whole) && other.userId === leg.userId) {
            return 'betting.periods.conflictWholeMatch'
        }
        if (pair(userPeriod, teamPeriod) && other.period === leg.period) {
            const team = leg.betType === teamPeriod ? leg.teamId : other.teamId
            if (team === hostedTeamId) return 'betting.periods.conflictHostedTeam'
        }
    }
    return null
}

export function describeLeg(leg: DraftLeg, t: TFn): string {
    const matchTag = t('betting.matchNumber', { number: leg.matchNumber })
    const occasionsTag = leg.occasions > 1 ? ` (×${leg.occasions})` : ''
    return `${matchTag} · ${leg.label}${occasionsTag}`
}

export function describeApiLeg(leg: BetDto['legs'][number], t: TFn): string {
    const tag = t('betting.matchNumber', { number: leg.matchNumber })
    const occSuffix = leg.occasions > 1 ? ` (${leg.occasions}+)` : ''
    const kind = isPeriodBetType(leg.betType) && leg.period != null
        ? periodLegLabel(leg.betType, leg.period, leg.targetName ?? (leg.betType.startsWith('Team') ? t('betting.unknownTeam') : t('betting.unknownUser')), t)
        : leg.betType === 'TeamDraw'
            ? t('betting.drawLabel')
            : leg.betType === 'TeamWin' || leg.betType === 'TeamWinOrDraw'
                ? leg.targetName ?? t('betting.unknownTeam')
                : leg.betType === 'UserGoal'
                    ? `${t('betting.goals')}: ${leg.targetName ?? t('betting.unknownUser')}${occSuffix}`
                    : leg.betType === 'UserPenalty'
                        ? `${t('betting.penalties')}: ${leg.targetName ?? t('betting.unknownUser')}${occSuffix}`
                        : leg.betType === 'UserPlusPoint'
                            ? `${t('betting.plusPoints')}: ${leg.targetName ?? t('betting.unknownUser')}${occSuffix}`
                            : leg.betType === 'UserMinusPoint'
                                ? `${t('betting.minusPoints')}: ${leg.targetName ?? t('betting.unknownUser')}${occSuffix}`
                                : leg.betType === 'MatchTotalGoals'
                                    ? `${t('betting.totalGoals')}: ${leg.occasions}+`
                                    : leg.targetName ?? (leg.betType === 'HostedShutoutWin'
                                        ? t('betting.hostedShutoutWin')
                                        : t('betting.opponentShutoutWin'))
    return `${tag} · ${kind} @${leg.odds.toFixed(2)}`
}
