using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace NHLStats.Domain.Migrations
{
    /// <inheritdoc />
    public partial class AddMatchEventFight : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.AddColumn<int>(
                name: "UserMatchFightId",
                table: "MatchEvents",
                type: "int",
                nullable: true);

            migrationBuilder.CreateIndex(
                name: "IX_MatchEvents_UserMatchFightId",
                table: "MatchEvents",
                column: "UserMatchFightId");

            migrationBuilder.AddForeignKey(
                name: "FK_MatchEvents_UserMatchFights_UserMatchFightId",
                table: "MatchEvents",
                column: "UserMatchFightId",
                principalTable: "UserMatchFights",
                principalColumn: "Id",
                onDelete: ReferentialAction.Restrict);
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropForeignKey(
                name: "FK_MatchEvents_UserMatchFights_UserMatchFightId",
                table: "MatchEvents");

            migrationBuilder.DropIndex(
                name: "IX_MatchEvents_UserMatchFightId",
                table: "MatchEvents");

            migrationBuilder.DropColumn(
                name: "UserMatchFightId",
                table: "MatchEvents");
        }
    }
}
