using Microsoft.AspNetCore.Identity;
using NHLStats.Domain.Entities;

namespace NHLStats.Domain.Identity;

public class ApplicationUser : IdentityUser
{
    public int? UserId { get; set; }
    public User? User { get; set; }
    public string? Alias { get; set; }
    public bool IsActive { get; set; } = true;

    /// <summary>Id of the newest release note ("What's new") this login has closed.</summary>
    [System.ComponentModel.DataAnnotations.MaxLength(32)]
    public string? LastSeenReleaseNoteId { get; set; }
}
