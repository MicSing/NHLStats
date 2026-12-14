namespace NHLStats.Domain.Entities;

/// <summary>
/// An assist on one of our goals by a computer-controlled (AI) teammate: a roster player no user
/// played. Statistics only: it never creates a <see cref="UserMatchPoint"/> and does not affect earnings.
/// Assists by users' players are <see cref="UserMatchAssist"/>.
/// </summary>
public class MatchAiAssist
{
    public int Id { get; set; }
    public int MatchId { get; set; }
    public int RosterPlayerId { get; set; }
    /// <summary>The goal's match event (plain column, no FK); deleting that event deletes the assist.</summary>
    public int? MatchEventId { get; set; }
    /// <summary>The Collector proposal it was confirmed from, if any (plain column, no FK).</summary>
    public int? MatchEventProposalId { get; set; }
    public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

    public Match? Match { get; set; }
    public RosterPlayer? RosterPlayer { get; set; }
}
