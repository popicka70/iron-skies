using System;
using System.Collections.Generic;
using System.Globalization;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using IronSkies.Game.Net;
using IronSkies.Game.UI;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class Launcher : Control
{
    private sealed record FoundServer(
        string Name,
        string Address,
        int Port,
        int Players,
        int MaxPlayers,
        bool HasPassword,
        bool Whitelist,
        string Theatre,
        string WeatherPreset,
        string Version,
        ServerSource Source,
        bool IsManaged = false);
    private ServerModeProbe? _joinProbe;

    private void OnServerSelected(long index)
    {
        string metadata = _servers.GetItemMetadata((int)index).AsString();
        string[] parts = metadata.Split('\n');
        if (parts.Length == 2)
        {
            _syncingDirectConnect = true;
            try
            {
                _address.Text = parts[0];
                _port.Text = parts[1];
            }
            finally
            {
                _syncingDirectConnect = false;
            }

            SyncManagedServerSelectionFromInputs();
        }
    }

    private void PopulateServerSourceFilterOptions()
    {
        if (_serverSourceFilterOption is null)
        {
            return;
        }

        _serverSourceFilterOption.Clear();
        _serverSourceFilterOption.AddItem(LocalizationService.Tr("menu.server_source_all"));
        _serverSourceFilterOption.SetItemMetadata(0, (int)ServerSourceFilter.All);
        _serverSourceFilterOption.AddItem(LocalizationService.Tr("menu.server_source_lan"));
        _serverSourceFilterOption.SetItemMetadata(1, (int)ServerSourceFilter.Lan);
        _serverSourceFilterOption.AddItem(LocalizationService.Tr("menu.server_source_internet"));
        _serverSourceFilterOption.SetItemMetadata(2, (int)ServerSourceFilter.Internet);
        _serverSourceFilterOption.Selected = (int)_serverSourceFilter;
    }

    private void CommitRegistryUrlSetting()
    {
        if (_syncingSettings || _registryUrlInput is null)
        {
            return;
        }

        string normalized = _registryUrlInput.Text.Trim();
        if (!string.Equals(normalized, GameSettings.RegistryUrl, StringComparison.Ordinal))
        {
            GameSettings.RegistryUrl = normalized;
            GameSettings.Save();
        }
    }

    private void StartScan()
    {
        CloseBrowserSocket();
        CancelRegistryFetch();
        CancelManagedServerFetch();
        _found.Clear();
        _servers?.Clear();
        _registryFetchError = false;
        _registryInvalidUrl = false;
        _lanScanActive = false;

        // Re-seed already-fetched managed servers immediately while refreshing in the background.
        if (!_silentScan && _managedServers.Count > 0)
        {
            AddManagedServersToFound();
            RebuildServerList();
        }

        _browserSocket = new PacketPeerUdp();
        if (BindBrowserSocket(_browserSocket))
        {
            _browserSocket.SetBroadcastEnabled(true);
            byte[] query = DiscoveryProtocol.EncodeQuery();
            SendQuery("255.255.255.255", query);
            SendQuery("127.0.0.1", query);
            _scanRemaining = 1.5;
            _lanScanActive = true;
        }
        else
        {
            _browserSocket = null;
        }

        string rawRegistryUrl = (_registryUrlInput?.Text ?? GameSettings.RegistryUrl ?? "").Trim();
        if (!string.IsNullOrEmpty(rawRegistryUrl))
        {
            if (ServerRegistryHttpClient.TryNormalizeRegistryBaseUrl(rawRegistryUrl, out Uri? baseUri)
                && baseUri is not null)
            {
                _registryCts = new CancellationTokenSource();
                _registryFetchTask = ServerRegistryHttpClient.FetchServersAsync(baseUri, ct: _registryCts.Token);
            }
            else
            {
                _registryInvalidUrl = true;
            }
        }

        StartManagedServerFetch();

        if (!_lanScanActive && _registryFetchTask is null && _managedServersFetchTask is null)
        {
            if (!_silentScan && _scanStatus is not null)
            {
                _scanStatus.Text = _registryInvalidUrl
                    ? LocalizationService.Tr("menu.scan_invalid_registry")
                    : LocalizationService.Tr("menu.scan_error");
            }
            else if (_silentScan)
            {
                FinishScan();
            }

            return;
        }

        if (!_silentScan && _scanStatus is not null)
        {
            _scanStatus.Text = LocalizationService.Tr("menu.scan_scanning");
        }
    }

    private void StartManagedServerFetch()
    {
        CancelManagedServerFetch();
        Uri? managedUri = ManagedServerHttpClient.ResolveManagedServersUri(requireExplicitEnv: _silentScan);
        if (managedUri is null)
        {
            _managedServersLoading = false;
            RebuildManagedServerDropdown();
            return;
        }

        _managedServersLoading = true;
        _managedServersFailed = false;
        RebuildManagedServerDropdown();
        _managedServersCts = new CancellationTokenSource();
        _managedServersFetchTask = ManagedServerHttpClient.FetchAsync(managedUri, _managedServersCts.Token);
    }

    private void CancelManagedServerFetch()
    {
        _managedServersCts?.Cancel();
        _managedServersCts?.Dispose();
        _managedServersCts = null;
        _managedServersFetchTask = null;
        _managedServersLoading = false;
    }

    public override void _Process(double delta)
    {
        if (_updateCheckCliTask is { IsCompleted: true } completedUpdate)
        {
            _updateCheckCliTask = null;
            UpdateCheckResult updateResult = completedUpdate.GetAwaiter().GetResult();
            string latest = string.IsNullOrEmpty(updateResult.LatestVersion)
                ? "none"
                : updateResult.LatestVersion;
            GD.Print($"[update-check] status={updateResult.Status} current={updateResult.CurrentVersion} latest={latest}"
                     + (string.IsNullOrEmpty(updateResult.ErrorMessage) ? "" : $" error={updateResult.ErrorMessage}"));
            GetTree().Quit(updateResult.Status == UpdateCheckStatus.Invalid ? 1 : 0);
            return;
        }

        if (_calibratingAxis is not null
            && HotasInput.ReadRawAxis(_calibratingAxis.Value, out double raw))
        {
            _calibrationMin = System.Math.Min(_calibrationMin, raw);
            _calibrationMax = System.Math.Max(_calibrationMax, raw);
            if (_hotasStatus is not null)
            {
                _hotasStatus.Text = LocalizationService.TrFormat(
                    "settings.hotas.calibrating_live",
                    HotasInput.AxisBindings[_calibratingAxis.Value].AxisIndex + 1,
                    raw.ToString("F2", CultureInfo.InvariantCulture),
                    _calibrationMin.ToString("F2", CultureInfo.InvariantCulture),
                    _calibrationMax.ToString("F2", CultureInfo.InvariantCulture));
            }
        }

        if (_managedServersFetchTask is { IsCompleted: true } completedManaged)
        {
            _managedServersFetchTask = null;
            _managedServersLoading = false;
            ManagedServerFetchResult managedResult = completedManaged.GetAwaiter().GetResult();
            HandleManagedServerFetchResult(managedResult);
            if (!_lanScanActive && _registryFetchTask is null)
            {
                FinishScan();
            }
        }

        if (_registryFetchTask is { IsCompleted: true } completedFetch)
        {
            _registryFetchTask = null;
            RegistryFetchResult fetchResult = completedFetch.GetAwaiter().GetResult();
            HandleRegistryFetchResult(fetchResult);
            if (!_lanScanActive && _managedServersFetchTask is null)
            {
                FinishScan();
            }
        }

        if (!_lanScanActive || _browserSocket is null)
        {
            return;
        }

        while (_browserSocket.GetAvailablePacketCount() > 0)
        {
            byte[] packet = _browserSocket.GetPacket();
            string ip = _browserSocket.GetPacketIP();
            if (DiscoveryProtocol.TryDecodeResponse(
                packet, out string name, out int port, out int players, out int maxPlayers,
                out bool hasPassword))
            {
                AddLanServer(ip, name, port, players, maxPlayers, hasPassword);
            }
        }

        _scanRemaining -= delta;
        if (_scanRemaining <= 0.0)
        {
            _lanScanActive = false;
            CloseBrowserSocket();
            if ((_registryFetchTask is null && _managedServersFetchTask is null) || _silentScan == false)
            {
                FinishScan();
            }
        }
    }

    private void AddLanServer(
        string ip, string name, int port, int players, int maxPlayers, bool hasPassword)
    {
        // The same local server can answer both the broadcast and the loopback probe.
        // Prefer the non-loopback address when both arrive.
        string key = $"LAN|{name}|{port}";
        bool loopback = ip is "127.0.0.1" or "::1" or "::ffff:127.0.0.1";
        if (_found.TryGetValue(key, out FoundServer? existing))
        {
            bool existingLoopback =
                existing.Address is "127.0.0.1" or "::1" or "::ffff:127.0.0.1";
            if (!existingLoopback || loopback)
            {
                return;
            }
        }

        _found[key] = new FoundServer(
            name,
            ip,
            port,
            players,
            maxPlayers,
            hasPassword,
            Whitelist: false,
            Theatre: "",
            WeatherPreset: "",
            Version: ServerRegistryModel.CurrentServerVersion,
            ServerSource.Lan);
        if (_silentScan)
        {
            return;
        }

        RebuildServerList();
        UpdateScanStatusLabel();
    }

    private void HandleManagedServerFetchResult(ManagedServerFetchResult result)
    {
        if (!result.Ok)
        {
            _managedServersFailed = true;
            if (!_silentScan)
            {
                RebuildManagedServerDropdown();
                UpdateScanStatusLabel();
            }

            return;
        }

        _managedServersFailed = false;
        _managedServers.Clear();
        for (int i = 0; i < result.Servers.Count; i++)
        {
            _managedServers.Add(result.Servers[i]);
        }

        AddManagedServersToFound();
        if (_silentScan)
        {
            return;
        }

        RebuildManagedServerDropdown();
        RebuildServerList();
        UpdateScanStatusLabel();
    }

    private void AddManagedServersToFound()
    {
        for (int i = 0; i < _managedServers.Count; i++)
        {
            ManagedServerEntry s = _managedServers[i];
            string key = $"INET|{s.Address}|{s.Port}";
            if (_found.TryGetValue(key, out FoundServer? existing) && !existing.IsManaged)
            {
                // Preserve live player/theatre metadata from a dynamic registry while tagging as managed.
                _found[key] = existing with { IsManaged = true };
                continue;
            }

            _found[key] = new FoundServer(
                s.Name,
                s.Address,
                s.Port,
                Players: 0,
                MaxPlayers: 0,
                HasPassword: false,
                Whitelist: false,
                Theatre: "",
                WeatherPreset: "",
                Version: ServerRegistryModel.CurrentServerVersion,
                ServerSource.Internet,
                IsManaged: true);
        }
    }

    private void HandleRegistryFetchResult(RegistryFetchResult result)
    {
        if (!result.Ok)
        {
            _registryFetchError = true;
            if (!_silentScan)
            {
                UpdateScanStatusLabel();
            }
            return;
        }

        for (int i = 0; i < result.Servers.Count; i++)
        {
            ServerRegistryEntry s = result.Servers[i];
            string key = $"INET|{s.Host}|{s.Port}";
            bool isManaged = _found.TryGetValue(key, out FoundServer? prev) && prev.IsManaged;
            _found[key] = new FoundServer(
                s.Name,
                s.Host,
                s.Port,
                s.Players,
                s.MaxPlayers,
                s.HasPassword,
                s.Whitelist,
                s.Theatre,
                s.WeatherPreset,
                s.Version,
                ServerSource.Internet,
                IsManaged: isManaged);
        }

        if (_silentScan)
        {
            return;
        }

        RebuildServerList();
        UpdateScanStatusLabel();
    }

    private List<FoundServer> GetFilteredSortedServers()
    {
        var list = new List<FoundServer>(_found.Count);
        foreach (FoundServer server in _found.Values)
        {
            if (_serverSourceFilter == ServerSourceFilter.Lan && server.Source != ServerSource.Lan)
            {
                continue;
            }

            if (_serverSourceFilter == ServerSourceFilter.Internet && server.Source != ServerSource.Internet)
            {
                continue;
            }

            list.Add(server);
        }

        list.Sort((a, b) =>
        {
            int cmp = b.Players.CompareTo(a.Players);
            if (cmp != 0) return cmp;
            cmp = b.IsManaged.CompareTo(a.IsManaged);
            if (cmp != 0) return cmp;
            cmp = string.Compare(a.Name, b.Name, StringComparison.OrdinalIgnoreCase);
            if (cmp != 0) return cmp;
            cmp = a.Source.CompareTo(b.Source);
            if (cmp != 0) return cmp;
            cmp = string.Compare(a.Address, b.Address, StringComparison.OrdinalIgnoreCase);
            if (cmp != 0) return cmp;
            return a.Port.CompareTo(b.Port);
        });
        return list;
    }

    private void RebuildServerList()
    {
        if (_servers is null)
        {
            return;
        }

        _servers.Clear();
        List<FoundServer> visible = GetFilteredSortedServers();
        for (int i = 0; i < visible.Count; i++)
        {
            FoundServer server = visible[i];
            int index = _servers.ItemCount;
            string line = server.IsManaged && server.MaxPlayers <= 0
                ? new ManagedServerEntry(server.Name, server.Address, server.Port).BrowserLine
                : ServerRegistryModel.FormatBrowserEntry(
                    server.Source,
                    server.Name,
                    server.Address,
                    server.Port,
                    server.Players,
                    server.MaxPlayers,
                    server.HasPassword,
                    server.Whitelist,
                    server.Source == ServerSource.Internet ? server.Theatre : null);
            _servers.AddItem(line);
            _servers.SetItemMetadata(index, $"{server.Address}\n{server.Port}");
        }
    }

    private void UpdateScanStatusLabel()
    {
        if (_scanStatus is null)
        {
            return;
        }

        int visibleCount = _servers?.ItemCount ?? 0;
        if (_registryInvalidUrl)
        {
            _scanStatus.Text = LocalizationService.Tr("menu.scan_invalid_registry");
            return;
        }

        if (_lanScanActive || _registryFetchTask is not null || _managedServersFetchTask is not null)
        {
            _scanStatus.Text = visibleCount == 0
                ? LocalizationService.Tr("menu.scan_scanning")
                : LocalizationService.Tr("menu.scan_found", visibleCount);
            return;
        }

        if (_registryFetchError)
        {
            _scanStatus.Text = visibleCount == 0
                ? LocalizationService.Tr("menu.scan_none_registry_err")
                : LocalizationService.Tr("menu.scan_found_registry_err", visibleCount);
            return;
        }

        _scanStatus.Text = visibleCount == 0
            ? LocalizationService.Tr("menu.scan_none")
            : LocalizationService.Tr("menu.scan_found", visibleCount);
    }

    private void SendQuery(string address, byte[] query)
    {
        if (_browserSocket is null)
        {
            return;
        }

        if (_browserSocket.SetDestAddress(address, DiscoveryProtocol.DefaultPort) == Error.Ok)
        {
            _browserSocket.PutPacket(query);
        }
    }

    private static bool BindBrowserSocket(PacketPeerUdp socket)
    {
        if (socket.Bind(0) == Error.Ok)
        {
            return true;
        }

        for (int attempt = 0; attempt < 16; attempt++)
        {
            int port = 40000 + (int)(GD.Randi() % 20000);
            if (socket.Bind(port) == Error.Ok)
            {
                return true;
            }
        }

        socket.Close();
        return false;
    }

    private void FinishScan()
    {
        CloseBrowserSocket();
        if (_silentScan)
        {
            if (_registryFetchTask is not null || _managedServersFetchTask is not null)
            {
                return;
            }

            List<FoundServer> sorted = GetFilteredSortedServers();
            for (int i = 0; i < sorted.Count; i++)
            {
                FoundServer server = sorted[i];
                string srcTag = server.Source == ServerSource.Lan
                    ? "[LAN]"
                    : (server.IsManaged && server.MaxPlayers <= 0 ? "[OFFICIAL]" : "[INET]");
                string pwTag = server.HasPassword ? "[PW] " : "";
                string wlTag = server.Whitelist ? "[WL] " : "";
                GD.Print($"[scan] {srcTag} {pwTag}{wlTag}{server.Name} | " +
                         $"{server.Address}:{server.Port} | " +
                         $"{server.Players}/{server.MaxPlayers}" +
                         (string.IsNullOrEmpty(server.Theatre) ? "" : $" | {server.Theatre}"));
            }

            GD.Print($"[scan] {sorted.Count} server(s) found");
            GetTree().Quit();
            return;
        }

        UpdateScanStatusLabel();
    }

    private void CloseBrowserSocket()
    {
        _lanScanActive = false;
        _browserSocket?.Close();
        _browserSocket = null;
    }

    private void CancelRegistryFetch()
    {
        _registryCts?.Cancel();
        _registryCts?.Dispose();
        _registryCts = null;
        _registryFetchTask = null;
    }

    private void OnJoinPressed()
    {
        if (_joinProbe is not null)
        {
            return;
        }

        CloseBrowserSocket();
        CancelRegistryFetch();
        CancelManagedServerFetch();
        string rawAddress = string.IsNullOrWhiteSpace(_address.Text) ? "127.0.0.1" : _address.Text.Trim();
        int port = ParsePort();
        string address = rawAddress;
        if (ManagedServerListModel.TrySplitHostAndPort(rawAddress, port, out string splitHost, out int splitPort))
        {
            address = splitHost;
            port = splitPort;
            _syncingDirectConnect = true;
            try
            {
                _address.Text = address;
                _port.Text = port.ToString(CultureInfo.InvariantCulture);
            }
            finally
            {
                _syncingDirectConnect = false;
            }
        }
        string password = _password?.Text ?? "";
        if (ReadOption("--join") is null)
        {
            GameSettings.LastServerAddress = address;
            GameSettings.LastServerPort = port;
            GameSettings.Save();
        }

        ShowJoinStatus(LocalizationService.Tr("mp.connecting_to", address, port));

        // A flat and a globe client load different worlds, so ask the server first.
        _joinProbe = new ServerModeProbe(address, port, mode => OnServerModeKnown(address, port, password, mode));
        AddChild(_joinProbe);
    }

    private void OnServerModeKnown(string address, int port, string password, ServerModeResult mode)
    {
        _joinProbe = null;
        GD.Print($"[join] {address}:{port} mode={mode}");
        if (_navigation.Current != LauncherScreen.Online)
        {
            ShowJoinStatus(""); // The player went to another screen in the meantime.
            return;
        }

        if (mode == ServerModeResult.NoAnswer)
        {
            ShowJoinStatus(LocalizationService.Tr("mp.no_answer", address, port));
            return;
        }

        if (mode == ServerModeResult.Globe && !TheatreCatalog.IsGeodeticInstalled())
        {
            ShowJoinStatus(TheatreCatalog.FormatMissingPackMessage(TheatreCatalog.EuropeId));
            return;
        }

        if (mode == ServerModeResult.GlobeSolomons && !TheatreCatalog.IsInstalled(TheatreCatalog.SolomonsId))
        {
            ShowJoinStatus(TheatreCatalog.FormatMissingPackMessage(TheatreCatalog.SolomonsId));
            return;
        }

        if (mode == ServerModeResult.GlobeUniversal && !TheatreCatalog.IsInstalled(TheatreCatalog.EarthGlobeId))
        {
            ShowJoinStatus(TheatreCatalog.FormatMissingPackMessage(TheatreCatalog.EarthGlobeId));
            return;
        }

        LaunchConfig.Address = address;
        LaunchConfig.Port = port;
        LaunchConfig.Password = password;
        LaunchConfig.ServerGlobe = mode switch
        {
            ServerModeResult.Globe or ServerModeResult.GlobeSolomons or ServerModeResult.GlobeUniversal => true,
            ServerModeResult.Flat => false,
            _ => null,
        };
        LaunchConfig.ServerTheatre = mode switch
        {
            ServerModeResult.GlobeUniversal => TheatreCatalog.EarthGlobeId,
            ServerModeResult.GlobeSolomons => TheatreCatalog.SolomonsId,
            ServerModeResult.Globe => TheatreCatalog.EuropeId,
            _ => null,
        };
        LoadingScreen.Go("res://scenes/Multiplayer.tscn",
            LocalizationService.Tr("mp.joining_title"),
            $"{address}:{port}");
    }

    private void ShowJoinStatus(string text)
    {
        if (_status is not null)
        {
            _status.Text = text;
        }
    }

    private void CancelJoinProbe()
    {
        _joinProbe?.QueueFree();
        _joinProbe = null;
    }

    // --join <address> [--port <n>] [--password <text>]: opens Online and presses Join as a player would.
    private void JoinFromCommandLine(string address)
    {
        ShowOnline(startScan: false);
        _address.Text = address;
        _port.Text = ResolveJoinPort().ToString(CultureInfo.InvariantCulture);
        _password.Text = ReadOption("--password") ?? "";
        OnJoinPressed();
    }

    private int ResolveJoinPort()
    {
        if (int.TryParse(ReadOption("--port"), out int cliPort) && cliPort is > 0 and < 65536)
        {
            return cliPort;
        }

        return ParsePort();
    }

    private int ParsePort() =>
        int.TryParse(_port?.Text, out int port) && port is > 0 and < 65536
            ? port
            : LaunchConfig.DefaultPort;

}
