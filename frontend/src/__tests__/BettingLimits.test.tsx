import { render, screen, waitFor } from '@testing-library/react'
import BettingTab from '../components/betting/BettingTab'
import { ToastProvider } from '../context/ToastContext'
import type { BettingBalanceDto } from '../types/bet'
import { bettingBlockReason, maxAllowedStake } from '../utils/bettingLimits'

let balance: BettingBalanceDto
vi.mock('../services/bettingService', () => ({
    bettingService: {
        getUpcoming: () => Promise.resolve([]),
        listActive: () => Promise.resolve([]),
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
