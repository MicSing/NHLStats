using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using FluentAssertions;

namespace NHLStats.Api.Tests;

public class ReleaseNotesSeenTests : ApiTestBase
{
    public ReleaseNotesSeenTests(CustomWebApplicationFactory factory) : base(factory) { }

    private static async Task<string?> GetSeenAsync(HttpClient client)
    {
        var resp = await client.GetAsync("/api/auth/release-notes/seen");
        resp.StatusCode.Should().Be(HttpStatusCode.OK);
        var body = await resp.Content.ReadFromJsonAsync<JsonElement>();
        var value = body.GetProperty("lastSeenId");
        return value.ValueKind == JsonValueKind.Null ? null : value.GetString();
    }

    [Fact]
    public async Task Seen_RequiresSignIn()
    {
        var client = Factory.CreateClient();

        (await client.GetAsync("/api/auth/release-notes/seen")).StatusCode.Should().Be(HttpStatusCode.Unauthorized);
        (await client.PutAsJsonAsync("/api/auth/release-notes/seen", new { id = "2026-12-14" }))
            .StatusCode.Should().Be(HttpStatusCode.Unauthorized);
    }

    [Fact]
    public async Task Seen_IsStoredPerLoginAndOnlyMovesForward()
    {
        var client = await CreateAuthenticatedClientAsync();

        (await client.PutAsJsonAsync("/api/auth/release-notes/seen", new { id = "2026-12-14" }))
            .StatusCode.Should().Be(HttpStatusCode.NoContent);
        (await GetSeenAsync(client)).Should().Be("2026-12-14");

        // An older id (e.g. from a stale tab) does not move it back.
        (await client.PutAsJsonAsync("/api/auth/release-notes/seen", new { id = "2026-12-07" }))
            .StatusCode.Should().Be(HttpStatusCode.NoContent);
        (await GetSeenAsync(client)).Should().Be("2026-12-14");

        // A fresh sign-in (another device) sees the same value.
        var other = await CreateAuthenticatedClientAsync();
        (await GetSeenAsync(other)).Should().Be("2026-12-14");
    }

    [Fact]
    public async Task Seen_RejectsEmptyOrTooLongId()
    {
        var client = await CreateAuthenticatedClientAsync();

        (await client.PutAsJsonAsync("/api/auth/release-notes/seen", new { id = "" }))
            .StatusCode.Should().Be(HttpStatusCode.BadRequest);
        (await client.PutAsJsonAsync("/api/auth/release-notes/seen", new { id = new string('x', 33) }))
            .StatusCode.Should().Be(HttpStatusCode.BadRequest);
    }
}
