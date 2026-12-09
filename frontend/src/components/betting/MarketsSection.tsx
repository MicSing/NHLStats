import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { MatchOddsDto } from '../../types/bet'
import type { FutureMatch } from '../../types/match'
import { type DraftLeg, MARKET_TABS, type MarketTab, marketTabOf } from './bettingTypes'
import OddsButton from './OddsButton'
import PeriodMarketsPanel from './PeriodMarketsPanel'
import PlayerMarketRow from './PlayerMarketRow'


interface MarketsSectionProps {
    match: FutureMatch | null
    odds: MatchOddsDto | null
    currentUserId: number | null
    matchHasTeamOutcome: boolean
    matchHasGoalTotalLeg: boolean
    matchHasPlusPointLeg: boolean
    matchHasMinusPointLeg: boolean
    matchHasShutoutLeg: boolean
    /** This match's legs already on the ticket draft. */
    matchLegs?: DraftLeg[]
    onAddLeg: (leg: Omit<DraftLeg, 'key' | 'maxOccasions'> & { maxOccasions?: number }) => void
}

export default function MarketsSection({
    match, odds, currentUserId, matchHasTeamOutcome, matchHasGoalTotalLeg, matchHasPlusPointLeg, matchHasMinusPointLeg, matchHasShutoutLeg, matchLegs = [], onAddLeg,
}: MarketsSectionProps) {
    const { t } = useTranslation()
    const [showUnavailable, setShowUnavailable] = useState(false)
    const [tab, setTab] = useState<MarketTab>('match')

    if (!match) {
        return (
            <section className="card p-4">
                <p className="text-text-muted text-sm">{t('betting.selectMatchHint')}</p>
            </section>
        )
    }

    const isHostingHome = match.hostedTeamId === match.homeTeamId
    const isHostingAway = match.hostedTeamId === match.awayTeamId
    const homeOdds = odds?.teamWin?.homeOdds ?? null
    const awayOdds = odds?.teamWin?.awayOdds ?? null
    const drawOdds = odds?.teamWin?.drawOdds ?? null
    const home1XOdds = odds?.teamWin?.home1XOdds ?? null
    const away1XOdds = odds?.teamWin?.away1XOdds ?? null
    const matchTitle = `${match.homeTeamName ?? '?'} vs ${match.awayTeamName ?? '?'}`
    const isUserInMatch = (match.userMatches ?? []).some((u) => u.userId === currentUserId)
    const users = (match.userMatches ?? []).filter((u) => u.userId !== currentUserId)

    const homeLabel = `${t('betting.homeWin')} (${match.homeTeamName ?? '?'})`
    const awayLabel = `${t('betting.awayWin')} (${match.awayTeamName ?? '?'})`
    const home1XLabel = `${t('betting.home1X')} (${match.homeTeamName ?? '?'})`
    const away1XLabel = `${t('betting.away1X')} (${match.awayTeamName ?? '?'})`

    const hostedTeamName = isHostingHome ? match.homeTeamName : isHostingAway ? match.awayTeamName : null
    const opponentTeamName = isHostingHome ? match.awayTeamName : isHostingAway ? match.homeTeamName : null
    const hostedShutoutLabel = hostedTeamName != null && opponentTeamName != null
        ? t('betting.hostedShutoutWinNamed', { team: hostedTeamName, opponent: opponentTeamName })
        : t('betting.hostedShutoutWin')
    const opponentShutoutLabel = hostedTeamName != null && opponentTeamName != null
        ? t('betting.opponentShutoutWinNamed', { team: opponentTeamName, opponent: hostedTeamName })
        : t('betting.opponentShutoutWin')

    // "Unavailable" (no odds data / below-threshold probability) drives visibility — hidden unless
    // Show Unavailable is on. "Already picked elsewhere in this match" (matchHasX) never hides a
    // button; it only disables it, so the user can see why an option isn't selectable.
    const homeUnavailable = (isUserInMatch && !isHostingHome) || homeOdds == null || (homeOdds != null && homeOdds < 1)
    const drawUnavailable = isUserInMatch || drawOdds == null || drawOdds < 1
    const awayUnavailable = (isUserInMatch && !isHostingAway) || awayOdds == null || (awayOdds != null && awayOdds < 1)
    const home1XUnavailable = (isUserInMatch && !isHostingHome) || home1XOdds == null || (home1XOdds != null && home1XOdds < 1)
    const away1XUnavailable = (isUserInMatch && !isHostingAway) || away1XOdds == null || (away1XOdds != null && away1XOdds < 1)

    const homeDisabled = homeUnavailable || matchHasTeamOutcome || matchHasShutoutLeg
    const drawDisabled = drawUnavailable || matchHasTeamOutcome || matchHasShutoutLeg
    const awayDisabled = awayUnavailable || matchHasTeamOutcome || matchHasShutoutLeg
    const home1XDisabled = home1XUnavailable || matchHasTeamOutcome || matchHasShutoutLeg
    const away1XDisabled = away1XUnavailable || matchHasTeamOutcome || matchHasShutoutLeg

    const show1X2Section = showUnavailable || !homeUnavailable || !drawUnavailable || !awayUnavailable
    const show1XSection = showUnavailable || !home1XUnavailable || !away1XUnavailable

    return (
        <section className="card p-4 space-y-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <h2 className="text-sm font-bold uppercase tracking-wider text-text-muted break-words min-w-0">
                    {t('betting.marketsFor', { match: matchTitle })}
                </h2>
                <div className="flex items-center gap-3 flex-shrink-0">
                    <div className="flex items-center gap-2">
                        <span className="text-xs text-text-muted">{t('betting.showUnavailable')}</span>
                        <button
                            onClick={() => setShowUnavailable((v) => !v)}
                            aria-label={t('betting.showUnavailable')}
                            className={`w-8 h-4 rounded-full relative transition-colors ${showUnavailable ? 'bg-primary' : 'bg-surface border border-border'}`}
                        >
                            <span
                                className={`absolute top-0.5 left-0.5 w-3 h-3 rounded-full transition-all ${showUnavailable ? 'bg-white translate-x-4' : 'bg-text-muted translate-x-0'}`}
                            />
                        </button>
                    </div>
                    <span className="text-xs font-mono text-text-muted">
                        {t('betting.matchNumber', { number: match.matchNumber })}
                    </span>
                </div>
            </div>

            <div role="tablist" aria-label={t('betting.marketTabs.label')} className="flex gap-1 border-b border-border">
                {MARKET_TABS.map((key) => {
                    const picked = matchLegs.filter((l) => marketTabOf(l.betType) === key).length
                    const active = tab === key
                    return (
                        <button
                            key={key}
                            type="button"
                            role="tab"
                            id={`market-tab-${key}`}
                            aria-selected={active}
                            aria-controls={`market-panel-${key}`}
                            onClick={() => setTab(key)}
                            className={`-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-xs font-bold uppercase tracking-wider transition-colors ${
                                active ? 'border-primary text-primary' : 'border-transparent text-text-muted hover:text-text'
                            }`}
                        >
                            {t(`betting.marketTabs.${key}`)}
                            {picked > 0 && (
                                <span className="rounded-full bg-primary/15 px-1.5 text-[10px] leading-4 text-primary" aria-label={t('betting.marketTabs.picked', { count: picked })}>
                                    {picked}
                                </span>
                            )}
                        </button>
                    )
                })}
            </div>

            <div role="tabpanel" id={`market-panel-${tab}`} aria-labelledby={`market-tab-${tab}`} className="space-y-4">
            {tab === 'periods' && (
                <PeriodMarketsPanel
                    match={match}
                    odds={odds}
                    currentUserId={currentUserId}
                    matchLegs={matchLegs}
                    showUnavailable={showUnavailable}
                    onAddLeg={onAddLeg}
                />
            )}

            {tab === 'match' && (<>
            {/* 1 X 2 */}
            {show1X2Section && (
            <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-text-muted mb-2">
                    {t('betting.matchResult')}
                </h3>
                <div className="flex gap-2">
                    {(showUnavailable || !homeUnavailable) && (
                        <OddsButton
                            label={t('betting.betOnHomeShort')}
                            subLabel={match.homeTeamName ?? t('betting.homeTeam')}
                            odds={homeOdds}
                            disabled={homeDisabled}
                            title={homeLabel}
                            onClick={() =>
                                homeOdds != null &&
                                onAddLeg({
                                    matchId: match.id,
                                    matchNumber: match.matchNumber,
                                    betType: 'TeamWin',
                                    userId: null,
                                    teamId: match.homeTeamId,
                                    label: homeLabel,
                                    odds: homeOdds,
                                    occasions: 1,
                                    minOccasions: 1,
                                })
                            }
                        />
                    )}
                    {(showUnavailable || !drawUnavailable) && (
                        <OddsButton
                            label={t('betting.betOnDrawShort')}
                            subLabel={t('betting.drawLabel')}
                            odds={drawOdds}
                            disabled={drawDisabled}
                            title={t('betting.drawLabel')}
                            onClick={() =>
                                drawOdds != null &&
                                onAddLeg({
                                    matchId: match.id,
                                    matchNumber: match.matchNumber,
                                    betType: 'TeamDraw',
                                    userId: null,
                                    teamId: null,
                                    label: t('betting.drawLabel'),
                                    odds: drawOdds,
                                    occasions: 1,
                                    minOccasions: 1,
                                })
                            }
                        />
                    )}
                    {(showUnavailable || !awayUnavailable) && (
                        <OddsButton
                            label={t('betting.betOnAwayShort')}
                            subLabel={match.awayTeamName ?? t('betting.awayTeam')}
                            odds={awayOdds}
                            disabled={awayDisabled}
                            title={awayLabel}
                            onClick={() =>
                                awayOdds != null &&
                                onAddLeg({
                                    matchId: match.id,
                                    matchNumber: match.matchNumber,
                                    betType: 'TeamWin',
                                    userId: null,
                                    teamId: match.awayTeamId,
                                    label: awayLabel,
                                    odds: awayOdds,
                                    occasions: 1,
                                    minOccasions: 1,
                                })
                            }
                        />
                    )}
                </div>
            </div>
            )}

            {/* 1X / 2X (double chance) */}
            {show1XSection && (
            <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-text-muted mb-2">
                    {t('betting.doubleChance')}
                </h3>
                <div className="flex gap-2">
                    {(showUnavailable || !home1XUnavailable) && (
                        <OddsButton
                            label={t('betting.betOnHome1XShort')}
                            subLabel={`${match.homeTeamName ?? t('betting.homeTeam')} / ${t('betting.drawLabel')}`}
                            odds={home1XOdds}
                            disabled={home1XDisabled}
                            title={home1XLabel}
                            onClick={() =>
                                home1XOdds != null &&
                                onAddLeg({
                                    matchId: match.id,
                                    matchNumber: match.matchNumber,
                                    betType: 'TeamWinOrDraw',
                                    userId: null,
                                    teamId: match.homeTeamId,
                                    label: home1XLabel,
                                    odds: home1XOdds,
                                    occasions: 1,
                                    minOccasions: 1,
                                })
                            }
                        />
                    )}
                    {(showUnavailable || !away1XUnavailable) && (
                        <OddsButton
                            label={t('betting.betOnAway1XShort')}
                            subLabel={`${match.awayTeamName ?? t('betting.awayTeam')} / ${t('betting.drawLabel')}`}
                            odds={away1XOdds}
                            disabled={away1XDisabled}
                            title={away1XLabel}
                            onClick={() =>
                                away1XOdds != null &&
                                onAddLeg({
                                    matchId: match.id,
                                    matchNumber: match.matchNumber,
                                    betType: 'TeamWinOrDraw',
                                    userId: null,
                                    teamId: match.awayTeamId,
                                    label: away1XLabel,
                                    odds: away1XOdds,
                                    occasions: 1,
                                    minOccasions: 1,
                                })
                            }
                        />
                    )}
                </div>
            </div>
            )}

            {/* Match Total Goals */}
            {odds != null && odds.matchTotalGoals.length > 0 && (
            <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-text-muted mb-2">
                    {t('betting.totalGoals')}
                </h3>
                <div className="flex gap-2">
                    {odds.matchTotalGoals.map((g) => {
                        const disabled = matchHasGoalTotalLeg || g.odds < 1
                        if (!showUnavailable && g.odds < 1) return null
                        const label = `${g.threshold}+`
                        return (
                            <OddsButton
                                key={`goals-${g.threshold}`}
                                label={label}
                                subLabel={t('betting.goalsShort')}
                                odds={g.odds}
                                disabled={disabled}
                                title={`${t('betting.totalGoals')}: ${label}`}
                                onClick={() =>
                                    onAddLeg({
                                        matchId: match.id,
                                        matchNumber: match.matchNumber,
                                        betType: 'MatchTotalGoals',
                                        userId: null,
                                        teamId: null,
                                        label: `${t('betting.totalGoals')}: ${label}`,
                                        odds: g.odds,
                                        occasions: g.threshold,
                                        minOccasions: g.threshold,
                                    })
                                }
                            />
                        )
                    })}
                </div>
            </div>
            )}

            {/* Shutout Win */}
            {(() => {
                const hostedShutoutUnavailable = (odds?.hostedShutoutWinOdds ?? 0) < 1
                // Match participants are not eligible to bet OpponentShutoutWin at all — treat that
                // as unavailable (hidden) rather than merely disabled, same as home/away eligibility.
                const opponentShutoutUnavailable = isUserInMatch || (odds?.opponentShutoutWinOdds ?? 0) < 1
                const showShutoutSection = showUnavailable || !hostedShutoutUnavailable || !opponentShutoutUnavailable
                return showShutoutSection && (
                    <div>
                        <h3 className="text-xs font-bold uppercase tracking-wider text-text-muted mb-2">
                            {t('betting.shutoutWinHeader')}
                        </h3>
                        <div className="flex gap-2">
                            {(showUnavailable || !hostedShutoutUnavailable) && (
                                <OddsButton
                                    label={isHostingHome ? t('betting.betOnHomeShort') : t('betting.betOnAwayShort')}
                                    subLabel={hostedTeamName ? `${hostedTeamName} (${t('betting.shutoutShort')})` : t('betting.hostedShutoutWin')}
                                    odds={odds?.hostedShutoutWinOdds ?? null}
                                    disabled={matchHasShutoutLeg || matchHasTeamOutcome || hostedShutoutUnavailable}
                                    title={hostedShutoutLabel}
                                    onClick={() =>
                                        odds?.hostedShutoutWinOdds != null &&
                                        onAddLeg({
                                            matchId: match.id,
                                            matchNumber: match.matchNumber,
                                            betType: 'HostedShutoutWin',
                                            userId: null,
                                            teamId: null,
                                            label: hostedShutoutLabel,
                                            odds: odds.hostedShutoutWinOdds,
                                            occasions: 1,
                                            minOccasions: 1,
                                        })
                                    }
                                />
                            )}
                            {(showUnavailable || !opponentShutoutUnavailable) && (
                                <OddsButton
                                    label={isHostingHome ? t('betting.betOnAwayShort') : t('betting.betOnHomeShort')}
                                    subLabel={opponentTeamName ? `${opponentTeamName} (${t('betting.shutoutShort')})` : t('betting.opponentShutoutWin')}
                                    odds={odds?.opponentShutoutWinOdds ?? null}
                                    disabled={matchHasShutoutLeg || matchHasTeamOutcome || opponentShutoutUnavailable}
                                    title={opponentShutoutLabel}
                                    onClick={() =>
                                        odds?.opponentShutoutWinOdds != null &&
                                        onAddLeg({
                                            matchId: match.id,
                                            matchNumber: match.matchNumber,
                                            betType: 'OpponentShutoutWin',
                                            userId: null,
                                            teamId: null,
                                            label: opponentShutoutLabel,
                                            odds: odds.opponentShutoutWinOdds,
                                            occasions: 1,
                                            minOccasions: 1,
                                        })
                                    }
                                />
                            )}
                        </div>
                    </div>
                )
            })()}
            </>)}

            {/* User markets */}
            {tab === 'players' && (
            <div className={`grid grid-cols-1 gap-4 ${isUserInMatch && !showUnavailable ? 'md:grid-cols-2' : 'md:grid-cols-2 xl:grid-cols-4'}`}>
                <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-text-muted mb-2">
                        {t('betting.goals')}
                    </h3>
                    {users.length === 0 ? (
                        <p className="text-xs text-text-muted">{t('betting.noUsers')}</p>
                    ) : (
                        <div className="space-y-1">
                            {users.map((u) => {
                                const entry = odds?.userGoal.find((x) => x.userId === u.userId)
                                const raw = entry?.odds ?? null
                                if (!showUnavailable && (entry == null || entry.effectiveOdds < 1)) return null
                                const displayOdds = entry?.effectiveOdds ?? raw
                                const occasions = entry?.minOccasions ?? 1
                                return (
                                    <PlayerMarketRow
                                        key={`goal-${u.userId}`}
                                        name={u.userName ?? t('betting.unknownUser')}
                                        odds={displayOdds}
                                        occasionsBadge={occasions > 1 ? occasions : undefined}
                                        disabledReason={t('betting.marketUnavailable')}
                                        onAdd={() =>
                                            displayOdds != null &&
                                            onAddLeg({
                                                matchId: match.id,
                                                matchNumber: match.matchNumber,
                                                betType: 'UserGoal',
                                                userId: u.userId,
                                                teamId: null,
                                                label: `${t('betting.goals')}: ${u.userName ?? '?'}`,
                                                odds: displayOdds,
                                                occasions,
                                                minOccasions: occasions,
                                                maxOccasions: entry?.maxOccasions ?? occasions,
                                            })
                                        }
                                    />
                                )
                            })}
                        </div>
                    )}
                </div>
                <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-text-muted mb-2">
                        {t('betting.penalties')}
                    </h3>
                    {users.length === 0 ? (
                        <p className="text-xs text-text-muted">{t('betting.noUsers')}</p>
                    ) : (
                        <div className="space-y-1">
                            {users.map((u) => {
                                const entry = odds?.userPenalty.find((x) => x.userId === u.userId)
                                const raw = entry?.odds ?? null
                                if (!showUnavailable && (entry == null || entry.effectiveOdds < 1)) return null
                                const displayOdds = entry?.effectiveOdds ?? raw
                                const occasions = entry?.minOccasions ?? 1
                                return (
                                    <PlayerMarketRow
                                        key={`pen-${u.userId}`}
                                        name={u.userName ?? t('betting.unknownUser')}
                                        odds={displayOdds}
                                        occasionsBadge={occasions > 1 ? occasions : undefined}
                                        disabledReason={t('betting.marketUnavailable')}
                                        onAdd={() =>
                                            displayOdds != null &&
                                            onAddLeg({
                                                matchId: match.id,
                                                matchNumber: match.matchNumber,
                                                betType: 'UserPenalty',
                                                userId: u.userId,
                                                teamId: null,
                                                label: `${t('betting.penalties')}: ${u.userName ?? '?'}`,
                                                odds: displayOdds,
                                                occasions,
                                                minOccasions: occasions,
                                                maxOccasions: entry?.maxOccasions ?? occasions,
                                            })
                                        }
                                    />
                                )
                            })}
                        </div>
                    )}
                </div>
                {(!isUserInMatch || showUnavailable) && (
                <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-text-muted mb-2">
                        {t('betting.plusPoints')}
                    </h3>
                    {users.length === 0 ? (
                        <p className="text-xs text-text-muted">{t('betting.noUsers')}</p>
                    ) : (
                        <div className="space-y-1">
                            {users.map((u) => {
                                const entry = odds?.userPlusPoint.find((x) => x.userId === u.userId)
                                const raw = entry?.odds ?? null
                                if (!showUnavailable && (entry == null || entry.effectiveOdds < 1)) return null
                                const displayOdds = entry?.effectiveOdds ?? raw
                                const occasions = entry?.minOccasions ?? 1
                                return (
                                    <PlayerMarketRow
                                        key={`plus-${u.userId}`}
                                        name={u.userName ?? t('betting.unknownUser')}
                                        odds={displayOdds}
                                        occasionsBadge={occasions > 1 ? occasions : undefined}
                                        disabledReason={t('betting.marketUnavailable')}
                                        forceDisabled={isUserInMatch || matchHasPlusPointLeg}
                                        onAdd={() =>
                                            displayOdds != null &&
                                            onAddLeg({
                                                matchId: match.id,
                                                matchNumber: match.matchNumber,
                                                betType: 'UserPlusPoint',
                                                userId: u.userId,
                                                teamId: null,
                                                label: `${t('betting.plusPoints')}: ${u.userName ?? '?'}`,
                                                odds: displayOdds,
                                                occasions,
                                                minOccasions: occasions,
                                                maxOccasions: entry?.maxOccasions ?? occasions,
                                            })
                                        }
                                    />
                                )
                            })}
                        </div>
                    )}
                </div>
                )}
                {(!isUserInMatch || showUnavailable) && (
                <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-text-muted mb-2">
                        {t('betting.minusPoints')}
                    </h3>
                    {users.length === 0 ? (
                        <p className="text-xs text-text-muted">{t('betting.noUsers')}</p>
                    ) : (
                        <div className="space-y-1">
                            {users.map((u) => {
                                const entry = odds?.userMinusPoint.find((x) => x.userId === u.userId)
                                const raw = entry?.odds ?? null
                                if (!showUnavailable && (entry == null || entry.effectiveOdds < 1)) return null
                                const displayOdds = entry?.effectiveOdds ?? raw
                                const occasions = entry?.minOccasions ?? 1
                                return (
                                    <PlayerMarketRow
                                        key={`minus-${u.userId}`}
                                        name={u.userName ?? t('betting.unknownUser')}
                                        odds={displayOdds}
                                        occasionsBadge={occasions > 1 ? occasions : undefined}
                                        disabledReason={t('betting.marketUnavailable')}
                                        forceDisabled={isUserInMatch || matchHasMinusPointLeg}
                                        onAdd={() =>
                                            displayOdds != null &&
                                            onAddLeg({
                                                matchId: match.id,
                                                matchNumber: match.matchNumber,
                                                betType: 'UserMinusPoint',
                                                userId: u.userId,
                                                teamId: null,
                                                label: `${t('betting.minusPoints')}: ${u.userName ?? '?'}`,
                                                odds: displayOdds,
                                                occasions,
                                                minOccasions: occasions,
                                                maxOccasions: entry?.maxOccasions ?? occasions,
                                            })
                                        }
                                    />
                                )
                            })}
                        </div>
                    )}
                </div>
                )}
            </div>
            )}
            </div>
        </section>
    )
}
