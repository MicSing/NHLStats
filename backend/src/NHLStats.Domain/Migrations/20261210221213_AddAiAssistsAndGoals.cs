using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace NHLStats.Domain.Migrations
{
    /// <inheritdoc />
    public partial class AddAiAssistsAndGoals : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.AddColumn<int>(
                name: "AiRosterPlayerId",
                table: "MatchEvents",
                type: "int",
                nullable: true);

            migrationBuilder.CreateTable(
                name: "MatchAiAssists",
                columns: table => new
                {
                    Id = table.Column<int>(type: "int", nullable: false)
                        .Annotation("SqlServer:Identity", "1, 1"),
                    MatchId = table.Column<int>(type: "int", nullable: false),
                    RosterPlayerId = table.Column<int>(type: "int", nullable: false),
                    MatchEventId = table.Column<int>(type: "int", nullable: true),
                    MatchEventProposalId = table.Column<int>(type: "int", nullable: true),
                    CreatedAt = table.Column<DateTime>(type: "datetime2", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_MatchAiAssists", x => x.Id);
                    table.ForeignKey(
                        name: "FK_MatchAiAssists_Matches_MatchId",
                        column: x => x.MatchId,
                        principalTable: "Matches",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Cascade);
                    table.ForeignKey(
                        name: "FK_MatchAiAssists_RosterPlayers_RosterPlayerId",
                        column: x => x.RosterPlayerId,
                        principalTable: "RosterPlayers",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                });

            migrationBuilder.CreateIndex(
                name: "IX_MatchEvents_AiRosterPlayerId",
                table: "MatchEvents",
                column: "AiRosterPlayerId");

            migrationBuilder.CreateIndex(
                name: "IX_MatchAiAssists_MatchEventId",
                table: "MatchAiAssists",
                column: "MatchEventId");

            migrationBuilder.CreateIndex(
                name: "IX_MatchAiAssists_MatchId",
                table: "MatchAiAssists",
                column: "MatchId");

            migrationBuilder.CreateIndex(
                name: "IX_MatchAiAssists_RosterPlayerId",
                table: "MatchAiAssists",
                column: "RosterPlayerId");

            migrationBuilder.AddForeignKey(
                name: "FK_MatchEvents_RosterPlayers_AiRosterPlayerId",
                table: "MatchEvents",
                column: "AiRosterPlayerId",
                principalTable: "RosterPlayers",
                principalColumn: "Id",
                onDelete: ReferentialAction.SetNull);
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropForeignKey(
                name: "FK_MatchEvents_RosterPlayers_AiRosterPlayerId",
                table: "MatchEvents");

            migrationBuilder.DropTable(
                name: "MatchAiAssists");

            migrationBuilder.DropIndex(
                name: "IX_MatchEvents_AiRosterPlayerId",
                table: "MatchEvents");

            migrationBuilder.DropColumn(
                name: "AiRosterPlayerId",
                table: "MatchEvents");
        }
    }
}
