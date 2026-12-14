using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Identity.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore;
using NHLStats.Domain.Entities;
using NHLStats.Domain.Identity;

namespace NHLStats.Domain;

public class NhlStatsDbContext : IdentityDbContext<ApplicationUser, AppRole, string,
    IdentityUserClaim<string>, LoginRoleRelation, IdentityUserLogin<string>,
    IdentityRoleClaim<string>, IdentityUserToken<string>>
{
    public NhlStatsDbContext(DbContextOptions<NhlStatsDbContext> options) : base(options)
    {
    }

    public new DbSet<User> Users => Set<User>();
    public DbSet<Team> Teams => Set<Team>();
    public DbSet<Season> Seasons => Set<Season>();
    public DbSet<SeasonUser> SeasonUsers => Set<SeasonUser>();
    public DbSet<Match> Matches => Set<Match>();
    public DbSet<RosterPlayer> RosterPlayers => Set<RosterPlayer>();
    public DbSet<SeasonRosterPlayer> SeasonRosterPlayers => Set<SeasonRosterPlayer>();
    public DbSet<PointReason> PointReasons => Set<PointReason>();
    public DbSet<UserMatch> UserMatches => Set<UserMatch>();
    public DbSet<UserMatchPoint> UserMatchPoints => Set<UserMatchPoint>();
    public DbSet<UserMatchGoal> UserMatchGoals => Set<UserMatchGoal>();
    public DbSet<UserMatchPenalty> UserMatchPenalties => Set<UserMatchPenalty>();
    public DbSet<MoneyConfig> MoneyConfigs => Set<MoneyConfig>();
    public DbSet<Expense> Expenses => Set<Expense>();
    public DbSet<UserPayout> UserPayouts => Set<UserPayout>();
    public DbSet<Bet> Bets => Set<Bet>();
    public DbSet<BetLeg> BetLegs => Set<BetLeg>();
    public DbSet<MatchOdds> MatchOdds => Set<MatchOdds>();
    public DbSet<UserSeasonAggregatedData> UserSeasonAggregatedData => Set<UserSeasonAggregatedData>();
    public DbSet<UserSeasonEventDistribution> UserSeasonEventDistributions => Set<UserSeasonEventDistribution>();
    public DbSet<MatchEvent> MatchEvents => Set<MatchEvent>();
    public DbSet<ApiKey> ApiKeys => Set<ApiKey>();
    public DbSet<PositionColor> PositionColors => Set<PositionColor>();
    public DbSet<MatchEventProposal> MatchEventProposals => Set<MatchEventProposal>();
    public DbSet<UserMatchAssist> UserMatchAssists => Set<UserMatchAssist>();
    public DbSet<MatchAiAssist> MatchAiAssists => Set<MatchAiAssist>();
    public DbSet<UserMatchFight> UserMatchFights => Set<UserMatchFight>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        base.OnModelCreating(modelBuilder);

        modelBuilder.Entity<AppRole>().ToTable("AppRoles");
        modelBuilder.Entity<LoginRoleRelation>().ToTable("LoginRoleRelations");

        modelBuilder.Entity<ApplicationUser>(b =>
        {
            b.HasOne(u => u.User)
                .WithMany()
                .HasForeignKey(u => u.UserId)
                .OnDelete(DeleteBehavior.SetNull);

            b.Property(u => u.Alias).HasMaxLength(64);
            b.HasIndex(u => u.Alias)
                .IsUnique()
                .HasFilter("\"Alias\" IS NOT NULL");

            b.Property(u => u.IsActive).HasDefaultValue(true);
        });

        modelBuilder.Entity<User>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.Name).IsRequired();
        });

        modelBuilder.Entity<Team>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.Name).IsRequired();
            b.Property(x => x.ShortName).IsRequired();
            b.Property(x => x.LeagueType).HasConversion<int>();
        });

        modelBuilder.Entity<Season>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.Name).IsRequired();
            b.Property(x => x.LeagueType).HasConversion<int>();
            b.Property(x => x.Status).HasConversion<int>();
            b.Property(x => x.Console).HasConversion<int?>();
            b.HasOne(x => x.HostedTeam).WithMany().HasForeignKey(x => x.HostedTeamId).OnDelete(DeleteBehavior.Restrict);
            b.HasOne(x => x.ParentSeason).WithMany().HasForeignKey(x => x.ParentSeasonId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<SeasonUser>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasIndex(x => new { x.SeasonId, x.UserId }).IsUnique();
            b.Property(x => x.Position).HasConversion<int?>();
            b.Property(x => x.Color).HasMaxLength(16);
            b.Property(x => x.IsActive).HasDefaultValue(true);
            b.HasOne(x => x.Season).WithMany(s => s.SeasonUsers).HasForeignKey(x => x.SeasonId).OnDelete(DeleteBehavior.Restrict);
            b.HasOne(x => x.User).WithMany(u => u.SeasonUsers).HasForeignKey(x => x.UserId).OnDelete(DeleteBehavior.Cascade);
        });
        modelBuilder.Entity<UserMatch>(b => b.Property(x => x.Color).HasMaxLength(16));

        modelBuilder.Entity<Match>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.Phase).HasConversion<int>();
            b.HasIndex(x => new { x.SeasonId, x.MatchNumber }).IsUnique();
            b.HasOne(x => x.Season).WithMany(s => s.Matches).HasForeignKey(x => x.SeasonId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.HomeTeam).WithMany(t => t.HomeMatches).HasForeignKey(x => x.HomeTeamId).OnDelete(DeleteBehavior.Restrict);
            b.HasOne(x => x.AwayTeam).WithMany(t => t.AwayMatches).HasForeignKey(x => x.AwayTeamId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<RosterPlayer>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.FirstName).IsRequired();
            b.Property(x => x.Surname).IsRequired();
            b.HasOne(x => x.Team).WithMany(t => t.RosterPlayers).HasForeignKey(x => x.TeamId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<SeasonRosterPlayer>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasIndex(x => new { x.SeasonId, x.RosterPlayerId }).IsUnique();
            b.HasOne(x => x.Season).WithMany(s => s.SeasonRosterPlayers).HasForeignKey(x => x.SeasonId).OnDelete(DeleteBehavior.Restrict);
            b.HasOne(x => x.RosterPlayer).WithMany(p => p.SeasonRosterPlayers).HasForeignKey(x => x.RosterPlayerId).OnDelete(DeleteBehavior.Restrict);
            b.HasOne(x => x.Team).WithMany(t => t.SeasonRosterPlayers).HasForeignKey(x => x.TeamId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<PointReason>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.Name).IsRequired();
            b.Property(x => x.PointType).HasConversion<int>();
        });

        modelBuilder.Entity<UserMatch>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasOne(x => x.User).WithMany(u => u.UserMatches).HasForeignKey(x => x.UserId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.Match).WithMany(m => m.UserMatches).HasForeignKey(x => x.MatchId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.Season).WithMany().HasForeignKey(x => x.SeasonId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<UserSeasonAggregatedData>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasOne(x => x.User).WithMany().HasForeignKey(x => x.UserId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.Season).WithMany().HasForeignKey(x => x.SeasonId).OnDelete(DeleteBehavior.Restrict);
            b.HasIndex(x => new { x.UserId, x.SeasonId }).IsUnique();
        });

        modelBuilder.Entity<UserSeasonEventDistribution>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.BetType).HasConversion<int>();
            b.HasIndex(x => new { x.UserId, x.SeasonId, x.BetType, x.Occurrences }).IsUnique();
            b.HasIndex(x => x.SeasonId);
            b.HasOne(x => x.Season).WithMany().HasForeignKey(x => x.SeasonId).OnDelete(DeleteBehavior.Cascade);
        });

        modelBuilder.Entity<UserMatchPoint>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasOne(x => x.UserMatch).WithMany(um => um.Points).HasForeignKey(x => x.UserMatchId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.PointReason).WithMany().HasForeignKey(x => x.PointReasonId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<UserMatchGoal>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasOne(x => x.UserMatch).WithMany(um => um.Goals).HasForeignKey(x => x.UserMatchId).OnDelete(DeleteBehavior.Cascade);
        });

        modelBuilder.Entity<UserMatchPenalty>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasOne(x => x.UserMatch).WithMany(um => um.Penalties).HasForeignKey(x => x.UserMatchId).OnDelete(DeleteBehavior.Cascade);
        });

        modelBuilder.Entity<MoneyConfig>(b =>
        {
            b.HasKey(x => x.Id);
        });

        modelBuilder.Entity<Expense>(b =>
        {
            b.HasKey(x => x.Id);
        });

        modelBuilder.Entity<UserPayout>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasOne(x => x.User).WithMany().HasForeignKey(x => x.UserId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.Season).WithMany().HasForeignKey(x => x.SeasonId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<Bet>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.CreatedBy).IsRequired();
            b.Property(x => x.Status).HasConversion<int>();
            b.HasIndex(x => x.CreatedBy);
        });

        modelBuilder.Entity<BetLeg>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.BetType).HasConversion<int>();
            b.Property(x => x.Status).HasConversion<int>();
            b.Property(x => x.OddsFormulaVersion).HasDefaultValue(1.0m);
            b.HasOne(x => x.Bet).WithMany(p => p.Legs).HasForeignKey(x => x.BetId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.Match).WithMany(m => m.BetLegs).HasForeignKey(x => x.MatchId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.User).WithMany(u => u.BetLegs).HasForeignKey(x => x.UserId).OnDelete(DeleteBehavior.Restrict);
            b.HasOne(x => x.Team).WithMany(t => t.BetLegs).HasForeignKey(x => x.TeamId).OnDelete(DeleteBehavior.Restrict);
            b.HasIndex(x => x.BetId);
            b.HasIndex(x => new { x.MatchId, x.BetType });
        });

        modelBuilder.Entity<MatchOdds>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.BetType).HasConversion<int>();
            b.HasIndex(x => new { x.MatchId, x.BetType, x.TargetId, x.Period }).IsUnique().HasFilter("[TargetId] IS NOT NULL");
            b.HasOne(x => x.Match).WithMany().HasForeignKey(x => x.MatchId).OnDelete(DeleteBehavior.Cascade);
        });

        modelBuilder.Entity<MatchEvent>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.EventType).HasConversion<int>();
            b.HasIndex(x => new { x.MatchId, x.OrderIndex }).IsUnique();
            b.Property(x => x.GameClock).HasMaxLength(16);
            b.HasOne(x => x.Match).WithMany(m => m.Events).HasForeignKey(x => x.MatchId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.UserMatchGoal).WithMany().HasForeignKey(x => x.UserMatchGoalId).OnDelete(DeleteBehavior.Restrict);
            b.HasOne(x => x.UserMatchPenalty).WithMany().HasForeignKey(x => x.UserMatchPenaltyId).OnDelete(DeleteBehavior.Restrict);
            b.HasOne(x => x.UserMatchPoint).WithMany().HasForeignKey(x => x.UserMatchPointId).OnDelete(DeleteBehavior.Restrict);
            b.HasOne(x => x.UserMatchFight).WithMany().HasForeignKey(x => x.UserMatchFightId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<ApiKey>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.Name).HasMaxLength(100).IsRequired();
            b.Property(x => x.Prefix).HasMaxLength(16).IsRequired();
            b.Property(x => x.KeyHash).HasMaxLength(64).IsRequired();
            b.HasIndex(x => x.KeyHash).IsUnique();
        });

        modelBuilder.Entity<PositionColor>(b =>
        {
            b.HasKey(x => x.Position);
            b.Property(x => x.Position).HasConversion<int>().ValueGeneratedNever();
            b.Property(x => x.Color).HasMaxLength(16).IsRequired();
            // Ring colours in the game as the league plays it; admins can change them.
            b.HasData(
                new PositionColor { Position = SeasonUserPosition.C, Color = "yellow" },
                new PositionColor { Position = SeasonUserPosition.LD, Color = "green" },
                new PositionColor { Position = SeasonUserPosition.RD, Color = "cyan" },
                new PositionColor { Position = SeasonUserPosition.LW, Color = "blue" },
                new PositionColor { Position = SeasonUserPosition.RW, Color = "red" });
        });

        // The database has Restrict on these (InitialCreate); state it so migrations stop proposing Cascade.
        modelBuilder.Entity<UserMatchGoal>()
            .HasOne(x => x.RosterPlayer).WithMany().HasForeignKey(x => x.RosterPlayerId).OnDelete(DeleteBehavior.Restrict);
        modelBuilder.Entity<UserMatchPenalty>()
            .HasOne(x => x.RosterPlayer).WithMany().HasForeignKey(x => x.RosterPlayerId).OnDelete(DeleteBehavior.Restrict);

        // Statistics-only records (no money): assists and fights.
        modelBuilder.Entity<UserMatchAssist>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasOne(x => x.UserMatch).WithMany().HasForeignKey(x => x.UserMatchId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.RosterPlayer).WithMany().HasForeignKey(x => x.RosterPlayerId).OnDelete(DeleteBehavior.Restrict);
            b.HasIndex(x => x.UserMatchGoalId);
            b.HasIndex(x => x.MatchEventId);
        });

        // Computer-controlled teammates: their assists and goals (statistics only).
        modelBuilder.Entity<MatchAiAssist>(b =>
        {
            b.HasKey(x => x.Id);
            b.HasOne(x => x.Match).WithMany().HasForeignKey(x => x.MatchId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.RosterPlayer).WithMany().HasForeignKey(x => x.RosterPlayerId).OnDelete(DeleteBehavior.Restrict);
            b.HasIndex(x => x.MatchEventId);
        });
        modelBuilder.Entity<MatchEvent>()
            .HasOne(x => x.AiRosterPlayer).WithMany().HasForeignKey(x => x.AiRosterPlayerId).OnDelete(DeleteBehavior.SetNull);

        modelBuilder.Entity<UserMatchFight>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.Outcome).HasConversion<int>();
            b.HasOne(x => x.UserMatch).WithMany().HasForeignKey(x => x.UserMatchId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.RosterPlayer).WithMany().HasForeignKey(x => x.RosterPlayerId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<MatchEventProposal>(b =>
        {
            b.HasKey(x => x.Id);
            b.Property(x => x.ClientEventId).HasMaxLength(64).IsRequired();
            b.Property(x => x.EventType).HasConversion<int>();
            b.Property(x => x.GoalType).HasConversion<int?>();
            b.Property(x => x.Status).HasConversion<int>();
            b.Property(x => x.Confidence).HasConversion<int>();
            b.Property(x => x.FightOutcome).HasConversion<int?>();
            b.Property(x => x.EventSubtype).HasMaxLength(32);
            b.Property(x => x.GameClock).HasMaxLength(16);
            b.Property(x => x.Strength).HasMaxLength(16);
            b.Property(x => x.Note).HasMaxLength(500);
            b.Property(x => x.MediaRef).HasMaxLength(260);
            b.HasIndex(x => new { x.ApiKeyId, x.ClientEventId }).IsUnique();
            b.HasIndex(x => new { x.MatchId, x.Status });
            // UserId / RosterPlayerId / MatchEventId are deliberately plain columns (no FK):
            // proposals must never block deleting users, roster players or match events.
            b.HasOne(x => x.Match).WithMany().HasForeignKey(x => x.MatchId).OnDelete(DeleteBehavior.Cascade);
            b.HasOne(x => x.ApiKey).WithMany().HasForeignKey(x => x.ApiKeyId).OnDelete(DeleteBehavior.Restrict);
        });

        // Seed data: 32 NHL teams
        var teams = new List<Team>
        {
            new Team{ Id=1,  Name="Anaheim Ducks",          ShortName="ANA", LeagueType=LeagueType.NHL},
            new Team{ Id=2,  Name="Arizona Coyotes",         ShortName="ARI", LeagueType=LeagueType.NHL},
            new Team{ Id=3,  Name="Boston Bruins",           ShortName="BOS", LeagueType=LeagueType.NHL},
            new Team{ Id=4,  Name="Buffalo Sabres",          ShortName="BUF", LeagueType=LeagueType.NHL},
            new Team{ Id=5,  Name="Calgary Flames",          ShortName="CGY", LeagueType=LeagueType.NHL},
            new Team{ Id=6,  Name="Carolina Hurricanes",     ShortName="CAR", LeagueType=LeagueType.NHL},
            new Team{ Id=7,  Name="Chicago Blackhawks",      ShortName="CHI", LeagueType=LeagueType.NHL},
            new Team{ Id=8,  Name="Colorado Avalanche",      ShortName="COL", LeagueType=LeagueType.NHL},
            new Team{ Id=9,  Name="Columbus Blue Jackets",   ShortName="CBJ", LeagueType=LeagueType.NHL},
            new Team{ Id=10, Name="Dallas Stars",            ShortName="DAL", LeagueType=LeagueType.NHL},
            new Team{ Id=11, Name="Detroit Red Wings",       ShortName="DET", LeagueType=LeagueType.NHL},
            new Team{ Id=12, Name="Edmonton Oilers",         ShortName="EDM", LeagueType=LeagueType.NHL},
            new Team{ Id=13, Name="Florida Panthers",        ShortName="FLA", LeagueType=LeagueType.NHL},
            new Team{ Id=14, Name="Los Angeles Kings",       ShortName="LAK", LeagueType=LeagueType.NHL},
            new Team{ Id=15, Name="Minnesota Wild",          ShortName="MIN", LeagueType=LeagueType.NHL},
            new Team{ Id=16, Name="Montréal Canadiens",      ShortName="MTL", LeagueType=LeagueType.NHL},
            new Team{ Id=17, Name="Nashville Predators",     ShortName="NSH", LeagueType=LeagueType.NHL},
            new Team{ Id=18, Name="New Jersey Devils",       ShortName="NJD", LeagueType=LeagueType.NHL},
            new Team{ Id=19, Name="New York Islanders",      ShortName="NYI", LeagueType=LeagueType.NHL},
            new Team{ Id=20, Name="New York Rangers",        ShortName="NYR", LeagueType=LeagueType.NHL},
            new Team{ Id=21, Name="Ottawa Senators",         ShortName="OTT", LeagueType=LeagueType.NHL},
            new Team{ Id=22, Name="Philadelphia Flyers",     ShortName="PHI", LeagueType=LeagueType.NHL},
            new Team{ Id=23, Name="Pittsburgh Penguins",     ShortName="PIT", LeagueType=LeagueType.NHL},
            new Team{ Id=24, Name="San Jose Sharks",         ShortName="SJS", LeagueType=LeagueType.NHL},
            new Team{ Id=25, Name="Seattle Kraken",          ShortName="SEA", LeagueType=LeagueType.NHL},
            new Team{ Id=26, Name="St. Louis Blues",         ShortName="STL", LeagueType=LeagueType.NHL},
            new Team{ Id=27, Name="Tampa Bay Lightning",     ShortName="TBL", LeagueType=LeagueType.NHL},
            new Team{ Id=28, Name="Toronto Maple Leafs",     ShortName="TOR", LeagueType=LeagueType.NHL},
            new Team{ Id=29, Name="Vancouver Canucks",       ShortName="VAN", LeagueType=LeagueType.NHL},
            new Team{ Id=30, Name="Vegas Golden Knights",    ShortName="VGK", LeagueType=LeagueType.NHL},
            new Team{ Id=31, Name="Washington Capitals",     ShortName="WSH", LeagueType=LeagueType.NHL},
            new Team{ Id=32, Name="Winnipeg Jets",           ShortName="WPG", LeagueType=LeagueType.NHL},
        };

        modelBuilder.Entity<Team>().HasData(teams);

        // Seed point reasons
        var pointReasons = new List<PointReason>
        {
            // Negative reasons
            new PointReason{ Id=1, Name="Penalty", PointType=PointType.Negative, IsActive=true},
            new PointReason{ Id=2, Name="Secondary Penalty", PointType=PointType.Negative, IsActive=true},
            new PointReason{ Id=3, Name="Not Scoring A Goal", PointType=PointType.Negative, IsActive=true},
            new PointReason{ Id=4, Name="Scoring 10 Goals", PointType=PointType.Negative, IsActive=true},
            new PointReason{ Id=5, Name="Last Minute Action", PointType=PointType.Negative, IsActive=true},
            new PointReason{ Id=6, Name="Own Goal", PointType=PointType.Negative, IsActive=true},
            new PointReason{ Id=7, Name="Error In Defense", PointType=PointType.Negative, IsActive=true},
            // Positive reasons (mirrors of the above)
            new PointReason{ Id=9,  Name="Penalty", PointType=PointType.Positive, IsActive=true},
            new PointReason{ Id=10, Name="Secondary Penalty", PointType=PointType.Positive, IsActive=true},
            new PointReason{ Id=11, Name="Not Scoring A Goal", PointType=PointType.Positive, IsActive=true},
            new PointReason{ Id=12, Name="Scoring 10 Goals", PointType=PointType.Positive, IsActive=true},
            new PointReason{ Id=13, Name="Last Minute Action", PointType=PointType.Positive, IsActive=true},
            new PointReason{ Id=14, Name="Own Goal", PointType=PointType.Positive, IsActive=true},
            new PointReason{ Id=15, Name="Error In Defense", PointType=PointType.Positive, IsActive=true},
            // Neutral reasons
            new PointReason{ Id=17, Name="Shorthanded Goal", PointType=PointType.Neutral, IsActive=true},
            new PointReason{ Id=18, Name="Secondary Shorthanded Goal", PointType=PointType.Neutral, IsActive=true},
            // Negative-only reasons (no positive counterpart)
            new PointReason{ Id=19, Name="Offside", PointType=PointType.Negative, IsActive=true},
            new PointReason{ Id=20, Name="Icing",   PointType=PointType.Negative, IsActive=true},
            // Neutral counterparts — every 3rd neutral Offside/Icing auto-creates the Negative one above (Id 19/20)
            new PointReason{ Id=21, Name="Offside", PointType=PointType.Neutral, IsActive=true},
            new PointReason{ Id=22, Name="Icing",   PointType=PointType.Neutral, IsActive=true},
        };

        modelBuilder.Entity<PointReason>().HasData(pointReasons);

        // Default money config
        modelBuilder.Entity<MoneyConfig>().HasData(new MoneyConfig
        {
            Id = 1,
            NegativePointValue = 0.50m,
            PositivePointValue = 0.25m,
            EffectiveFrom = new DateTime(2000, 1, 1)
        });
    }

    public override int SaveChanges(bool acceptAllChangesOnSuccess)
    {
        var seasonIds = CollectSeasonsWithChangedUserEvents();
        if (seasonIds.Count > 0)
            UserSeasonEventDistributions.RemoveRange(
                UserSeasonEventDistributions.Where(d => seasonIds.Contains(d.SeasonId)).ToList());
        return base.SaveChanges(acceptAllChangesOnSuccess);
    }

    public override async Task<int> SaveChangesAsync(bool acceptAllChangesOnSuccess, CancellationToken cancellationToken = default)
    {
        var seasonIds = CollectSeasonsWithChangedUserEvents();
        if (seasonIds.Count > 0)
            UserSeasonEventDistributions.RemoveRange(
                await UserSeasonEventDistributions.Where(d => seasonIds.Contains(d.SeasonId)).ToListAsync(cancellationToken));
        return await base.SaveChangesAsync(acceptAllChangesOnSuccess, cancellationToken);
    }

    // Seasons whose cached UserSeasonEventDistribution rows would be stale after this save:
    // any change to a user match or its goals/penalties/points, to a match's completion state,
    // or to a point reason's type (which affects every season).
    private HashSet<int> CollectSeasonsWithChangedUserEvents()
    {
        var seasonIds = new HashSet<int>();
        var userMatchIds = new HashSet<int>();
        var allSeasons = false;

        foreach (var entry in ChangeTracker.Entries())
        {
            if (entry.State is not (EntityState.Added or EntityState.Modified or EntityState.Deleted)) continue;
            switch (entry.Entity)
            {
                case UserMatch um:
                    seasonIds.Add(um.SeasonId);
                    if (entry.State == EntityState.Modified)
                        seasonIds.Add((int)entry.Property(nameof(UserMatch.SeasonId)).OriginalValue!);
                    break;
                case UserMatchGoal g:
                    userMatchIds.Add(g.UserMatchId);
                    break;
                case UserMatchPenalty p:
                    userMatchIds.Add(p.UserMatchId);
                    break;
                case UserMatchPoint p:
                    userMatchIds.Add(p.UserMatchId);
                    break;
                case Match m when entry.State != EntityState.Modified
                                  || entry.Property(nameof(Match.CompletionType)).IsModified
                                  || entry.Property(nameof(Match.SeasonId)).IsModified:
                    seasonIds.Add(m.SeasonId);
                    if (entry.State == EntityState.Modified)
                        seasonIds.Add((int)entry.Property(nameof(Match.SeasonId)).OriginalValue!);
                    break;
                case PointReason when entry.State == EntityState.Modified:
                    allSeasons = true;
                    break;
            }
        }

        if (allSeasons)
            return UserSeasonEventDistributions.Select(d => d.SeasonId).Distinct().ToHashSet();

        if (userMatchIds.Count > 0)
        {
            foreach (var um in UserMatches.Local.Where(um => userMatchIds.Contains(um.Id)))
                seasonIds.Add(um.SeasonId);
            seasonIds.UnionWith(UserMatches.AsNoTracking()
                .Where(um => userMatchIds.Contains(um.Id))
                .Select(um => um.SeasonId)
                .ToList());
        }

        return seasonIds;
    }
}
