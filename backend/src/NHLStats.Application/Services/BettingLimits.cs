namespace NHLStats.Application.Services;

/// <summary>
/// Rules a new ticket must satisfy against the user's betting balance. The max win cap is the
/// amount the user still has "to collect" (see <see cref="BettingCalculator.Compute"/>); a ticket's
/// net profit (stake × odds − stake) must fit under it, so winning can never push "to collect"
/// below zero.
/// </summary>
public static class BettingLimits
{
    public const string InsufficientBalance = "Insufficient betting balance.";
    public const string NothingToWin = "Nothing left to win. Collect more minus points to bet again.";

    /// <returns>An error message, or null when the ticket may be placed.</returns>
    public static string? Validate(decimal availableBalance, decimal maxWinCap, decimal stake, decimal totalOdds)
    {
        if (stake > availableBalance)
            return InsufficientBalance;
        if (maxWinCap <= 0)
            return NothingToWin;
        if (stake * totalOdds - stake > maxWinCap)
            return $"Potential winnings exceed max win cap of {maxWinCap:F2}€.";
        return null;
    }
}
