import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import BettingTab, { type OddsUpdate } from '../components/betting/BettingTab'
import { ToastProvider } from '../context/ToastContext'
import { ApiError } from '../services/apiClient'
import type { MatchOddsDto } from '../types/bet'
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

let matches: FutureMatch[] = []
const allMatches: FutureMatch[] = [1, 2].map((id) => ({
    id,
    seasonId: 1,
    seasonName: 'S1',
    matchNumber: id,
    homeTeamId: 10,
    homeTeamName: `Home ${id}`,
    awayTeamId: 20,
    awayTeamName: `Away ${id}`,
    hostedTeamId: 10,
    phase: 'Regular' as FutureMatch['phase'],
    playoffRound: null,
    userMatches: null,
}))

const emptyOdds: MatchOddsDto = {
    teamWin: null,
    userGoal: [],
    userPenalty: [],
    userPlusPoint: [],
    userMinusPoint: [],
    matchTotalGoals: [],
    hostedShutoutWinOdds: null,
    opponentShutoutWinOdds: null,
    computedOn: '2026-09-25T00:00:00Z',
}

beforeEach(() => {
    matches = allMatches
    localStorage.clear()
})

function renderTab(oddsUpdate: OddsUpdate | null = null) {
    const onBalanceChanged = () => {}
    const ui = (update: OddsUpdate | null) => (
        <ToastProvider>
            <BettingTab userId={1} onBalanceChanged={onBalanceChanged} oddsUpdate={update} />
        </ToastProvider>
    )
    const result = render(ui(oddsUpdate))
    return { ...result, rerenderWith: (update: OddsUpdate | null) => result.rerender(ui(update)) }
}

describe('BettingTab odds loading', () => {
    beforeEach(() => {
        getMatchOdds.mockReset()
        getMatchOdds.mockResolvedValue(emptyOdds)
    })

    it('reuses already loaded odds when a match is selected again', async () => {
        const user = userEvent.setup()
        renderTab()
        await waitFor(() => expect(getMatchOdds).toHaveBeenCalledWith(1))

        await user.click(await screen.findByRole('button', { name: /Home 2/ }))
        await waitFor(() => expect(getMatchOdds).toHaveBeenCalledWith(2))

        await user.click(screen.getByRole('button', { name: /Home 1/ }))
        await user.click(screen.getByRole('button', { name: /Home 2/ }))

        expect(getMatchOdds).toHaveBeenCalledTimes(2)
    })

    it('refetches only the match named in an OddsUpdated event', async () => {
        const { rerenderWith } = renderTab()
        await waitFor(() => expect(getMatchOdds).toHaveBeenCalledTimes(1))

        rerenderWith({ matchId: 2, seq: 1 })
        await waitFor(() => expect(getMatchOdds).toHaveBeenCalledTimes(2))
        expect(getMatchOdds).toHaveBeenLastCalledWith(2)

        rerenderWith({ matchId: 2, seq: 2 })
        await waitFor(() => expect(getMatchOdds).toHaveBeenCalledTimes(3))
    })

    it('ignores OddsUpdated events for matches not shown on the page', async () => {
        const { rerenderWith } = renderTab()
        await waitFor(() => expect(getMatchOdds).toHaveBeenCalledTimes(1))

        rerenderWith({ matchId: 99, seq: 1 })
        await screen.findByRole('button', { name: /Home 1/ })

        expect(getMatchOdds).toHaveBeenCalledTimes(1)
    })
})

describe('BettingTab placing a ticket', () => {
    const oddsWithTeamWin = (homeOdds: number): MatchOddsDto => ({
        ...emptyOdds,
        teamWin: { homeTeamId: 10, homeOdds, awayTeamId: 20, awayOdds: 3, drawOdds: null, home1XOdds: null, away1XOdds: null },
    })

    beforeEach(() => {
        getMatchOdds.mockReset()
        placeBet.mockReset()
        getMatchOdds.mockResolvedValue(oddsWithTeamWin(2))
    })

    async function buildTicket() {
        const user = userEvent.setup()
        renderTab()
        await user.click(await screen.findByRole('button', { name: /×2\.00/ }))
        const stake = screen.getByRole('spinbutton')
        await user.clear(stake)
        await user.type(stake, '1')
        return user
    }

    it('sends the displayed odds as expectedOdds', async () => {
        placeBet.mockResolvedValue({})
        const user = await buildTicket()

        await user.click(screen.getByRole('button', { name: 'Create Bet' }))

        await waitFor(() => expect(placeBet).toHaveBeenCalled())
        expect(placeBet.mock.calls[0][0].legs[0]).toMatchObject({ matchId: 1, betType: 'TeamWin', teamId: 10, expectedOdds: 2 })
    })

    it('updates the draft with the current odds and warns when the server reports changed odds', async () => {
        const user = await buildTicket()
        placeBet.mockRejectedValue(new ApiError('Odds have changed', 409, {
            error: 'Odds have changed',
            oddsChanged: [{ legIndex: 0, matchId: 1, betType: 'TeamWin', userId: null, teamId: 10, occasions: 1, expectedOdds: 2, currentOdds: 2.4 }],
        }))
        getMatchOdds.mockResolvedValue(oddsWithTeamWin(2.4))

        await user.click(screen.getByRole('button', { name: 'Create Bet' }))

        expect(await screen.findByText(/Odds changed since you built this ticket/)).toBeInTheDocument()
        await waitFor(() => expect(screen.getAllByText(/2\.40/).length).toBeGreaterThan(0))
        expect(screen.getByRole('button', { name: 'Create Bet' })).toBeInTheDocument()

        // Placing again sends the updated odds.
        placeBet.mockResolvedValue({})
        await user.click(screen.getByRole('button', { name: 'Create Bet' }))
        await waitFor(() => expect(placeBet).toHaveBeenCalledTimes(2))
        expect(placeBet.mock.calls[1][0].legs[0].expectedOdds).toBe(2.4)
    })
})

describe('BettingTab draft persistence', () => {
    const oddsWithTeamWin = (homeOdds: number): MatchOddsDto => ({
        ...emptyOdds,
        teamWin: { homeTeamId: 10, homeOdds, awayTeamId: 20, awayOdds: 3, drawOdds: null, home1XOdds: null, away1XOdds: null },
    })

    beforeEach(() => {
        getMatchOdds.mockReset()
        getMatchOdds.mockResolvedValue(oddsWithTeamWin(2))
    })

    async function addHomeWinLeg() {
        const user = userEvent.setup()
        const view = renderTab()
        await user.click(await screen.findByRole('button', { name: /×2\.00/ }))
        const stake = screen.getByRole('spinbutton')
        await user.clear(stake)
        await user.type(stake, '3')
        return { user, ...view }
    }

    it('restores the unsent ticket after a reload', async () => {
        const { unmount } = await addHomeWinLeg()
        unmount()

        renderTab()
        expect(await screen.findByRole('button', { name: 'Create Bet' })).toBeInTheDocument()
        expect(screen.getByRole('spinbutton')).toHaveValue(3)
    })

    it('keeps the draft leg when the odds update cannot price it', async () => {
        const { rerenderWith } = await addHomeWinLeg()
        getMatchOdds.mockResolvedValue(emptyOdds)

        rerenderWith({ matchId: 1, seq: 1 })
        await waitFor(() => expect(getMatchOdds).toHaveBeenCalledTimes(2))

        expect(screen.getByRole('button', { name: 'Create Bet' })).toBeInTheDocument()
        expect(screen.queryByText(/have closed and were removed/)).not.toBeInTheDocument()
    })

    it('re-prices the draft when odds are updated and persists the new odds', async () => {
        const { rerenderWith, unmount } = await addHomeWinLeg()
        getMatchOdds.mockResolvedValue(oddsWithTeamWin(2.5))

        rerenderWith({ matchId: 1, seq: 1 })
        expect(await screen.findByText(/Odds on your ticket draft have been updated/)).toBeInTheDocument()
        unmount()

        const stored = JSON.parse(localStorage.getItem('betting.draft.1')!)
        expect(stored.legs[0].odds).toBe(2.5)
    })

    it('re-prices a restored draft with the current odds right after reload', async () => {
        const { unmount } = await addHomeWinLeg()
        unmount()
        getMatchOdds.mockResolvedValue(oddsWithTeamWin(2.7))

        renderTab()
        expect(await screen.findByText(/Odds on your ticket draft have been updated/)).toBeInTheDocument()
        await waitFor(() => expect(JSON.parse(localStorage.getItem('betting.draft.1')!).legs[0].odds).toBe(2.7))
    })

    it('drops restored legs whose match has already started', async () => {
        const { unmount } = await addHomeWinLeg()
        unmount()
        matches = allMatches.filter((m) => m.id !== 1)

        renderTab()
        expect(await screen.findByText(/have closed and were removed/)).toBeInTheDocument()
        await waitFor(() => expect(JSON.parse(localStorage.getItem('betting.draft.1')!).legs).toHaveLength(0))
    })

    it('clears the stored draft once the ticket is placed', async () => {
        placeBet.mockResolvedValue({})
        const { user } = await addHomeWinLeg()

        await user.click(screen.getByRole('button', { name: 'Create Bet' }))

        await waitFor(() => expect(localStorage.getItem('betting.draft.1')).toBeNull())
    })
})
