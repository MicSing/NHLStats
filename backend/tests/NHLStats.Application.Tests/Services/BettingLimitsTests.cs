using FluentAssertions;
using NHLStats.Application.DTOs;
using NHLStats.Application.Services;

namespace NHLStats.Application.Tests.Services;

/// <summary>
/// The max win cap is what the user still has "to collect": their minus-point dues, less what
/// they already paid, less their betting balance, less what their pending tickets could still
/// return. A ticket may only be placed while its net profit fits under that cap, so a winning
/// ticket can never push "to collect" below zero.
/// </summary>
public class BettingLimitsTests
{
    private static readonly BettingCalculator Calculator = new(null!);

    private static UserBettingData Data(
        decimal positive = 0m,
        decimal negative = 0m,
        decimal payouts = 0m,
        IReadOnlyList<(decimal Amount, decimal Odds)>? won = null,
        IReadOnlyList<(decimal Amount, decimal Odds)>? pending = null,
        IReadOnlyList<decimal>? lost = null) =>
        new(
            UserId: 1,
            LoginId: "login",
            PositivePointAmounts: positive == 0m ? [] : [positive],
            NegativePointAmounts: negative == 0m ? [] : [negative],
            AggregatedPlusCount: 0,
            AggregatedMinusCount: 0,
            WonBets: won ?? [],
            PendingStakes: (pending ?? []).Select(p => p.Amount).ToList(),
            LostStakes: lost ?? [],
            TotalPayouts: payouts,
            PendingPotentialReturn: (pending ?? []).Sum(p => p.Amount * p.Odds));

    // ── Cap calculation ─────────────────────────────────────────────────────

    [Fact]
    public void Cap_equals_amount_left_to_collect()
    {
        var b = Calculator.Compute(Data(positive: 5m, negative: 30m, payouts: 10m));

        b.AvailableBalance.Should().Be(5m);
        b.MaxWinCap.Should().Be(15m); // 30 dues − 10 paid − 5 balance
    }

    [Fact]
    public void Cap_is_zero_when_balance_exceeds_unpaid_dues()
    {
        // The reported case: 93 € dues, 79.05 € paid, 14.95 € balance → −1 € to collect.
        var b = Calculator.Compute(Data(positive: 14.95m, negative: 93m, payouts: 79.05m));

        b.AvailableBalance.Should().Be(14.95m);
        b.MaxWinCap.Should().Be(0m); // −1 € to collect, but the cap never goes below 0
    }

    [Fact]
    public void Cap_is_zero_when_user_has_no_dues()
    {
        var b = Calculator.Compute(Data(positive: 4m));

        b.MaxWinCap.Should().Be(0m);
    }

    [Fact]
    public void Pending_tickets_reserve_their_full_potential_return()
    {
        // Balance 10 − 2 pending = 8; a winning pending ticket would return 2 × 3 = 6.
        var b = Calculator.Compute(Data(positive: 10m, negative: 50m, pending: [(2m, 3m)]));

        b.AvailableBalance.Should().Be(8m);
        b.MaxWinCap.Should().Be(36m); // 50 − 8 − 6
    }

    [Fact]
    public void Won_profit_reduces_the_cap()
    {
        var b = Calculator.Compute(Data(positive: 10m, negative: 50m, won: [(5m, 2m)]));

        b.AvailableBalance.Should().Be(15m);
        b.MaxWinCap.Should().Be(35m);
    }

    // ── Placement validation ────────────────────────────────────────────────

    [Fact]
    public void Ticket_within_balance_and_cap_is_allowed()
    {
        BettingLimits.Validate(availableBalance: 10m, maxWinCap: 10m, stake: 5m, totalOdds: 3m)
            .Should().BeNull(); // net profit 10 ≤ cap 10
    }

    [Fact]
    public void Stake_above_balance_is_rejected()
    {
        BettingLimits.Validate(10m, 100m, 11m, 1.5m)
            .Should().Be(BettingLimits.InsufficientBalance);
    }

    [Fact]
    public void Zero_balance_is_rejected_as_insufficient()
    {
        BettingLimits.Validate(0m, 100m, 1m, 2m)
            .Should().Be(BettingLimits.InsufficientBalance);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(-1)]
    public void Nothing_left_to_win_rejects_any_ticket(decimal cap)
    {
        BettingLimits.Validate(14.95m, cap, 0.5m, 1.5m)
            .Should().Be(BettingLimits.NothingToWin);
    }

    [Fact]
    public void Net_profit_above_cap_is_rejected()
    {
        BettingLimits.Validate(10m, 9.99m, 5m, 3m)
            .Should().StartWith("Potential winnings exceed max win cap");
    }
}
