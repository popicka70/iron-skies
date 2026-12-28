using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class ManagedServerListModelTests
{
    [Fact]
    public void TryParseJson_ParsesOfficialSchemaDeduplicatesAndFormats()
    {
        const string json = """
        {
          "version": 1,
          "servers": [
            { "name": "Official Test Server (EU)", "address": "89.187.155.74", "port": 7777 },
            { "name": "Duplicate Endpoint Ignored", "address": "89.187.155.74", "port": 7777 },
            { "name": "Combined HostPort", "address": "eu2.iron-skies.net:7780" },
            { "name": "IPv6 Bracketed", "address": "[2001:db8::1]:7790" },
            { "name": "Legacy Host Alias", "host": "na.iron-skies.net", "port": 7778 },
            { "name": "", "address": "bad-name.example", "port": 7777 },
            { "name": "Bad Port", "address": "bad-port.example", "port": 99999 },
            { "name": "Bad Host", "address": "http://not-a-host/path", "port": 7777 }
          ]
        }
        """;

        Assert.True(ManagedServerListModel.TryParseJson(json, out IReadOnlyList<ManagedServerEntry> servers, out string err), err);
        Assert.Equal(4, servers.Count);

        Assert.Equal("Official Test Server (EU)", servers[0].Name);
        Assert.Equal("89.187.155.74", servers[0].Address);
        Assert.Equal(7777, servers[0].Port);
        Assert.Equal("89.187.155.74:7777", servers[0].EndpointDisplay);
        Assert.Contains("[OFFICIAL]", servers[0].BrowserLine, StringComparison.Ordinal);
        Assert.Contains("89.187.155.74:7777", servers[0].DropdownLabel, StringComparison.Ordinal);

        Assert.Equal("eu2.iron-skies.net", servers[1].Address);
        Assert.Equal(7780, servers[1].Port);

        Assert.Equal("2001:db8::1", servers[2].Address);
        Assert.Equal(7790, servers[2].Port);
        Assert.Equal("[2001:db8::1]:7790", servers[2].EndpointDisplay);

        Assert.Equal("na.iron-skies.net", servers[3].Address);
        Assert.Equal(7778, servers[3].Port);
    }

    [Fact]
    public void TryParseJson_AcceptsBareArray_AndRejectsInvalidVersionOrPayload()
    {
        const string bareArray = """[{"name":"Test","address":"89.187.155.74","port":7777}]""";
        Assert.True(ManagedServerListModel.TryParseJson(bareArray, out IReadOnlyList<ManagedServerEntry> list, out _));
        Assert.Single(list);

        Assert.False(ManagedServerListModel.TryParseJson("", out _, out _));
        Assert.False(ManagedServerListModel.TryParseJson("not-json", out _, out _));
        Assert.False(ManagedServerListModel.TryParseJson("""{"version":2,"servers":[]}""", out _, out _));
        Assert.False(ManagedServerListModel.TryParseJson("""{"version":1}""", out _, out _));
        Assert.False(ManagedServerListModel.TryParseJson(new string(' ', ManagedServerListModel.MaxPayloadBytes + 10), out _, out _));
    }

    [Theory]
    [InlineData("89.187.155.74", 7777, true, "89.187.155.74", 7777)]
    [InlineData("89.187.155.74:7788", 7777, true, "89.187.155.74", 7788)]
    [InlineData("  EU.Iron-Skies.Net : 7799 ", 7777, true, "eu.iron-skies.net", 7799)]
    [InlineData("[2001:db8::42]:7781", 7777, true, "2001:db8::42", 7781)]
    [InlineData("2001:db8::42", 7777, true, "2001:db8::42", 7777)]
    [InlineData("89.187.155.74:0", 7777, false, "", 7777)]
    [InlineData("89.187.155.74:70000", 7777, false, "", 7777)]
    [InlineData("89.187.155.74:abc", 7777, false, "", 7777)]
    [InlineData("https://89.187.155.74", 7777, false, "", 7777)]
    public void TrySplitHostAndPort_HandlesIpv4HostnamesIpv6AndRejectsBadInputs(
        string raw, int fallbackPort, bool expectedOk, string expectedHost, int expectedPort)
    {
        bool ok = ManagedServerListModel.TrySplitHostAndPort(raw, fallbackPort, out string host, out int port);
        Assert.Equal(expectedOk, ok);
        if (expectedOk)
        {
            Assert.Equal(expectedHost, host);
            Assert.Equal(expectedPort, port);
        }
    }

    [Fact]
    public void EndpointsMatch_NormalizesHostCaseAndIpv4MappedIpv6()
    {
        Assert.True(ManagedServerListModel.EndpointsMatch("89.187.155.74", 7777, "::ffff:89.187.155.74", 7777));
        Assert.True(ManagedServerListModel.EndpointsMatch("EU.Example.Net", 7777, "eu.example.net", 7777));
        Assert.False(ManagedServerListModel.EndpointsMatch("89.187.155.74", 7777, "89.187.155.74", 7778));
    }
}
