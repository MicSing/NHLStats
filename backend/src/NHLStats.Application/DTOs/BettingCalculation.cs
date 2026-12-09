namespace NHLStats.Application.DTOs;

public record UserBettingData(
    int UserId,
    string? LoginId,
    IReadOnlyList<decimal> PositivePointAmounts,
    IReadOnlyList<decimal> NegativePointAmounts,
    int AggregatedPlusCount,
    int AggregatedMinusCount,
    IReadOnlyList<(decimal Amount, decimal Odds)> WonBets,
    IReadOnlyList<decimal> PendingStakes,
    IReadOnlyList<decimal> LostStakes,
    decimal TotalPayouts,
    decimal PendingPotentialReturn = 0m);

public record BettingBreakdown(
    decimal AvailableBalance,
    // Amount still to collect from the user (dues − payouts − balance) less what their pending
    // tickets could still return, never below 0. It is 0 when the balance exceeds unpaid dues
    // (option A: the surplus stays as credit against future minus points, but cannot be bet).
    // Only meaningful when TotalPayouts was loaded (per-login data).
    decimal MaxWinCap,
    decimal TotalPositiveCash,
    decimal TotalNegativeCash,
    decimal TotalWonProfit,
    decimal TotalPendingStake,
    decimal TotalLostStake,
    decimal Earnings);
