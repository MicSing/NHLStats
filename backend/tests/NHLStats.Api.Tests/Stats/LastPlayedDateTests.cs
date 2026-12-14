using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using FluentAssertions;

namespace NHLStats.Api.Tests;

public class LastPlayedDateTests : ApiTestBase
{
    public LastPlayedDateTests(CustomWebApplicationFactory factory) : base(factory) { }

    [Fact]
    public async Task GetLastPlayedDate_ReturnsOkWithDateOrNull()
    {
        var client = Factory.CreateClient();

        var resp = await client.GetAsync("/api/stats/last-played-date");

        resp.StatusCode.Should().Be(HttpStatusCode.OK);
        var body = await resp.Content.ReadFromJsonAsync<JsonElement>();
        body.TryGetProperty("lastPlayedDate", out var value).Should().BeTrue();
        value.ValueKind.Should().BeOneOf(JsonValueKind.Null, JsonValueKind.String);
        body.TryGetProperty("previousPlayedDate", out var previous).Should().BeTrue();
        previous.ValueKind.Should().BeOneOf(JsonValueKind.Null, JsonValueKind.String);
    }
}
