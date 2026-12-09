using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace NHLStats.Domain.Migrations
{
    /// <inheritdoc />
    public partial class AddPeriodBetting : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropIndex(
                name: "IX_MatchOdds_MatchId_BetType_TargetId",
                table: "MatchOdds");

            migrationBuilder.AddColumn<int>(
                name: "Period",
                table: "MatchOdds",
                type: "int",
                nullable: true);

            migrationBuilder.AddColumn<int>(
                name: "Period",
                table: "BetLegs",
                type: "int",
                nullable: true);

            migrationBuilder.CreateIndex(
                name: "IX_MatchOdds_MatchId_BetType_TargetId_Period",
                table: "MatchOdds",
                columns: new[] { "MatchId", "BetType", "TargetId", "Period" },
                unique: true,
                filter: "[TargetId] IS NOT NULL");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropIndex(
                name: "IX_MatchOdds_MatchId_BetType_TargetId_Period",
                table: "MatchOdds");

            migrationBuilder.DropColumn(
                name: "Period",
                table: "MatchOdds");

            migrationBuilder.DropColumn(
                name: "Period",
                table: "BetLegs");

            migrationBuilder.CreateIndex(
                name: "IX_MatchOdds_MatchId_BetType_TargetId",
                table: "MatchOdds",
                columns: new[] { "MatchId", "BetType", "TargetId" },
                unique: true,
                filter: "[TargetId] IS NOT NULL");
        }
    }
}
