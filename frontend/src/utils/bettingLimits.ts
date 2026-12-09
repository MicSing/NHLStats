import type { BettingBalanceDto } from '../types/bet'

/**
 * maxWinCap is what the user still has "to collect" (dues − payouts − balance − potential returns
 * of pending tickets), never below 0. A ticket's net profit (stake × odds − stake) must fit under it.
 */
export type BettingBlockReason = 'noBalance' | 'nothingToWin'

/** Why the user cannot bet at all right now, or null when they can. */
export function bettingBlockReason(balance: BettingBalanceDto): BettingBlockReason | null {
    if (balance.availableBalance <= 0) return 'noBalance'
    if (balance.maxWinCap <= 0) return 'nothingToWin'
    return null
}

/** Net profit of a ticket if it wins. */
export function netProfit(stake: number, totalOdds: number): number {
    return stake * totalOdds - stake
}

/** Largest stake (whole cents, rounded down) allowed by both the balance and the max win cap. */
export function maxAllowedStake(balance: BettingBalanceDto, totalOdds: number): number {
    if (bettingBlockReason(balance) != null) return 0
    const byCap = totalOdds > 1 ? balance.maxWinCap / (totalOdds - 1) : Infinity
    const max = Math.min(balance.availableBalance, byCap)
    return Math.floor(max * 100 + 1e-9) / 100
}

/** Whether a ticket fits the balance and the max win cap. */
export function ticketWithinLimits(balance: BettingBalanceDto, stake: number, totalOdds: number): boolean {
    return bettingBlockReason(balance) == null
        && stake <= balance.availableBalance
        && netProfit(stake, totalOdds) <= balance.maxWinCap + 1e-9
}
