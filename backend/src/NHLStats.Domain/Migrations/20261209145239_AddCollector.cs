using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

#pragma warning disable CA1814 // Prefer jagged arrays over multidimensional

namespace NHLStats.Domain.Migrations
{
    /// <inheritdoc />
    public partial class AddCollector : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.AddColumn<string>(
                name: "Color",
                table: "UserMatches",
                type: "nvarchar(16)",
                maxLength: 16,
                nullable: true);

            migrationBuilder.AddColumn<string>(
                name: "Color",
                table: "SeasonUsers",
                type: "nvarchar(16)",
                maxLength: 16,
                nullable: true);

            migrationBuilder.AddColumn<string>(
                name: "GameClock",
                table: "MatchEvents",
                type: "nvarchar(16)",
                maxLength: 16,
                nullable: true);

            migrationBuilder.AddColumn<int>(
                name: "Period",
                table: "MatchEvents",
                type: "int",
                nullable: true);

            migrationBuilder.CreateTable(
                name: "ApiKeys",
                columns: table => new
                {
                    Id = table.Column<int>(type: "int", nullable: false)
                        .Annotation("SqlServer:Identity", "1, 1"),
                    Name = table.Column<string>(type: "nvarchar(100)", maxLength: 100, nullable: false),
                    Prefix = table.Column<string>(type: "nvarchar(16)", maxLength: 16, nullable: false),
                    KeyHash = table.Column<string>(type: "nvarchar(64)", maxLength: 64, nullable: false),
                    CreatedAt = table.Column<DateTime>(type: "datetime2", nullable: false),
                    LastUsedAt = table.Column<DateTime>(type: "datetime2", nullable: true),
                    RevokedAt = table.Column<DateTime>(type: "datetime2", nullable: true)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_ApiKeys", x => x.Id);
                });

            migrationBuilder.CreateTable(
                name: "PositionColors",
                columns: table => new
                {
                    Position = table.Column<int>(type: "int", nullable: false),
                    Color = table.Column<string>(type: "nvarchar(16)", maxLength: 16, nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_PositionColors", x => x.Position);
                });

            migrationBuilder.CreateTable(
                name: "UserMatchAssists",
                columns: table => new
                {
                    Id = table.Column<int>(type: "int", nullable: false)
                        .Annotation("SqlServer:Identity", "1, 1"),
                    UserMatchId = table.Column<int>(type: "int", nullable: false),
                    RosterPlayerId = table.Column<int>(type: "int", nullable: false),
                    UserMatchGoalId = table.Column<int>(type: "int", nullable: true),
                    MatchEventId = table.Column<int>(type: "int", nullable: true),
                    MatchEventProposalId = table.Column<int>(type: "int", nullable: true),
                    CreatedAt = table.Column<DateTime>(type: "datetime2", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_UserMatchAssists", x => x.Id);
                    table.ForeignKey(
                        name: "FK_UserMatchAssists_RosterPlayers_RosterPlayerId",
                        column: x => x.RosterPlayerId,
                        principalTable: "RosterPlayers",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                    table.ForeignKey(
                        name: "FK_UserMatchAssists_UserMatches_UserMatchId",
                        column: x => x.UserMatchId,
                        principalTable: "UserMatches",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "UserMatchFights",
                columns: table => new
                {
                    Id = table.Column<int>(type: "int", nullable: false)
                        .Annotation("SqlServer:Identity", "1, 1"),
                    UserMatchId = table.Column<int>(type: "int", nullable: false),
                    RosterPlayerId = table.Column<int>(type: "int", nullable: true),
                    Outcome = table.Column<int>(type: "int", nullable: false),
                    MatchEventProposalId = table.Column<int>(type: "int", nullable: true),
                    CreatedAt = table.Column<DateTime>(type: "datetime2", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_UserMatchFights", x => x.Id);
                    table.ForeignKey(
                        name: "FK_UserMatchFights_RosterPlayers_RosterPlayerId",
                        column: x => x.RosterPlayerId,
                        principalTable: "RosterPlayers",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                    table.ForeignKey(
                        name: "FK_UserMatchFights_UserMatches_UserMatchId",
                        column: x => x.UserMatchId,
                        principalTable: "UserMatches",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "MatchEventProposals",
                columns: table => new
                {
                    Id = table.Column<int>(type: "int", nullable: false)
                        .Annotation("SqlServer:Identity", "1, 1"),
                    MatchId = table.Column<int>(type: "int", nullable: false),
                    ApiKeyId = table.Column<int>(type: "int", nullable: false),
                    ClientEventId = table.Column<string>(type: "nvarchar(64)", maxLength: 64, nullable: false),
                    EventType = table.Column<int>(type: "int", nullable: false),
                    IsOpponent = table.Column<bool>(type: "bit", nullable: false),
                    EventSubtype = table.Column<string>(type: "nvarchar(32)", maxLength: 32, nullable: true),
                    GoalType = table.Column<int>(type: "int", nullable: true),
                    UserId = table.Column<int>(type: "int", nullable: true),
                    RosterPlayerId = table.Column<int>(type: "int", nullable: true),
                    Assist1UserId = table.Column<int>(type: "int", nullable: true),
                    Assist1RosterPlayerId = table.Column<int>(type: "int", nullable: true),
                    Assist2UserId = table.Column<int>(type: "int", nullable: true),
                    Assist2RosterPlayerId = table.Column<int>(type: "int", nullable: true),
                    FightOutcome = table.Column<int>(type: "int", nullable: true),
                    Period = table.Column<int>(type: "int", nullable: true),
                    GameClock = table.Column<string>(type: "nvarchar(16)", maxLength: 16, nullable: true),
                    Strength = table.Column<string>(type: "nvarchar(16)", maxLength: 16, nullable: true),
                    Confidence = table.Column<int>(type: "int", nullable: false),
                    Note = table.Column<string>(type: "nvarchar(500)", maxLength: 500, nullable: true),
                    MediaRef = table.Column<string>(type: "nvarchar(260)", maxLength: 260, nullable: true),
                    OccurredAt = table.Column<DateTime>(type: "datetime2", nullable: true),
                    Status = table.Column<int>(type: "int", nullable: false),
                    MatchEventId = table.Column<int>(type: "int", nullable: true),
                    CreatedAt = table.Column<DateTime>(type: "datetime2", nullable: false),
                    ResolvedAt = table.Column<DateTime>(type: "datetime2", nullable: true)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_MatchEventProposals", x => x.Id);
                    table.ForeignKey(
                        name: "FK_MatchEventProposals_ApiKeys_ApiKeyId",
                        column: x => x.ApiKeyId,
                        principalTable: "ApiKeys",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                    table.ForeignKey(
                        name: "FK_MatchEventProposals_Matches_MatchId",
                        column: x => x.MatchId,
                        principalTable: "Matches",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.InsertData(
                table: "PositionColors",
                columns: new[] { "Position", "Color" },
                values: new object[,]
                {
                    { 0, "blue" },
                    { 1, "yellow" },
                    { 2, "red" },
                    { 3, "green" },
                    { 4, "cyan" }
                });

            migrationBuilder.CreateIndex(
                name: "IX_ApiKeys_KeyHash",
                table: "ApiKeys",
                column: "KeyHash",
                unique: true);

            migrationBuilder.CreateIndex(
                name: "IX_MatchEventProposals_ApiKeyId_ClientEventId",
                table: "MatchEventProposals",
                columns: new[] { "ApiKeyId", "ClientEventId" },
                unique: true);

            migrationBuilder.CreateIndex(
                name: "IX_MatchEventProposals_MatchId_Status",
                table: "MatchEventProposals",
                columns: new[] { "MatchId", "Status" });

            migrationBuilder.CreateIndex(
                name: "IX_UserMatchAssists_MatchEventId",
                table: "UserMatchAssists",
                column: "MatchEventId");

            migrationBuilder.CreateIndex(
                name: "IX_UserMatchAssists_RosterPlayerId",
                table: "UserMatchAssists",
                column: "RosterPlayerId");

            migrationBuilder.CreateIndex(
                name: "IX_UserMatchAssists_UserMatchGoalId",
                table: "UserMatchAssists",
                column: "UserMatchGoalId");

            migrationBuilder.CreateIndex(
                name: "IX_UserMatchAssists_UserMatchId",
                table: "UserMatchAssists",
                column: "UserMatchId");

            migrationBuilder.CreateIndex(
                name: "IX_UserMatchFights_RosterPlayerId",
                table: "UserMatchFights",
                column: "RosterPlayerId");

            migrationBuilder.CreateIndex(
                name: "IX_UserMatchFights_UserMatchId",
                table: "UserMatchFights",
                column: "UserMatchId");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable(
                name: "MatchEventProposals");

            migrationBuilder.DropTable(
                name: "PositionColors");

            migrationBuilder.DropTable(
                name: "UserMatchAssists");

            migrationBuilder.DropTable(
                name: "UserMatchFights");

            migrationBuilder.DropTable(
                name: "ApiKeys");

            migrationBuilder.DropColumn(
                name: "Color",
                table: "UserMatches");

            migrationBuilder.DropColumn(
                name: "Color",
                table: "SeasonUsers");

            migrationBuilder.DropColumn(
                name: "GameClock",
                table: "MatchEvents");

            migrationBuilder.DropColumn(
                name: "Period",
                table: "MatchEvents");
        }
    }
}
