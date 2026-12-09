import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { MatchOddsDto, PeriodMarket } from '../../types/bet'
import type { FutureMatch } from '../../types/match'
import { type DraftLeg, PERIODS, findPeriodConflict, periodLegLabel, periodShortLabel } from './bettingTypes'

type Kind = 'goal' | 'penalty'

interface Row {
    key: string
    name: string
    tag?: string
    market: PeriodMarket
    userId: number | null
    teamId: number | null
    /** Shown, but never selectable (e.g. the opponent for a match participant). */
    ineligible?: boolean
}

interface PeriodMarketsPanelProps {
    match: FutureMatch
    odds: MatchOddsDto | null
    currentUserId: number | null
    matchLegs: DraftLeg[]
    showUnavailable: boolean
    onAddLeg: (leg: Omit<DraftLeg, 'key' | 'maxOccasions'> & { maxOccasions?: number }) => void
}

/**
 * Period markets as one compact grid: teams and players as rows, periods (P1–P3, OT) as columns,
 * with a Goals / Penalties switch — so every period of every target can be compared at a glance.
 */
export default function PeriodMarketsPanel({ match, odds, currentUserId, matchLegs, showUnavailable, onAddLeg }: PeriodMarketsPanelProps) {
    const { t } = useTranslation()
    const [kind, setKind] = useState<Kind>('goal')

    const periodOdds = odds?.periodOdds ?? []
    if (periodOdds.length === 0) {
        return <p className="text-xs text-text-muted">{t('betting.periods.notAvailable')}</p>
    }

    const isUserInMatch = (match.userMatches ?? []).some((u) => u.userId === currentUserId)
    const hostedIsHome = match.hostedTeamId === match.homeTeamId
    const hostedIsAway = match.hostedTeamId === match.awayTeamId
    const opponentTeamId = hostedIsHome ? match.awayTeamId : hostedIsAway ? match.homeTeamId : null
    const opponentName = hostedIsHome ? match.awayTeamName : match.homeTeamName
    const hostedName = hostedIsHome ? match.homeTeamName : match.awayTeamName

    const teamMarket: PeriodMarket = kind === 'goal' ? 'TeamPeriodGoal' : 'TeamPeriodPenalty'
    const userMarket: PeriodMarket = kind === 'goal' ? 'UserPeriodGoal' : 'UserPeriodPenalty'

    const teamRows: Row[] = []
    if (match.hostedTeamId != null && (hostedIsHome || hostedIsAway)) {
        teamRows.push({ key: 'hosted', name: hostedName ?? '?', tag: t('betting.periods.ourTeam'), market: teamMarket, userId: null, teamId: match.hostedTeamId })
    }
    if (opponentTeamId != null) {
        teamRows.push({ key: 'opponent', name: opponentName ?? '?', tag: t('betting.periods.opponent'), market: teamMarket, userId: null, teamId: opponentTeamId, ineligible: isUserInMatch })
    }
    const userRows: Row[] = (match.userMatches ?? [])
        .filter((u) => u.userId !== currentUserId)
        .map((u) => ({ key: `u-${u.userId}`, name: u.userName ?? t('betting.unknownUser'), market: userMarket, userId: u.userId, teamId: null }))

    const oddsFor = (row: Row, period: number) =>
        periodOdds.find((p) => p.market === row.market && p.targetId === (row.teamId ?? row.userId) && p.period === period)?.odds ?? null

    const hasAnyOdds = (row: Row) => !row.ineligible && PERIODS.some((p) => oddsFor(row, p) != null)
    const visible = (rows: Row[]) => rows.filter((r) => showUnavailable || hasAnyOdds(r))

    const renderRow = (row: Row) => (
        <tr key={row.key} className="border-t border-border/60">
            <th scope="row" className="py-1.5 pr-2 text-left font-normal">
                <span className="text-sm break-words">{row.name}</span>
                {row.tag && <span className="ml-1.5 text-[10px] uppercase tracking-wide text-text-muted">{row.tag}</span>}
            </th>
            {PERIODS.map((period) => {
                const value = oddsFor(row, period)
                const leg = { matchId: match.id, betType: row.market, userId: row.userId, teamId: row.teamId, period }
                const selected = matchLegs.some((l) =>
                    l.betType === leg.betType && l.period === period && l.userId === leg.userId && l.teamId === leg.teamId)
                const conflict = selected ? null : findPeriodConflict(matchLegs, leg, match.hostedTeamId)
                const label = periodLegLabel(row.market, period, row.name, t)
                const disabled = row.ineligible || value == null || selected || conflict != null
                return (
                    <td key={period} className="py-1 px-0.5">
                        <button
                            type="button"
                            disabled={disabled}
                            aria-pressed={selected}
                            title={conflict ? t(conflict) : label}
                            aria-label={label}
                            onClick={() =>
                                value != null &&
                                onAddLeg({
                                    matchId: match.id,
                                    matchNumber: match.matchNumber,
                                    betType: row.market,
                                    userId: row.userId,
                                    teamId: row.teamId,
                                    period,
                                    label,
                                    odds: value,
                                    occasions: 1,
                                    minOccasions: 1,
                                })
                            }
                            className={`w-full rounded border px-1 py-1.5 text-xs sm:text-sm font-bold transition-colors ${
                                selected
                                    ? 'border-primary bg-primary/15 text-primary'
                                    : 'border-border bg-bg text-warning hover:border-primary hover:bg-primary/5 disabled:opacity-30 disabled:hover:border-border disabled:hover:bg-bg'
                            }`}
                        >
                            {value != null ? `×${value.toFixed(2)}` : '—'}
                        </button>
                    </td>
                )
            })}
        </tr>
    )

    const shownTeams = visible(teamRows)
    const shownUsers = visible(userRows)

    return (
        <div className="space-y-3">
            <div className="inline-flex rounded-lg border border-border p-0.5" role="group" aria-label={t('betting.periods.kind')}>
                {(['goal', 'penalty'] as const).map((k) => (
                    <button
                        key={k}
                        type="button"
                        aria-pressed={kind === k}
                        onClick={() => setKind(k)}
                        className={`px-3 py-1 text-xs font-bold rounded-md transition-colors ${kind === k ? 'bg-primary text-white' : 'text-text-muted hover:text-text'}`}
                    >
                        {t(k === 'goal' ? 'betting.goals' : 'betting.penalties')}
                    </button>
                ))}
            </div>

            {shownTeams.length === 0 && shownUsers.length === 0 ? (
                <p className="text-xs text-text-muted">{t('betting.periods.nothingBettable')}</p>
            ) : (
                <table className="w-full table-fixed">
                    <colgroup>
                        <col className="w-[34%]" />
                        {PERIODS.map((p) => <col key={p} />)}
                    </colgroup>
                    <thead>
                        <tr>
                            <th scope="col" className="text-left text-[10px] font-bold uppercase tracking-wider text-text-muted pb-1">
                                {t('betting.periods.who')}
                            </th>
                            {PERIODS.map((p) => (
                                <th key={p} scope="col" className="text-center text-[10px] font-bold uppercase tracking-wider text-text-muted pb-1">
                                    {periodShortLabel(p, t)}
                                </th>
                            ))}
                        </tr>
                    </thead>
                    <tbody>
                        {shownTeams.map(renderRow)}
                        {shownTeams.length > 0 && shownUsers.length > 0 && (
                            <tr aria-hidden="true"><td colSpan={5} className="pt-2" /></tr>
                        )}
                        {shownUsers.map(renderRow)}
                    </tbody>
                </table>
            )}
            <p className="text-[11px] text-text-muted">{t('betting.periods.hint')}</p>
        </div>
    )
}
