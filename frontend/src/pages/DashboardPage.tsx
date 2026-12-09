import { useEffect, useState } from 'react'
import type { Season } from '../types/season'
import type { DashboardData, RosterPenalizedByUser, RosterScorerByUser, UserSeasonStats } from '../types/stats'
import type { User } from '../types/user'
import { cacheService } from '../services/cacheService'
import SeasonSelector from '../components/SeasonSelector'
import PlusMinusChart from '../components/charts/PlusMinusChart'
import TrendChart from '../components/charts/TrendChart'
import BettingBalanceTrendChart from '../components/charts/BettingBalanceTrendChart'
import BetDeltaTrendChart from '../components/charts/BetDeltaTrendChart'
import TopScorersChart from '../components/charts/TopScorersChart'
import PenaltyLeadersChart from '../components/charts/PenaltyLeadersChart'
import EarningsChart from '../components/charts/EarningsChart'
import LoadingSpinner from '../components/LoadingSpinner'
import PageLayout from '../components/PageLayout'
import { useTranslation } from 'react-i18next'

const INCLUDE_NO_POINTS_SEASONS_KEY = 'dashboardIncludeNoPointsSeasons'

/** Seasons without plus/minus points only track goals and penalties, so they are hidden by default. */
function visibleSeasonsFor(seasons: Season[], includeNoPointsSeasons: boolean): Season[] {
    return includeNoPointsSeasons ? seasons : seasons.filter((s) => s.pointsEnabled !== false)
}

export default function DashboardPage() {
    const { t } = useTranslation()
    const [seasons, setSeasons] = useState<Season[]>([])
    const [users, setUsers] = useState<User[]>([])
    const [selectedSeasonId, setSelectedSeasonId] = useState<number | null>(null)
    const [dashboardData, setDashboardData] = useState<DashboardData | null>(null)
    const [loadingDashboard, setLoadingDashboard] = useState(true)
    const [includeNoPointsSeasons, setIncludeNoPointsSeasons] = useState(
        () => localStorage.getItem(INCLUDE_NO_POINTS_SEASONS_KEY) === 'true',
    )

    const visibleSeasons = visibleSeasonsFor(seasons, includeNoPointsSeasons)
    const hasNoPointsSeasons = seasons.some((s) => s.pointsEnabled === false)

    const handleSeasonChange = (seasonId: number | null) => {
        setSelectedSeasonId(seasonId)
    }

    const handleIncludeNoPointsSeasonsToggle = () => {
        const next = !includeNoPointsSeasons
        setIncludeNoPointsSeasons(next)
        setLoadingDashboard(true)
        localStorage.setItem(INCLUDE_NO_POINTS_SEASONS_KEY, String(next))
        // A hidden season can't stay selected: fall back to the latest visible one.
        const nextVisible = visibleSeasonsFor(seasons, next)
        if (selectedSeasonId != null && !nextVisible.some((s) => s.id === selectedSeasonId)) {
            setSelectedSeasonId(nextVisible[0]?.id ?? null)
        }
    }

    // Load supporting lookup data once.
    useEffect(() => {
        Promise.all([
            cacheService.getSeasons(),
            cacheService.getUsers(),
        ])
            .then(([fetchedSeasons, fetchedUsers]) => {
                setUsers(fetchedUsers)

                const sortedSeasons = [...fetchedSeasons].sort(
                    (a, b) => new Date(b.startedOn).getTime() - new Date(a.startedOn).getTime(),
                )
                setSeasons(sortedSeasons)

                const initialVisible = visibleSeasonsFor(
                    sortedSeasons,
                    localStorage.getItem(INCLUDE_NO_POINTS_SEASONS_KEY) === 'true',
                )
                if (initialVisible.length > 0) {
                    setSelectedSeasonId(initialVisible[0].id)
                }
            })
            .catch(() => {
                setUsers([])
                setSeasons([])
            })
    }, [])

    // (Re)load dashboard data whenever the no-points-seasons switch changes.
    useEffect(() => {
        let cancelled = false
        cacheService.getDashboardData(includeNoPointsSeasons)
            .then((dashboard) => {
                if (!cancelled) setDashboardData(dashboard)
            })
            .catch(() => {
                if (!cancelled) setDashboardData(null)
            })
            .finally(() => {
                if (!cancelled) setLoadingDashboard(false)
            })
        return () => {
            cancelled = true
        }
    }, [includeNoPointsSeasons])

    const safeDashboardData: DashboardData = dashboardData ?? {
        seasonStats: [],
        earningsBySeason: [],
        trendData: [],
        rosterScorers: [],
        rosterPenalized: [],
        allTimeStats: [],
        allTimeEarnings: {
            userEarnings: [],
            totalCollected: 0,
            canBeCollected: 0,
            totalExpenses: 0,
        },
        allTimePlusMinusTrend: [],
        allTimeRosterScorers: [],
        allTimeRosterPenalized: [],
        bettingBalanceTrend: [],
        allTimeBettingBalanceTrend: [],
        betDeltaTrend: [],
        allTimeBetDeltaTrend: [],
        plusMinusTrendBySeason: [],
        bettingTrendsBySeason: [],
    }

    const userNameById = new Map(users.map((u) => [u.id, u.name]))

    const selectedSeasonStats = selectedSeasonId
        ? safeDashboardData.seasonStats.find((s) => s.seasonId === selectedSeasonId)?.userStats ?? []
        : safeDashboardData.allTimeStats

    const plusMinusData: UserSeasonStats[] = selectedSeasonStats.map((stat) => ({
        userId: stat.userId,
        userName: userNameById.get(stat.userId) ?? `User ${stat.userId}`,
        totalPlus: stat.totalPlus,
        totalMinus: stat.totalMinus,
        earnings: 0,
        bettingBalance: 0,
    }))

    const rosterScorersData: RosterScorerByUser[] = selectedSeasonId
        ? safeDashboardData.rosterScorers
            .filter((scorer) => scorer.seasonId === selectedSeasonId)
            .map((scorer) => ({
                rosterPlayerId: scorer.rosterPlayerId,
                firstName: scorer.firstName,
                surname: scorer.surname,
                teamShortName: null,
                totalCount: scorer.totalCount,
                userCounts: scorer.userCounts,
            }))
        : safeDashboardData.allTimeRosterScorers.map((scorer) => ({
            rosterPlayerId: scorer.rosterPlayerId,
            firstName: scorer.firstName,
            surname: scorer.surname,
            teamShortName: null,
            totalCount: scorer.totalCount,
            userCounts: scorer.userCounts,
        }))

    const rosterPenalizedData: RosterPenalizedByUser[] = selectedSeasonId
        ? safeDashboardData.rosterPenalized
            .filter((penalized) => penalized.seasonId === selectedSeasonId)
            .map((penalized) => ({
                rosterPlayerId: penalized.rosterPlayerId,
                firstName: penalized.firstName,
                surname: penalized.surname,
                teamShortName: null,
                totalCount: penalized.totalCount,
                userCounts: penalized.userCounts,
            }))
        : safeDashboardData.allTimeRosterPenalized.map((penalized) => ({
            rosterPlayerId: penalized.rosterPlayerId,
            firstName: penalized.firstName,
            surname: penalized.surname,
            teamShortName: null,
            totalCount: penalized.totalCount,
            userCounts: penalized.userCounts,
        }))

    const plusMinusTrendBySeason = safeDashboardData.plusMinusTrendBySeason ?? []
    const bettingTrendsBySeason = safeDashboardData.bettingTrendsBySeason ?? []

    const trendData = selectedSeasonId
        ? (plusMinusTrendBySeason.find(s => s.seasonId === selectedSeasonId)?.trendData ?? [])
        : safeDashboardData.allTimePlusMinusTrend

    const bettingBalanceData = selectedSeasonId
        ? (bettingTrendsBySeason.find(s => s.seasonId === selectedSeasonId)?.bettingBalanceTrend ?? [])
        : safeDashboardData.allTimeBettingBalanceTrend

    const betDeltaData = selectedSeasonId
        ? (bettingTrendsBySeason.find(s => s.seasonId === selectedSeasonId)?.betDeltaTrend ?? [])
        : safeDashboardData.allTimeBetDeltaTrend

    return (
        <PageLayout>
            <div className="max-w-7xl mx-auto">
                {/* Header */}
                <div className="flex flex-col sm:flex-row items-start sm:items-center gap-3 sm:gap-4 mb-6">
                    <h1 className="text-xl sm:text-2xl font-bold text-primary">{t('dashboard.title')}</h1>
                    {visibleSeasons.length > 0 && (
                        <SeasonSelector
                            seasons={visibleSeasons}
                            selectedId={selectedSeasonId}
                            onChange={handleSeasonChange}
                        />
                    )}
                    {hasNoPointsSeasons && (
                        <div className="flex items-center gap-2 sm:ml-auto">
                            <button
                                type="button"
                                role="switch"
                                aria-checked={includeNoPointsSeasons}
                                aria-labelledby="dashboard-no-points-seasons-label"
                                onClick={handleIncludeNoPointsSeasonsToggle}
                                className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors ${
                                    includeNoPointsSeasons ? 'bg-primary' : 'bg-border'
                                }`}
                            >
                                <span
                                    className={`inline-block h-4 w-4 rounded-full bg-white transition-transform ${
                                        includeNoPointsSeasons ? 'translate-x-6' : 'translate-x-1'
                                    }`}
                                />
                            </button>
                            <span id="dashboard-no-points-seasons-label" className="text-sm text-text-muted">
                                {t('dashboard.includeNoPointsSeasons')}
                            </span>
                        </div>
                    )}
                </div>

                {/* Season-specific charts (2-column grid) */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 sm:gap-6 mb-3 sm:mb-6">
                    {/* Plus / Minus */}
                    <section className="card p-3 sm:p-6">
                        <h2 className="text-base font-medium text-text mb-4">{t('dashboard.plusMinusByPlayer')}</h2>
                        {loadingDashboard ? (
                            <LoadingSpinner size="sm" inline />
                        ) : (
                            <PlusMinusChart data={plusMinusData} />
                        )}
                    </section>

                    {/* Earnings */}
                    <section className="card p-3 sm:p-6" data-testid="earnings-section">
                        <h2 className="text-base font-medium text-text mb-4">
                            {selectedSeasonId ? t('dashboard.seasonEarnings') : t('dashboard.allTimeEarnings')}
                        </h2>
                        <EarningsChart
                            data={safeDashboardData.earningsBySeason}
                            selectedSeasonId={selectedSeasonId}
                            users={users}
                            seasons={seasons}
                            allTimeEarnings={safeDashboardData.allTimeEarnings}
                        />
                    </section>

                    {/* Top Scorers */}
                    {(loadingDashboard || rosterScorersData.length > 0) && (
                        <section className="card p-3 sm:p-6">
                            <h2 className="text-base font-medium text-text mb-4">{t('dashboard.topScorers')}</h2>
                            {loadingDashboard ? (
                                <LoadingSpinner size="sm" inline />
                            ) : (
                                <TopScorersChart data={rosterScorersData} />
                            )}
                        </section>
                    )}

                    {/* Penalty Leaders */}
                    {(loadingDashboard || rosterPenalizedData.length > 0) && (
                        <section className="card p-3 sm:p-6">
                            <h2 className="text-base font-medium text-text mb-4">{t('dashboard.penaltyLeaders')}</h2>
                            {loadingDashboard ? (
                                <LoadingSpinner size="sm" inline />
                            ) : (
                                <PenaltyLeadersChart data={rosterPenalizedData} />
                            )}
                        </section>
                    )}
                </div>

                {/* Plus / Minus Trend and Betting Trends */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 sm:gap-6 mb-3 sm:mb-6">
                    <section className="card p-3 sm:p-6">
                        <h2 className="text-base font-medium text-text mb-4">
                            {t('dashboard.plusTrend')} {selectedSeasonId ? t('dashboard.byWeek') : t('dashboard.bySeason')}
                        </h2>
                        {loadingDashboard ? (
                            <LoadingSpinner size="sm" inline />
                        ) : (
                            <TrendChart data={trendData} mode="plus" isWeekly={!!selectedSeasonId} totalPeriodMatches={trendData[0]?.totalPeriodMatches} />
                        )}
                    </section>
                    <section className="card p-3 sm:p-6">
                        <h2 className="text-base font-medium text-text mb-4">
                            {t('dashboard.minusTrend')} {selectedSeasonId ? t('dashboard.byWeek') : t('dashboard.bySeason')}
                        </h2>
                        {loadingDashboard ? (
                            <LoadingSpinner size="sm" inline />
                        ) : (
                            <TrendChart data={trendData} mode="minus" isWeekly={!!selectedSeasonId} totalPeriodMatches={trendData[0]?.totalPeriodMatches} />
                        )}
                    </section>
                    <section className="card p-3 sm:p-6">
                        <h2 className="text-base font-medium text-text mb-4">
                            {t('dashboard.bettingBalanceTrend')} {selectedSeasonId ? t('dashboard.byWeek') : t('dashboard.bySeason')}
                        </h2>
                        {loadingDashboard ? (
                            <LoadingSpinner size="sm" inline />
                        ) : (
                            <BettingBalanceTrendChart data={bettingBalanceData} showPayouts={!selectedSeasonId} />
                        )}
                    </section>
                    <section className="card p-3 sm:p-6">
                        <h2 className="text-base font-medium text-text mb-4">
                            {t('dashboard.betDeltaTrend')} {selectedSeasonId ? t('dashboard.byWeek') : t('dashboard.bySeason')}
                        </h2>
                        {loadingDashboard ? (
                            <LoadingSpinner size="sm" inline />
                        ) : (
                            <BetDeltaTrendChart data={betDeltaData} />
                        )}
                    </section>
                </div>
            </div>
        </PageLayout>
    )
}
