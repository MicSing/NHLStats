import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useToast } from '../../context/ToastContext'
import { ApiError } from '../../services/apiClient'
import { bettingService } from '../../services/bettingService'
import type { BettingBalanceDto, BetDto, CreateBetLegDto, MatchOddsDto, OddsChangedLegDto } from '../../types/bet'
import { bettingBlockReason, maxAllowedStake, netProfit, ticketWithinLimits } from '../../utils/bettingLimits'
import type { FutureMatch } from '../../types/match'
import { type DraftLeg, findPeriodConflict, isPeriodBetType, legKey, matchHasLegOfType, shutoutWinTypes, teamOutcomeTypes } from './bettingTypes'
import LiveTicketsSection from './LiveTicketsSection'
import MarketsSection from './MarketsSection'
import { loadDraft, saveDraft } from './draftStorage'
import TicketDraftSection from './TicketDraftSection'
import UpcomingMatchesSection from './UpcomingMatchesSection'

/** Pushed by the backend (SignalR "OddsUpdated") once a match's odds are recalculated and stored. */
export interface OddsUpdate {
    matchId: number
    /** Increments on every event so repeated updates for the same match still trigger a refetch. */
    seq: number
}

interface BettingTabProps {
    userId: number
    onBalanceChanged: (b: BettingBalanceDto) => void
    refreshKey?: number
    oddsUpdate?: OddsUpdate | null
}

async function resolveUpdatedLeg(
    leg: DraftLeg,
    match: FutureMatch | undefined,
    odds: MatchOddsDto | null,
): Promise<{ valid: boolean; updatedLeg?: DraftLeg }> {
    if (!match || !odds) {
        return { valid: false }
    }

    let newOdds: number | null = null
    let maxOccasions = leg.maxOccasions
    let minOccasions = leg.minOccasions

    if (isPeriodBetType(leg.betType)) {
        const target = leg.betType === 'TeamPeriodGoal' || leg.betType === 'TeamPeriodPenalty' ? leg.teamId : leg.userId
        newOdds = odds.periodOdds?.find((p) => p.market === leg.betType && p.targetId === target && p.period === leg.period)?.odds ?? null
    } else if (leg.betType === 'TeamWin') {
        if (leg.teamId === match.homeTeamId) newOdds = odds.teamWin?.homeOdds ?? null
        else if (leg.teamId === match.awayTeamId) newOdds = odds.teamWin?.awayOdds ?? null
    } else if (leg.betType === 'TeamWinOrDraw') {
        if (leg.teamId === match.homeTeamId) newOdds = odds.teamWin?.home1XOdds ?? null
        else if (leg.teamId === match.awayTeamId) newOdds = odds.teamWin?.away1XOdds ?? null
    } else if (leg.betType === 'TeamDraw') {
        newOdds = odds.teamWin?.drawOdds ?? null
    } else if (leg.betType === 'HostedShutoutWin') {
        newOdds = odds.hostedShutoutWinOdds
    } else if (leg.betType === 'OpponentShutoutWin') {
        newOdds = odds.opponentShutoutWinOdds
    } else if (leg.betType === 'MatchTotalGoals') {
        const row = odds.matchTotalGoals.find((g) => g.threshold === leg.occasions)
        newOdds = row?.odds ?? null
    } else if (
        leg.betType === 'UserGoal' ||
        leg.betType === 'UserPenalty' ||
        leg.betType === 'UserPlusPoint' ||
        leg.betType === 'UserMinusPoint'
    ) {
        const pool =
            leg.betType === 'UserGoal'
                ? odds.userGoal
                : leg.betType === 'UserPenalty'
                  ? odds.userPenalty
                  : leg.betType === 'UserPlusPoint'
                    ? odds.userPlusPoint
                    : odds.userMinusPoint
        const userOddsItem = pool.find((u) => u.userId === leg.userId)
        if (userOddsItem) {
            maxOccasions = userOddsItem.maxOccasions
            minOccasions = userOddsItem.minOccasions
            if (leg.occasions <= 1) {
                newOdds = userOddsItem.effectiveOdds
            } else {
                try {
                    const occ = await bettingService.getUserEventOddsForOccasions(
                        leg.matchId,
                        leg.betType,
                        leg.userId!,
                        leg.occasions,
                    )
                    newOdds = occ?.odds ?? null
                } catch {
                    newOdds = null
                }
            }
        }
    }

    if (newOdds == null || newOdds < 1) {
        return { valid: false }
    }

    return {
        valid: true,
        updatedLeg: {
            ...leg,
            odds: newOdds,
            minOccasions,
            maxOccasions,
        },
    }
}

/**
 * Re-prices the draft legs of one match with its current odds. Returns only the legs whose odds
 * changed; a leg that can't be priced right now keeps its odds (the server re-checks on placing).
 */
async function repriceMatchLegs(
    legs: DraftLeg[],
    match: FutureMatch | undefined,
    odds: MatchOddsDto,
): Promise<Map<string, DraftLeg>> {
    const repriced = new Map<string, DraftLeg>()
    for (const leg of legs) {
        if (leg.matchId !== match?.id) continue
        const evaluated = await resolveUpdatedLeg(leg, match, odds)
        if (evaluated.valid && evaluated.updatedLeg && evaluated.updatedLeg.odds !== leg.odds) {
            repriced.set(leg.key, evaluated.updatedLeg)
        }
    }
    return repriced
}

export default function BettingTab({ userId, onBalanceChanged, refreshKey, oddsUpdate }: BettingTabProps) {
    const { t } = useTranslation()
    const { success, error, warning, info } = useToast()

    const [matches, setMatches] = useState<FutureMatch[]>([])
    const [selectedMatchId, setSelectedMatchId] = useState<number | null>(null)
    const [oddsByMatch, setOddsByMatch] = useState<Record<number, MatchOddsDto | null>>({})
    // The unsent ticket is persisted per user, so it survives reloads, tab switches and odds
    // updates until it is placed or its matches start.
    const [initialDraft] = useState(() => loadDraft(userId))
    const [draftLegs, setDraftLegs] = useState<DraftLeg[]>(initialDraft.legs)
    const [stakeInput, setStakeInput] = useState<string>(initialDraft.stakeInput)
    const [activeBets, setActiveBets] = useState<BetDto[]>([])
    const [balance, setBalance] = useState<BettingBalanceDto | null>(null)
    const [showOddsWhenBlocked, setShowOddsWhenBlocked] = useState(false)

    const draftLegsRef = useRef(draftLegs)
    const selectedMatchIdRef = useRef(selectedMatchId)
    const matchesRef = useRef(matches)
    const oddsByMatchRef = useRef(oddsByMatch)
    useEffect(() => { draftLegsRef.current = draftLegs }, [draftLegs])
    useEffect(() => { selectedMatchIdRef.current = selectedMatchId }, [selectedMatchId])
    useEffect(() => { matchesRef.current = matches }, [matches])
    useEffect(() => { oddsByMatchRef.current = oddsByMatch }, [oddsByMatch])

    // The parent remounts this component per user (key={userId}), so userId is fixed here.
    useEffect(() => {
        saveDraft(userId, { legs: draftLegs, stakeInput })
    }, [userId, draftLegs, stakeInput])

    // Odds are precomputed and stored by the backend, which pushes an "OddsUpdated" event when
    // they change — so once a match's odds are loaded, selecting it again reuses them.
    const ensureOdds = useCallback(async (matchId: number) => {
        if (oddsByMatchRef.current[matchId]) return
        setOddsByMatch((prev) => {
            if (matchId in prev) return prev
            return { ...prev, [matchId]: null }
        })
        const odds = await bettingService.getMatchOdds(matchId)
        setOddsByMatch((prev) => ({ ...prev, [matchId]: odds }))
    }, [])

    useEffect(() => {
        const load = async () => {
            try {
                const [upcoming, active, bal] = await Promise.all([
                    bettingService.getUpcoming(7),
                    bettingService.listActive(),
                    bettingService.getBalance(),
                ])
                setMatches(upcoming)
                setActiveBets(active)
                setBalance(bal)
                onBalanceChanged(bal)
                // Drop restored draft legs whose match has already started.
                const upcomingIds = new Set(upcoming.map((m) => m.id))
                const currentDraft = draftLegsRef.current
                const keptLegs = currentDraft.filter((l) => upcomingIds.has(l.matchId))
                if (keptLegs.length !== currentDraft.length) {
                    setDraftLegs(keptLegs)
                    warning(t('betting.draftMatchClosed'))
                }
                if (upcoming.length > 0) {
                    setSelectedMatchId((prev) => prev ?? upcoming[0].id)
                    void ensureOdds(upcoming[0].id)
                }

                // A restored draft may carry odds that changed while the page was closed:
                // re-price it right away with the current odds of its matches.
                const draftMatchIds = [...new Set(keptLegs.map((l) => l.matchId))]
                if (draftMatchIds.length === 0) return
                const loaded = await Promise.all(
                    draftMatchIds.map(async (id) => [id, await bettingService.getMatchOdds(id)] as const),
                )
                setOddsByMatch((prev) => ({ ...prev, ...Object.fromEntries(loaded) }))
                const repriced = new Map<string, DraftLeg>()
                for (const [id, odds] of loaded) {
                    if (!odds) continue
                    const match = upcoming.find((m) => m.id === id)
                    for (const [key, leg] of await repriceMatchLegs(keptLegs, match, odds)) repriced.set(key, leg)
                }
                if (repriced.size > 0) {
                    setDraftLegs((prev) => prev.map((l) => repriced.get(l.key) ?? l))
                    info(t('betting.draftOddsUpdated'))
                }
            } catch {
                error(t('betting.loadError'))
            }
        }
        void load()
    }, [userId, ensureOdds, error, warning, info, t, onBalanceChanged])

    useEffect(() => {
        if (!refreshKey) return
        const refresh = async () => {
            try {
                const [upcoming, active, bal] = await Promise.all([
                    bettingService.getUpcoming(7),
                    bettingService.listActive(),
                    bettingService.getBalance(),
                ])
                setMatches(upcoming)
                setActiveBets(active)
                setBalance(bal)
                onBalanceChanged(bal)

                let currentSelectedId = selectedMatchIdRef.current
                if (currentSelectedId == null || !upcoming.some((m) => m.id === currentSelectedId)) {
                    currentSelectedId = upcoming.length > 0 ? upcoming[0].id : null
                    setSelectedMatchId(currentSelectedId)
                }

                if (currentSelectedId != null) void ensureOdds(currentSelectedId)

                // Odds for the remaining matches are being recalculated in the background; each
                // one arrives through an "OddsUpdated" event. Here we only drop draft legs whose
                // match is no longer open for betting.
                const upcomingIds = new Set(upcoming.map((m) => m.id))
                const currentDraft = draftLegsRef.current
                const keptLegs = currentDraft.filter((l) => upcomingIds.has(l.matchId))
                setOddsByMatch((prev) =>
                    Object.fromEntries(Object.entries(prev).filter(([id]) => upcomingIds.has(Number(id)))),
                )

                if (keptLegs.length !== currentDraft.length) {
                    setDraftLegs(keptLegs)
                    warning(t('betting.draftMatchClosed'))
                } else {
                    info(t('betting.oddsAutoRefreshed'))
                }
            } catch {
                /* silent */
            }
        }
        void refresh()
    }, [refreshKey, ensureOdds, onBalanceChanged, t, warning, info])

    useEffect(() => {
        if (!oddsUpdate) return
        const { matchId } = oddsUpdate
        const isRelevant =
            matchId in oddsByMatchRef.current ||
            matchesRef.current.some((m) => m.id === matchId) ||
            draftLegsRef.current.some((l) => l.matchId === matchId)
        if (!isRelevant) return

        let cancelled = false
        const apply = async () => {
            const odds = await bettingService.getMatchOdds(matchId)
            if (cancelled) return
            setOddsByMatch((prev) => ({ ...prev, [matchId]: odds }))
            // Odds could not be loaded (e.g. still being recalculated): keep the draft as it is.
            if (!odds) return

            const currentDraft = draftLegsRef.current
            if (!currentDraft.some((l) => l.matchId === matchId)) {
                if (selectedMatchIdRef.current === matchId) info(t('betting.oddsRecalculated'))
                return
            }

            // An odds update only re-prices the draft. Legs are removed only when their match is
            // no longer open for betting (handled by the match-completed refresh); a leg that
            // can't be re-priced right now keeps its odds and the server re-checks them on placing.
            const match = matchesRef.current.find((m) => m.id === matchId)
            const repriced = await repriceMatchLegs(currentDraft, match, odds)
            if (cancelled || repriced.size === 0) return

            setDraftLegs((prev) => prev.map((l) => repriced.get(l.key) ?? l))
            info(t('betting.draftOddsUpdated'))
        }
        void apply()
        return () => { cancelled = true }
    }, [oddsUpdate, t, info])

    const selectedMatch = matches.find((m) => m.id === selectedMatchId) ?? null
    const selectedOdds = selectedMatchId != null ? oddsByMatch[selectedMatchId] ?? null : null

    const totalOdds = useMemo(
        () => draftLegs.reduce((p, l) => Math.floor(p * l.odds * 100) / 100, 1),
        [draftLegs],
    )

    const stake = parseFloat(stakeInput)
    const stakeValid = Number.isFinite(stake) && stake > 0
    const potentialWin = stakeValid ? stake * totalOdds : 0

    const selectMatch = (id: number) => {
        setSelectedMatchId(id)
        void ensureOdds(id)
    }

    const addLeg = (leg: Omit<DraftLeg, 'key' | 'maxOccasions'> & { maxOccasions?: number }) => {
        const occasions = leg.occasions ?? 1
        const maxOccasions = leg.maxOccasions ?? occasions
        const key = legKey(leg.matchId, leg.betType, leg.userId ?? leg.teamId ?? null, occasions, leg.period)
        if (draftLegs.some((l) => l.key === key)) return
        const periodConflict = findPeriodConflict(draftLegs, leg, matches.find((m) => m.id === leg.matchId)?.hostedTeamId)
        if (periodConflict) {
            error(t(periodConflict))
            return
        }
        if (teamOutcomeTypes.includes(leg.betType)) {
            if (draftLegs.some((l) => l.matchId === leg.matchId && teamOutcomeTypes.includes(l.betType))) {
                error(t('betting.oneMatchResultPerMatch'))
                return
            }
            if (draftLegs.some((l) => l.matchId === leg.matchId && shutoutWinTypes.includes(l.betType))) {
                error(t('betting.cannotCombineTeamWinAndShutout'))
                return
            }
        }
        if (leg.betType === 'MatchTotalGoals' && matchHasLegOfType(draftLegs, leg.matchId, 'MatchTotalGoals')) {
            error(t('betting.oneGoalTotalPerMatch'))
            return
        }
        if (shutoutWinTypes.includes(leg.betType)) {
            if (draftLegs.some((l) => l.matchId === leg.matchId && shutoutWinTypes.includes(l.betType))) {
                error(t('betting.oneShutoutPerMatch'))
                return
            }
            if (draftLegs.some((l) => l.matchId === leg.matchId && teamOutcomeTypes.includes(l.betType))) {
                error(t('betting.cannotCombineTeamWinAndShutout'))
                return
            }
            if (leg.betType === 'HostedShutoutWin' &&
                draftLegs.some((l) => l.matchId === leg.matchId && l.betType === 'UserPlusPoint' && (l.occasions ?? 1) === 1)) {
                error(t('betting.cannotCombineShutoutAndPlusPoint'))
                return
            }
            if (leg.betType === 'OpponentShutoutWin' &&
                draftLegs.some((l) => l.matchId === leg.matchId && l.betType === 'UserMinusPoint' && (l.occasions ?? 1) === 1)) {
                error(t('betting.cannotCombineShutoutAndMinusPoint'))
                return
            }
        }
        if (leg.betType === 'UserPlusPoint') {
            if (matchHasLegOfType(draftLegs, leg.matchId, 'UserPlusPoint')) {
                error(t('betting.onePlusPointPerMatch'))
                return
            }
            if (occasions === 1 &&
                draftLegs.some((l) => l.matchId === leg.matchId && l.betType === 'HostedShutoutWin')) {
                error(t('betting.cannotCombineShutoutAndPlusPoint'))
                return
            }
        }
        if (leg.betType === 'UserMinusPoint') {
            if (matchHasLegOfType(draftLegs, leg.matchId, 'UserMinusPoint')) {
                error(t('betting.oneMinusPointPerMatch'))
                return
            }
            if (occasions === 1 &&
                draftLegs.some((l) => l.matchId === leg.matchId && l.betType === 'OpponentShutoutWin')) {
                error(t('betting.cannotCombineShutoutAndMinusPoint'))
                return
            }
        }
        setDraftLegs((prev) => [...prev, { ...leg, occasions, maxOccasions, key }])
    }

    const updateLegOccasions = (key: string, occasions: number, newOdds: number, maxOccasions: number) => {
        setDraftLegs((prev) =>
            prev.map((l) => {
                if (l.key !== key) return l
                const newKey = legKey(l.matchId, l.betType, l.userId ?? l.teamId ?? null, occasions, l.period)
                return { ...l, occasions, odds: newOdds, maxOccasions, key: newKey }
            }),
        )
    }

    const removeLeg = (key: string) => {
        setDraftLegs((prev) => prev.filter((l) => l.key !== key))
    }

    const clearDraft = () => {
        setDraftLegs([])
        setStakeInput('0')
    }

    const refreshAfterMutation = async () => {
        const [newActive, newBal] = await Promise.all([
            bettingService.listActive(),
            bettingService.getBalance(),
        ])
        setActiveBets(newActive)
        setBalance(newBal)
        onBalanceChanged(newBal)
    }

    // The server rejected the ticket because odds moved (e.g. an OddsUpdated push was missed):
    // re-price the draft with the current odds, reload those matches' markets and let the user
    // confirm the ticket again.
    const applyChangedOdds = (submittedLegs: DraftLeg[], changed: OddsChangedLegDto[]) => {
        const newOddsByKey = new Map<string, number>()
        for (const c of changed) {
            const leg = submittedLegs[c.legIndex]
            if (leg) newOddsByKey.set(leg.key, c.currentOdds)
        }
        setDraftLegs((prev) => prev.map((l) => (newOddsByKey.has(l.key) ? { ...l, odds: newOddsByKey.get(l.key)! } : l)))

        const matchIds = [...new Set(changed.map((c) => c.matchId))]
        void Promise.all(matchIds.map(async (id) => [id, await bettingService.getMatchOdds(id)] as const))
            .then((entries) => setOddsByMatch((prev) => ({ ...prev, ...Object.fromEntries(entries) })))
        warning(t('betting.oddsChangedOnPlace'))
    }

    const placeBet = async () => {
        if (draftLegs.length === 0 || !stakeValid) return
        const submittedLegs = draftLegs
        const payload = {
            stake,
            legs: submittedLegs.map<CreateBetLegDto>((l) => ({
                matchId: l.matchId,
                betType: l.betType,
                userId: l.userId ?? undefined,
                teamId: l.teamId ?? undefined,
                occasions: l.occasions,
                expectedOdds: l.odds,
                ...(l.period != null ? { period: l.period } : {}),
            })),
        }
        try {
            await bettingService.placeBet(payload)
            success(t('betting.betPlaced'))
            clearDraft()
            await refreshAfterMutation()
        } catch (err) {
            const changed = err instanceof ApiError && err.status === 409
                ? (err.body as { oddsChanged?: OddsChangedLegDto[] } | null)?.oddsChanged
                : undefined
            if (changed && changed.length > 0) applyChangedOdds(submittedLegs, changed)
            else error(t('betting.betError'))
        }
    }

    const cancelActive = async (id: string) => {
        try {
            await bettingService.cancelBet(id)
            success(t('betting.betCancelled'))
            await refreshAfterMutation()
        } catch {
            error(t('betting.betError'))
        }
    }

    const canCreate =
        draftLegs.length > 0 &&
        stakeValid &&
        (balance == null || ticketWithinLimits(balance, stake, totalOdds))

    const blockReason = balance != null ? bettingBlockReason(balance) : null
    const exceedsCap =
        balance != null && blockReason == null && stakeValid && draftLegs.length > 0 &&
        netProfit(stake, totalOdds) > balance.maxWinCap + 1e-9

    return (
        <div className="space-y-6">
            {blockReason && (
                <div className="space-y-3">
                    <div role="status" className="card p-3 border border-warning/40 bg-warning/10 text-sm text-warning">
                        {blockReason === 'noBalance' ? t('betting.limitNoBalance') : t('betting.limitNothingToWin')}
                    </div>
                    <button
                        type="button"
                        onClick={() => setShowOddsWhenBlocked((v) => !v)}
                        aria-expanded={showOddsWhenBlocked}
                        className="text-sm px-3 py-1.5 rounded border border-border bg-bg hover:bg-surface font-semibold"
                    >
                        {showOddsWhenBlocked ? t('betting.hideOdds') : t('betting.showOdds')}
                    </button>
                </div>
            )}

            {(!blockReason || showOddsWhenBlocked || activeBets.length > 0) && (
                <LiveTicketsSection tickets={activeBets} onCancel={cancelActive} />
            )}

            {(!blockReason || showOddsWhenBlocked) && (
                <>
                    <UpcomingMatchesSection
                        matches={matches}
                        selectedMatchId={selectedMatchId}
                        onSelect={selectMatch}
                    />

                    <MarketsSection
                        match={selectedMatch}
                        odds={selectedOdds}
                        currentUserId={userId}
                        matchHasTeamOutcome={
                            selectedMatchId != null &&
                            draftLegs.some(
                                (l) =>
                                    l.matchId === selectedMatchId &&
                                    teamOutcomeTypes.includes(l.betType),
                            )
                        }
                        matchHasGoalTotalLeg={selectedMatchId != null && matchHasLegOfType(draftLegs, selectedMatchId, 'MatchTotalGoals')}
                        matchHasPlusPointLeg={selectedMatchId != null && matchHasLegOfType(draftLegs, selectedMatchId, 'UserPlusPoint')}
                        matchHasMinusPointLeg={selectedMatchId != null && matchHasLegOfType(draftLegs, selectedMatchId, 'UserMinusPoint')}
                        matchHasShutoutLeg={
                            selectedMatchId != null &&
                            draftLegs.some((l) => l.matchId === selectedMatchId && shutoutWinTypes.includes(l.betType))
                        }
                        matchLegs={selectedMatchId != null ? draftLegs.filter((l) => l.matchId === selectedMatchId) : []}
                        onAddLeg={addLeg}
                    />

                    <TicketDraftSection
                        legs={draftLegs}
                        totalOdds={totalOdds}
                        stakeInput={stakeInput}
                        onStakeChange={setStakeInput}
                        onRemove={removeLeg}
                        onClear={clearDraft}
                        onCreate={placeBet}
                        canCreate={canCreate}
                        potentialWin={potentialWin}
                        maxStake={balance != null ? maxAllowedStake(balance, totalOdds) : undefined}
                        limitWarning={exceedsCap && balance != null
                            ? t('betting.limitExceedsCap', { cap: balance.maxWinCap.toFixed(2) })
                            : undefined}
                        onUpdateOccasions={updateLegOccasions}
                    />
                </>
            )}
        </div>
    )
}
