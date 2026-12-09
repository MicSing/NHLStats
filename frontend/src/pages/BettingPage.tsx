import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import PageLayout from '../components/PageLayout'
import ArchiveTab from '../components/betting/ArchiveTab'
import BettingTab from '../components/betting/BettingTab'
import SummaryTab from '../components/betting/SummaryTab'
import TicketsTab from '../components/betting/TicketsTab'
import { useAuth } from '../context/AuthContext'
import { useSeasonEventNotifications } from '../hooks/useSeasonEventNotifications'
import { cacheService } from '../services/cacheService'
import type { BettingBalanceDto } from '../types/bet'
import type { OddsUpdate } from '../components/betting/BettingTab'

type Tab = 'betting' | 'archive' | 'tickets' | 'summary'

export default function BettingPage() {
    const { t } = useTranslation()
    const { user } = useAuth()
    const [searchParams, setSearchParams] = useSearchParams()

    const userId = user?.userId ?? null

    const [activeSeasonId, setActiveSeasonId] = useState<number | null>(null)
    const [refreshKey, setRefreshKey] = useState(0)
    const [oddsUpdate, setOddsUpdate] = useState<OddsUpdate | null>(null)

    useEffect(() => {
        cacheService.getSeasons().then(seasons => {
            const active = seasons.find(s => s.status === 'Active') ?? seasons.at(-1)
            if (active) setActiveSeasonId(active.id)
        }).catch(() => { /* ignore */ })
    }, [])

    const handleOddsUpdated = useCallback((matchId: number) => {
        setOddsUpdate(prev => ({ matchId, seq: (prev?.seq ?? 0) + 1 }))
    }, [])

    useSeasonEventNotifications(activeSeasonId, {
        onMatchCompleted: () => setRefreshKey(k => k + 1),
        onOddsUpdated: handleOddsUpdated,
    })

    const rawTab = searchParams.get('tab')
    const tab: Tab =
        rawTab === 'archive' || rawTab === 'tickets' || rawTab === 'summary'
            ? rawTab
            : userId ? 'betting' : 'tickets'

    const [balance, setBalance] = useState<BettingBalanceDto | null>(null)

    const setTab = (next: Tab) => {
        setSearchParams(prev => {
            const p = new URLSearchParams(prev)
            p.set('tab', next)
            // Tickets and Summary share the same filter params so switching between
            // them keeps the current filters; clear them when leaving both.
            if (next !== 'tickets' && next !== 'summary') {
                ['id','userId','matchNumber','seasonId','week','status','structure','betType',
                 'stakeMin','stakeMax','oddsMin','oddsMax','winMin','winMax',
                 'sortBy','sortDir','page'].forEach(k => p.delete(k))
            }
            return p
        })
    }

    return (
        <PageLayout>
            <div className="space-y-6">
                <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 border-b border-border pb-3">
                    <div className="flex gap-1 rounded-lg bg-surface p-1 border border-border overflow-x-auto no-scrollbar">
                        {userId && (
                            <>
                                <button
                                    onClick={() => setTab('betting')}
                                    className={`px-3 sm:px-4 py-1.5 text-xs sm:text-sm font-semibold rounded transition-colors whitespace-nowrap ${
                                        tab === 'betting' ? 'bg-primary text-white' : 'text-text-muted hover:text-text'
                                    }`}
                                >
                                    {t('betting.tabBetting')}
                                </button>
                                <button
                                    onClick={() => setTab('archive')}
                                    className={`px-3 sm:px-4 py-1.5 text-xs sm:text-sm font-semibold rounded transition-colors whitespace-nowrap ${
                                        tab === 'archive' ? 'bg-primary text-white' : 'text-text-muted hover:text-text'
                                    }`}
                                >
                                    {t('betting.tabArchive')}
                                </button>
                            </>
                        )}
                        <button
                            onClick={() => setTab('tickets')}
                            className={`px-3 sm:px-4 py-1.5 text-xs sm:text-sm font-semibold rounded transition-colors whitespace-nowrap ${
                                tab === 'tickets' ? 'bg-primary text-white' : 'text-text-muted hover:text-text'
                            }`}
                        >
                            {t('betting.tabTickets', 'Tickets')}
                        </button>
                        <button
                            onClick={() => setTab('summary')}
                            className={`px-3 sm:px-4 py-1.5 text-xs sm:text-sm font-semibold rounded transition-colors whitespace-nowrap ${
                                tab === 'summary' ? 'bg-primary text-white' : 'text-text-muted hover:text-text'
                            }`}
                        >
                            {t('betting.tabSummary')}
                        </button>
                    </div>
                    {balance && (
                        <div className="flex gap-2 sm:gap-3 text-sm">
                            <div className="card px-3 py-1.5 sm:px-4 sm:py-2 text-center flex-1 sm:flex-initial">
                                <p className="text-text-muted text-[10px] sm:text-xs mb-0.5">{t('betting.availableBalance')}</p>
                                <p className="font-bold text-success text-base sm:text-lg">{balance.availableBalance.toFixed(2)} €</p>
                            </div>
                            <div className="card px-3 py-1.5 sm:px-4 sm:py-2 text-center flex-1 sm:flex-initial" title={t('betting.maxWinCapHint')}>
                                <p className="text-text-muted text-[10px] sm:text-xs mb-0.5">{t('betting.maxWinCap')}</p>
                                <p className={`font-bold text-base sm:text-lg ${balance.maxWinCap > 0 ? 'text-warning' : 'text-danger'}`}>
                                    {balance.maxWinCap.toFixed(2)} €
                                </p>
                            </div>
                        </div>
                    )}
                </div>

                {tab === 'betting' && userId ? (
                    <BettingTab key={userId} userId={userId} onBalanceChanged={setBalance} refreshKey={refreshKey} oddsUpdate={oddsUpdate} />
                ) : tab === 'archive' && userId ? (
                    <ArchiveTab refreshKey={refreshKey} />
                ) : tab === 'summary' ? (
                    <SummaryTab refreshKey={refreshKey} />
                ) : (
                    <TicketsTab refreshKey={refreshKey} />
                )}
            </div>
        </PageLayout>
    )
}
