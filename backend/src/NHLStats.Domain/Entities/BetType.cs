namespace NHLStats.Domain.Entities;

public enum BetType
{
    TeamWin = 1,
    UserGoal = 2,
    UserPenalty = 3,
    TeamWinOrDraw = 4,
    UserPlusPoint = 5,
    UserMinusPoint = 6,
    TeamDraw = 7,
    MatchTotalGoals = 8,
    HostedShutoutWin = 9,
    OpponentShutoutWin = 10,
    UserPeriodGoal = 11,
    UserPeriodPenalty = 12,
    TeamPeriodGoal = 13,
    TeamPeriodPenalty = 14
}
