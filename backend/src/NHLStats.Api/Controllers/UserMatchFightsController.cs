using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using NHLStats.Application.DTOs;
using NHLStats.Application.Interfaces;

namespace NHLStats.Api.Controllers;

/// <summary>Fights a user's player took part in during a match, won or lost. Statistics only.</summary>
[ApiController]
[Route("api/usermatches/{userMatchId:int}/fights")]
public class UserMatchFightsController : ControllerBase
{
    private readonly IUserMatchService _service;

    public UserMatchFightsController(IUserMatchService service) => _service = service;

    [HttpGet]
    public async Task<IActionResult> GetAll(int userMatchId) =>
        Ok(await _service.GetFightsAsync(userMatchId));

    [Authorize(Roles = "Admin")]
    [HttpPost]
    public async Task<IActionResult> Add(int userMatchId, CreateUserMatchFightDto dto)
    {
        var (result, error) = await _service.AddFightAsync(userMatchId, dto);
        if (error != null) return BadRequest(new { error });
        return CreatedAtAction(nameof(GetAll), new { userMatchId }, result);
    }

    [Authorize(Roles = "Admin")]
    [HttpDelete("{fightId:int}")]
    public async Task<IActionResult> Delete(int userMatchId, int fightId)
    {
        var deleted = await _service.DeleteFightAsync(userMatchId, fightId);
        if (!deleted) return NotFound();
        return NoContent();
    }
}
