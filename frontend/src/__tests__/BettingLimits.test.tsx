import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import BettingTab from '../components/betting/BettingTab'
import { ToastProvider } from '../context/ToastContext'
import type { BettingBalanceDto } from '../types/bet'
import { bettingBlockReason, maxAllowedStake } from '../utils/bettingLimits'

let balance: BettingBalanceDto
let activeBets: unknown[] = []
vi.mock('../services/bettingService', () => ({
    bettingService: {
        getUpcoming: () => Promise.resolve([]),
        listActive: () => Promise.resolve(activeBets),
        getBalance: () => Promise.resolve(balance),
        getMatchOdds: () => Promise.resolve(null),
    },
}))

const makeBalance = (availableBalance: number, maxWinCap: number): BettingBalanceDto => ({
    availableBalance,
    maxWinCap,
    totalPositiveCash: 0,
    totalWonProfit: 0,
    totalPendingStake: 0,
    totalLostStake: 0,
})

function renderTab() {
    return render(
        <ToastProvider>
            <BettingTab userId={1} onBalanceChanged={() => {}} />
        </ToastProvider>,
    )
}

describe('bettingBlockReason', () => {
    it('asks for a plus point when the balance is empty', () => {
        expect(bettingBlockReason(makeBalance(0, 50))).toBe('noBalance')
    })

    it('asks for minus points when nothing is left to win', () => {
        expect(bettingBlockReason(makeBalance(14.95, -1))).toBe('nothingToWin')
        expect(bettingBlockReason(makeBalance(5, 0))).toBe('nothingToWin')
    })

    it('allows betting with balance and something left to win', () => {
        expect(bettingBlockReason(makeBalance(5, 10))).toBeNull()
    })
})

describe('maxAllowedStake', () => {
    it('is limited by the balance', () => {
        expect(maxAllowedStake(makeBalance(5, 100), 2)).toBe(5)
    })

    it('is limited by the cap on net profit', () => {
        // net profit = stake × (odds − 1) ≤ 4 → stake ≤ 2
        expect(maxAllowedStake(makeBalance(10, 4), 3)).toBe(2)
    })

    it('rounds down to whole cents', () => {
        expect(maxAllowedStake(makeBalance(10, 1), 4)).toBe(0.33)
    })

    it('is zero when nothing is left to win', () => {
        expect(maxAllowedStake(makeBalance(10, -1), 2)).toBe(0)
    })
})

describe('BettingTab limit hints', () => {
    it('tells a user with no balance to score a plus point', async () => {
        balance = makeBalance(0, 50)
        renderTab()
        expect(await screen.findByText(/score a plus point/i)).toBeInTheDocument()
    })

    it('tells a user with nothing left to win to collect minus points', async () => {
        balance = makeBalance(14.95, -1)
        renderTab()
        expect(await screen.findByText(/collect more minus points/i)).toBeInTheDocument()
    })

    it('shows no hint when the user can bet', async () => {
        balance = makeBalance(5, 10)
        const { container } = renderTab()
        await waitFor(() => expect(container.textContent).not.toBe(''))
        expect(screen.queryByText(/score a plus point/i)).not.toBeInTheDocument()
        expect(screen.queryByText(/collect more minus points/i)).not.toBeInTheDocument()
    })
})

describe('BettingTab when the user cannot bet', () => {
    beforeEach(() => {
        activeBets = []
    })

    it('hides the odds until the user asks to see them', async () => {
        balance = makeBalance(0, 50)
        renderTab()
        const button = await screen.findByRole('button', { name: /show odds/i })
        expect(screen.queryByText('Upcoming Matches')).not.toBeInTheDocument()
        expect(screen.queryByText('Ticket Draft')).not.toBeInTheDocument()
        expect(screen.queryByText('Live Tickets')).not.toBeInTheDocument()

        await userEvent.click(button)

        expect(screen.getByText('Upcoming Matches')).toBeInTheDocument()
        expect(screen.getByRole('button', { name: /hide odds/i })).toBeInTheDocument()
    })

    it('still shows live tickets without clicking', async () => {
        balance = makeBalance(14.95, -1)
        activeBets = [{ id: 'b1', shortId: 'T-1', stake: 2, totalOdds: 3, legs: [], createdAt: '2026-01-01T00:00:00Z', status: 'Pending' }]
        renderTab()
        expect(await screen.findByText('T-1')).toBeInTheDocument()
        expect(screen.queryByText('Upcoming Matches')).not.toBeInTheDocument()
    })

    it('shows the odds straight away when the user can bet', async () => {
        balance = makeBalance(5, 10)
        renderTab()
        expect(await screen.findByText('Upcoming Matches')).toBeInTheDocument()
        expect(screen.queryByRole('button', { name: /show odds/i })).not.toBeInTheDocument()
    })
})
