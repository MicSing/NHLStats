import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import BettingTab from '../components/betting/BettingTab'
import { findPeriodConflict, marketTabOf } from '../components/betting/bettingTypes'
import { ToastProvider } from '../context/ToastContext'
import type { MatchOddsDto, PeriodOddsDto } from '../types/bet'
import type { FutureMatch } from '../types/match'

const getMatchOdds = vi.fn()
const placeBet = vi.fn()
vi.mock('../services/bettingService', () => ({
    bettingService: {
        getUpcoming: () => Promise.resolve(matches),
        listActive: () => Promise.resolve([]),
        getBalance: () => Promise.resolve({ availableBalance: 10, maxWinCap: 100, totalPositiveCash: 0, totalWonProfit: 0, totalPendingStake: 0 }),
        getMatchOdds: (id: number) => getMatchOdds(id),
        placeBet: (payload: unknown) => placeBet(payload),
    },
}))

const HOSTED = 10
const OPPONENT = 20
const ME = 1
const JANO = 2

let matches: FutureMatch[] = []
const matchWith = (players: { userId: number; userName: string }[]): FutureMatch => ({
    id: 1,
    seasonId: 1,
    seasonName: 'S1',
    matchNumber: 1,
    homeTeamId: HOSTED,
    homeTeamName: 'Hosted',
    awayTeamId: OPPONENT,
    awayTeamName: 'Rivals',
    hostedTeamId: HOSTED,
    phase: 'Regular' as FutureMatch['phase'],
    playoffRound: null,
    userMatches: players,
})

const period = (market: PeriodOddsDto['market'], targetId: number, p: PeriodOddsDto['period'], odds: number): PeriodOddsDto =>
    ({ market, targetId, period: p, odds })

const odds: MatchOddsDto = {
    teamWin: null,
    userGoal: [],
    userPenalty: [],
    userPlusPoint: [],
    userMinusPoint: [],
    matchTotalGoals: [],
    hostedShutoutWinOdds: null,
    opponentShutoutWinOdds: null,
    computedOn: '2026-12-01T00:00:00Z',
    periodOdds: [
        period('TeamPeriodGoal', HOSTED, 1, 1.45),
        period('TeamPeriodGoal', OPPONENT, 1, 1.62),
        period('UserPeriodGoal', JANO, 1, 2.3),
        period('UserPeriodGoal', JANO, 2, 2.1),
        period('UserPeriodPenalty', JANO, 3, 2.8),
    ],
}

function renderTab() {
    return render(
        <ToastProvider>
            <BettingTab userId={ME} onBalanceChanged={() => {}} />
        </ToastProvider>,
    )
}

async function openPeriodsTab() {
    const user = userEvent.setup()
    renderTab()
    await waitFor(() => expect(getMatchOdds).toHaveBeenCalledWith(1))
    await user.click(await screen.findByRole('tab', { name: /Periods/ }))
    await screen.findByRole('table')
    return user
}

beforeEach(() => {
    localStorage.clear()
    getMatchOdds.mockReset()
    placeBet.mockReset()
    getMatchOdds.mockResolvedValue(odds)
    matches = [matchWith([{ userId: JANO, userName: 'Jano' }])]
})

describe('Period markets tab', () => {
    it('shows teams and players against periods and sends the period with the ticket', async () => {
        placeBet.mockResolvedValue({})
        const user = await openPeriodsTab()

        const janoRow = screen.getByRole('row', { name: /Jano/ })
        expect(within(janoRow).getAllByRole('button').map((b) => b.textContent)).toEqual(['×2.30', '×2.10', '—', '—'])

        await user.click(screen.getByRole('button', { name: 'Goal – Period 1: Jano' }))
        expect(screen.getByRole('tab', { name: /Periods/ })).toHaveTextContent('1')

        const stake = screen.getByRole('spinbutton')
        await user.clear(stake)
        await user.type(stake, '1')
        await user.click(screen.getByRole('button', { name: 'Create Bet' }))

        await waitFor(() => expect(placeBet).toHaveBeenCalled())
        expect(placeBet.mock.calls[0][0].legs[0]).toMatchObject({ matchId: 1, betType: 'UserPeriodGoal', userId: JANO, period: 1, expectedOdds: 2.3 })
    })

    it('switches between goals and penalties', async () => {
        const user = await openPeriodsTab()

        await user.click(screen.getByRole('button', { name: 'Penalties' }))

        expect(screen.getByRole('button', { name: 'Penalty – Period 3: Jano' })).toHaveTextContent('×2.80')
        expect(screen.queryByRole('row', { name: /Hosted/ })).not.toBeInTheDocument()
    })

    it("blocks a player's period bet once our team is picked for the same period", async () => {
        const user = await openPeriodsTab()

        await user.click(screen.getByRole('button', { name: 'Goal – Period 1: Hosted' }))

        expect(screen.getByRole('button', { name: 'Goal – Period 1: Jano' })).toBeDisabled()
        expect(screen.getByRole('button', { name: 'Goal – Period 2: Jano' })).toBeEnabled()
    })

    it('lets a match participant bet on our team but not on the opponent', async () => {
        matches = [matchWith([{ userId: ME, userName: 'Me' }, { userId: JANO, userName: 'Jano' }])]
        await openPeriodsTab()

        expect(screen.getByRole('button', { name: 'Goal – Period 1: Hosted' })).toBeEnabled()
        expect(screen.queryByRole('row', { name: /Rivals/ })).not.toBeInTheDocument()
        expect(screen.queryByRole('row', { name: /^Me/ })).not.toBeInTheDocument()
    })

    it('explains when the season has no period markets yet', async () => {
        getMatchOdds.mockResolvedValue({ ...odds, periodOdds: [] })
        const user = userEvent.setup()
        renderTab()
        await waitFor(() => expect(getMatchOdds).toHaveBeenCalled())

        await user.click(await screen.findByRole('tab', { name: /Periods/ }))

        expect(screen.getByText(/at least 10 finished matches/)).toBeInTheDocument()
    })
})

describe('findPeriodConflict', () => {
    const leg = (betType: Parameters<typeof marketTabOf>[0], o: { userId?: number; teamId?: number; period?: number } = {}) =>
        ({ matchId: 1, betType, userId: o.userId ?? null, teamId: o.teamId ?? null, period: o.period ?? null })

    it("refuses a player's period bet next to the same player's whole-match bet", () => {
        expect(findPeriodConflict([leg('UserGoal', { userId: JANO })], leg('UserPeriodGoal', { userId: JANO, period: 2 }), HOSTED))
            .toBe('betting.periods.conflictWholeMatch')
    })

    it('allows different periods, players and the opponent team', () => {
        const ticket = [leg('UserPeriodGoal', { userId: JANO, period: 1 }), leg('TeamPeriodGoal', { teamId: OPPONENT, period: 2 })]
        expect(findPeriodConflict(ticket, leg('UserPeriodGoal', { userId: JANO, period: 2 }), HOSTED)).toBeNull()
        expect(findPeriodConflict(ticket, leg('UserPeriodGoal', { userId: 3, period: 1 }), HOSTED)).toBeNull()
        expect(findPeriodConflict(ticket, leg('UserPeriodPenalty', { userId: JANO, period: 1 }), HOSTED)).toBeNull()
    })

    it("refuses our team's period bet next to a player's bet on the same period", () => {
        expect(findPeriodConflict([leg('UserPeriodPenalty', { userId: JANO, period: 3 })], leg('TeamPeriodPenalty', { teamId: HOSTED, period: 3 }), HOSTED))
            .toBe('betting.periods.conflictHostedTeam')
    })
})
