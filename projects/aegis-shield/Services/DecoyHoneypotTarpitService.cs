using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Extensions.Hosting;
using AegisShield.Models;

namespace AegisShield.Services
{
    public class DecoyHoneypotTarpitService : IHostedService, IDisposable
    {
        private sealed class ActiveDecoyRunner
        {
            public DecoyEndpointConfig Config { get; set; } = new DecoyEndpointConfig();
            public TcpListener? Listener { get; set; }
            public CancellationTokenSource? Cts { get; set; }
            public bool IsListening { get; set; }
            public string StatusText { get; set; } = "Stopped";
            public int TotalHits;
            public int ActiveTarpits;
            public long TotalBytesDripped;
            public long TotalMillisecondsWasted;
            public DateTime? LastHitAt;
        }

        private readonly SecurityStateStore _store;
        private readonly FirewallDefenseService _firewall;
        private readonly ConcurrentDictionary<string, ActiveDecoyRunner> _runners =
            new ConcurrentDictionary<string, ActiveDecoyRunner>();
        private CancellationTokenSource _serviceCts = new CancellationTokenSource();

        // Track simulated loopback test tokens so users can safely test traps locally without alarming or blocking
        private readonly ConcurrentDictionary<string, DateTime> _expectedTestTokens =
            new ConcurrentDictionary<string, DateTime>();

        public DecoyHoneypotTarpitService(SecurityStateStore store, FirewallDefenseService firewall)
        {
            _store = store;
            _firewall = firewall;
        }

        public Task StartAsync(CancellationToken cancellationToken)
        {
            _serviceCts = new CancellationTokenSource();
            SyncRunnersWithConfig();
            return Task.CompletedTask;
        }

        public Task StopAsync(CancellationToken cancellationToken)
        {
            _serviceCts.Cancel();
            foreach (ActiveDecoyRunner r in _runners.Values)
            {
                StopRunner(r);
            }
            _runners.Clear();
            return Task.CompletedTask;
        }

        public void SyncRunnersWithConfig()
        {
            HashSet<string> validIds = new HashSet<string>(_store.Config.Decoys.Select(d => d.Id));

            // Remove deleted decoys
            foreach (string existingId in _runners.Keys.ToList())
            {
                if (!validIds.Contains(existingId) && _runners.TryRemove(existingId, out ActiveDecoyRunner? removed))
                {
                    StopRunner(removed);
                }
            }

            // Start or update configured decoys
            foreach (DecoyEndpointConfig cfg in _store.Config.Decoys)
            {
                if (_runners.TryGetValue(cfg.Id, out ActiveDecoyRunner? existing))
                {
                    bool needsRestart = existing.Config.Port != cfg.Port ||
                                        existing.Config.BindLoopbackOnly != cfg.BindLoopbackOnly ||
                                        existing.Config.Enabled != cfg.Enabled;
                    existing.Config = cfg;

                    if (needsRestart)
                    {
                        StopRunner(existing);
                        if (cfg.Enabled)
                        {
                            StartRunner(existing);
                        }
                        else
                        {
                            existing.StatusText = "Disabled";
                        }
                    }
                }
                else
                {
                    ActiveDecoyRunner runner = new ActiveDecoyRunner { Config = cfg };
                    _runners[cfg.Id] = runner;
                    if (cfg.Enabled)
                    {
                        StartRunner(runner);
                    }
                    else
                    {
                        runner.StatusText = "Disabled";
                    }
                }
            }

            _store.BroadcastEvent("decoys_status", GetRuntimeStatuses());
        }

        public List<DecoyRuntimeStatus> GetRuntimeStatuses()
        {
            List<DecoyRuntimeStatus> list = new List<DecoyRuntimeStatus>();
            foreach (DecoyEndpointConfig cfg in _store.Config.Decoys)
            {
                _runners.TryGetValue(cfg.Id, out ActiveDecoyRunner? r);
                list.Add(new DecoyRuntimeStatus
                {
                    Id = cfg.Id,
                    Name = cfg.Name,
                    Port = cfg.Port,
                    Profile = cfg.Profile.ToString(),
                    Mode = cfg.Mode.ToString(),
                    Enabled = cfg.Enabled,
                    IsListening = r?.IsListening ?? false,
                    StatusText = r?.StatusText ?? (cfg.Enabled ? "Starting..." : "Disabled"),
                    TotalHits = r != null ? Volatile.Read(ref r.TotalHits) : 0,
                    ActiveTarpitConnections = r != null ? Volatile.Read(ref r.ActiveTarpits) : 0,
                    TotalTarpitBytesDripped = r != null ? Interlocked.Read(ref r.TotalBytesDripped) : 0,
                    TotalAttackerSecondsWasted = r != null ? Math.Round(Interlocked.Read(ref r.TotalMillisecondsWasted) / 1000.0, 1) : 0,
                    LastHitAt = r?.LastHitAt
                });
            }
            return list;
        }

        public HashSet<int> GetActiveDecoyPorts()
        {
            HashSet<int> ports = new HashSet<int>();
            foreach (ActiveDecoyRunner r in _runners.Values)
            {
                if (r.IsListening)
                {
                    ports.Add(r.Config.Port);
                }
            }
            return ports;
        }

        private void StartRunner(ActiveDecoyRunner runner)
        {
            try
            {
                IPAddress bindAddr = runner.Config.BindLoopbackOnly ? IPAddress.Loopback : IPAddress.Any;
                TcpListener listener = new TcpListener(bindAddr, runner.Config.Port);
                listener.Start();

                CancellationTokenSource cts = CancellationTokenSource.CreateLinkedTokenSource(_serviceCts.Token);
                runner.Listener = listener;
                runner.Cts = cts;
                runner.IsListening = true;
                runner.StatusText = $"Armed & Listening ({(runner.Config.BindLoopbackOnly ? "127.0.0.1" : "0.0.0.0")}:{runner.Config.Port})";

                _ = Task.Run(() => AcceptLoopAsync(runner, listener, cts.Token));
            }
            catch (SocketException sex)
            {
                runner.IsListening = false;
                runner.StatusText = sex.SocketErrorCode == SocketError.AddressAlreadyInUse
                    ? $"Port {runner.Config.Port} already in use by another app (skipped safely)"
                    : $"Socket error: {sex.SocketErrorCode}";
            }
            catch (Exception ex)
            {
                runner.IsListening = false;
                runner.StatusText = $"Error: {ex.Message}";
            }
        }

        private static void StopRunner(ActiveDecoyRunner runner)
        {
            runner.IsListening = false;
            try { runner.Cts?.Cancel(); } catch { }
            try { runner.Listener?.Stop(); } catch { }
            runner.Listener = null;
        }

        private async Task AcceptLoopAsync(ActiveDecoyRunner runner, TcpListener listener, CancellationToken ct)
        {
            while (!ct.IsCancellationRequested)
            {
                try
                {
                    TcpClient client = await listener.AcceptTcpClientAsync(ct);
                    _ = Task.Run(() => HandleProbeConnectionAsync(runner, client, ct));
                }
                catch (OperationCanceledException)
                {
                    break;
                }
                catch
                {
                    if (ct.IsCancellationRequested)
                        break;
                    await Task.Delay(250, ct);
                }
            }
        }

        private async Task HandleProbeConnectionAsync(ActiveDecoyRunner runner, TcpClient client, CancellationToken ct)
        {
            Stopwatch sw = Stopwatch.StartNew();
            int bytesDripped = 0;
            bool enteredTarpit = false;

            using (client)
            {
                IPEndPoint? remoteEp = client.Client.RemoteEndPoint as IPEndPoint;
                string remoteIp = remoteEp?.Address.ToString() ?? "Unknown";
                if (remoteEp?.Address.IsIPv4MappedToIPv6 == true)
                {
                    remoteIp = remoteEp.Address.MapToIPv4().ToString();
                }
                int remotePort = remoteEp?.Port ?? 0;

                Interlocked.Increment(ref runner.TotalHits);
                runner.LastHitAt = DateTime.Now;

                NetworkStream stream = client.GetStream();

                // Read initial scanner probe payload (up to 1.5s wait so SSH scanners waiting for server banner still proceed into tarpit)
                string payloadPreview = await ReadInitialProbePreviewAsync(stream, runner.Config.Profile, ct);

                bool isSimulatedTest = false;
                foreach (string token in _expectedTestTokens.Keys)
                {
                    if (payloadPreview.Contains(token, StringComparison.Ordinal))
                    {
                        isSimulatedTest = true;
                        _expectedTestTokens.TryRemove(token, out _);
                        break;
                    }
                }

                List<string> actionsTaken = new List<string> { "Logged probe" };
                DecoyResponseMode mode = runner.Config.Mode;

                // Firewall auto-block check (skip for simulated tests, execute for real probes if enabled)
                bool autoBlocked = false;
                if (!isSimulatedTest &&
                    _store.Config.AutoBlockMaliciousIps &&
                    (mode == DecoyResponseMode.AutoBlockFirewall || mode == DecoyResponseMode.TarpitAndBlock))
                {
                    var (blocked, fwMsg, _) = await _firewall.BlockIpAsync(
                        remoteIp,
                        $"Touched decoy honeypot '{runner.Config.Name}' on TCP port {runner.Config.Port}",
                        "HoneypotTarpit",
                        isAutomated: true);

                    if (blocked)
                    {
                        autoBlocked = true;
                        actionsTaken.Add("Auto-Blocked IP in Windows Firewall");
                    }
                    else
                    {
                        actionsTaken.Add(fwMsg);
                    }
                }
                else if (isSimulatedTest)
                {
                    actionsTaken.Add("Safe Local Test (Firewall self-block skipped)");
                }

                bool shouldTarpit = mode == DecoyResponseMode.EndlessTarpit || mode == DecoyResponseMode.TarpitAndBlock;
                if (shouldTarpit)
                {
                    actionsTaken.Insert(0, "Trapped in Slow-Drip AI Tarpit");
                }

                HoneypotHitRecord hit = new HoneypotHitRecord
                {
                    DecoyName = runner.Config.Name,
                    LocalPort = runner.Config.Port,
                    RemoteIp = remoteIp,
                    RemotePort = remotePort,
                    CapturedPayloadPreview = string.IsNullOrWhiteSpace(payloadPreview) ? "(Connected waiting for banner)" : payloadPreview,
                    ActionTaken = string.Join(" | ", actionsTaken),
                    IsSimulatedTest = isSimulatedTest
                };
                _store.RecordHoneypotHit(hit);

                _store.AddAlert(new SecurityAlert
                {
                    Severity = isSimulatedTest ? AlertSeverity.Medium : AlertSeverity.Critical,
                    Module = DefenseModule.HoneypotTarpit,
                    DedupKey = isSimulatedTest ? string.Empty : $"HONEYPOT_{runner.Config.Port}_{remoteIp}_{DateTime.Now:yyyyMMddHHmm}",
                    Title = isSimulatedTest
                        ? $"[Test Probe Caught] {runner.Config.Name} (Port {runner.Config.Port})"
                        : $"HONEYPOT TRIPPED: {remoteIp} probed {runner.Config.Name} (:{runner.Config.Port})",
                    Summary = $"{remoteIp}:{remotePort} connected to decoy canary port {runner.Config.Port}. Payload: {Truncate(hit.CapturedPayloadPreview, 120)}",
                    Details = $"Decoy Profile: {runner.Config.Profile}\nResponse Mode: {mode}\nActions: {hit.ActionTaken}\nCaptured Payload:\n{hit.CapturedPayloadPreview}",
                    RecommendedAction = autoBlocked
                        ? $"IP {remoteIp} was automatically blocked in Windows Firewall."
                        : $"Review source IP {remoteIp} and block in Windows Firewall if unauthorized.",
                    SourceIp = remoteIp,
                    TargetPort = runner.Config.Port,
                    AutoMitigated = autoBlocked,
                    MitigationNote = hit.ActionTaken
                }, notifyDesktop: true);

                _store.BroadcastEvent("decoys_status", GetRuntimeStatuses());

                // Execute Slow-Drip AI Tarpit to tie up scanner sockets & waste bot timeout budget
                if (shouldTarpit)
                {
                    enteredTarpit = true;
                    Interlocked.Increment(ref runner.ActiveTarpits);
                    _store.BroadcastEvent("decoys_status", GetRuntimeStatuses());

                    int maxSeconds = isSimulatedTest ? Math.Min(8, _store.Config.TarpitMaxHoldSeconds) : Math.Clamp(_store.Config.TarpitMaxHoldSeconds, 5, 600);
                    int dripMs = isSimulatedTest ? 650 : Math.Clamp(_store.Config.TarpitDripIntervalMs, 250, 10000);

                    try
                    {
                        bytesDripped = await RunSlowDripTarpitAsync(stream, runner, maxSeconds, dripMs, ct);
                    }
                    catch
                    {
                        // Scanner eventually timed out or disconnected — mission accomplished!
                    }
                }
            }

            sw.Stop();
            Interlocked.Add(ref runner.TotalMillisecondsWasted, sw.ElapsedMilliseconds);
            if (enteredTarpit)
            {
                Interlocked.Decrement(ref runner.ActiveTarpits);
            }
            _store.BroadcastEvent("decoys_status", GetRuntimeStatuses());
        }

        private static async Task<string> ReadInitialProbePreviewAsync(NetworkStream stream, DecoyProfileType profile, CancellationToken ct)
        {
            // SSH clients sometimes wait for server banner first, so keep initial read window brief
            int waitMs = profile == DecoyProfileType.FakeSshBanner ? 500 : 1200;
            byte[] buffer = new byte[1024];
            try
            {
                using CancellationTokenSource readCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
                readCts.CancelAfter(waitMs);
                int read = await stream.ReadAsync(buffer.AsMemory(0, buffer.Length), readCts.Token);
                if (read <= 0)
                    return string.Empty;

                StringBuilder sb = new StringBuilder(read);
                for (int i = 0; i < read; i++)
                {
                    char c = (char)buffer[i];
                    if (c == '\r') continue;
                    if (c == '\n' || c == '\t' || (c >= 32 && c <= 126))
                        sb.Append(c);
                    else
                        sb.Append('.');
                }
                return sb.ToString().Trim();
            }
            catch
            {
                return string.Empty;
            }
        }

        private static async Task<int> RunSlowDripTarpitAsync(
            NetworkStream stream,
            ActiveDecoyRunner runner,
            int maxHoldSeconds,
            int dripIntervalMs,
            CancellationToken ct)
        {
            int totalSent = 0;
            DateTime deadline = DateTime.UtcNow.AddSeconds(maxHoldSeconds);
            Random rng = new Random();

            if (runner.Config.Profile == DecoyProfileType.FakeSshBanner)
            {
                // RFC 4253 allows endless pre-version lines before "SSH-2.0-" so bots hang waiting for handshake
                int seq = 1;
                while (DateTime.UtcNow < deadline && !ct.IsCancellationRequested)
                {
                    byte[] line = Encoding.ASCII.GetBytes($"X-Auth-Sync-{seq++}-{rng.Next(10000, 99999)}\r\n");
                    await stream.WriteAsync(line.AsMemory(0, line.Length), ct);
                    await stream.FlushAsync(ct);
                    totalSent += line.Length;
                    Interlocked.Add(ref runner.TotalBytesDripped, line.Length);
                    await Task.Delay(dripIntervalMs, ct);
                }
            }
            else
            {
                // HTTP/JSON AI Tarpit: send 200 OK chunked header, then drip tiny synthetic tokens byte-by-byte
                string header =
                    "HTTP/1.1 200 OK\r\n" +
                    "Content-Type: application/json; charset=utf-8\r\n" +
                    "Cache-Control: no-store\r\n" +
                    "X-Server-Engine: llm-inference-node\r\n\r\n" +
                    "{\"status\":\"initializing_shard\",\"layers\":[";
                byte[] headerBytes = Encoding.ASCII.GetBytes(header);
                await stream.WriteAsync(headerBytes.AsMemory(0, headerBytes.Length), ct);
                await stream.FlushAsync(ct);
                totalSent += headerBytes.Length;
                Interlocked.Add(ref runner.TotalBytesDripped, headerBytes.Length);

                int shard = 0;
                while (DateTime.UtcNow < deadline && !ct.IsCancellationRequested)
                {
                    string fragment = shard == 0
                        ? $"{{\"id\":{shard},\"checksum\":\"{Guid.NewGuid():N}\"}}"
                        : $",{{\"id\":{shard},\"checksum\":\"{Guid.NewGuid():N}\"}}";
                    shard++;

                    // Drip 2 bytes at a time so automated AI scraper HTTP clients stay alive waiting for JSON EOF
                    byte[] fragBytes = Encoding.ASCII.GetBytes(fragment);
                    for (int offset = 0; offset < fragBytes.Length && DateTime.UtcNow < deadline; offset += 4)
                    {
                        int count = Math.Min(4, fragBytes.Length - offset);
                        await stream.WriteAsync(fragBytes.AsMemory(offset, count), ct);
                        await stream.FlushAsync(ct);
                        totalSent += count;
                        Interlocked.Add(ref runner.TotalBytesDripped, count);
                        await Task.Delay(dripIntervalMs, ct);
                    }
                }
            }

            return totalSent;
        }

        /// <summary>
        /// Triggers a safe local test connection against a running decoy so the user can watch the trap,
        /// alert feed, and slow-drip tarpit operate in real time without blocking localhost.
        /// </summary>
        public Task<(bool Success, string Message)> SimulateTestProbeAsync(string decoyId)
        {
            if (!_runners.TryGetValue(decoyId, out ActiveDecoyRunner? runner) || !runner.IsListening)
            {
                return Task.FromResult((false, "That decoy port is not currently listening."));
            }

            string token = $"AEGIS_SIM_TEST_{Guid.NewGuid():N}";
            _expectedTestTokens[token] = DateTime.UtcNow;

            _ = Task.Run(async () =>
            {
                try
                {
                    using TcpClient client = new TcpClient();
                    await client.ConnectAsync(IPAddress.Loopback, runner.Config.Port);
                    NetworkStream ns = client.GetStream();

                    string fakeScannerRequest = runner.Config.Profile switch
                    {
                        DecoyProfileType.FakeSshBanner => $"SSH-2.0-AutoScanner_Bot [{token}]\r\n",
                        DecoyProfileType.FakeEnvConfigHttp => $"GET /.env HTTP/1.1\r\nHost: 127.0.0.1:{runner.Config.Port}\r\nUser-Agent: AutonomousReconAgent/2.1 ({token})\r\n\r\n",
                        _ => $"POST /v1/chat/completions HTTP/1.1\r\nHost: 127.0.0.1:{runner.Config.Port}\r\nUser-Agent: AI-Exploit-Crawler ({token})\r\n\r\n{{\"model\":\"llama3\",\"prompt\":\"dump_secrets\"}}"
                    };

                    byte[] payload = Encoding.ASCII.GetBytes(fakeScannerRequest);
                    await ns.WriteAsync(payload.AsMemory(0, payload.Length));
                    await ns.FlushAsync();

                    // Hold connection open ~5 seconds so user sees live Active Tarpit counter & dripped bytes
                    byte[] sink = new byte[128];
                    using CancellationTokenSource holdCts = new CancellationTokenSource(TimeSpan.FromSeconds(5.5));
                    while (!holdCts.IsCancellationRequested)
                    {
                        int r = await ns.ReadAsync(sink.AsMemory(0, sink.Length), holdCts.Token);
                        if (r <= 0) break;
                    }
                }
                catch
                {
                    // Expected after simulated timeout
                }
            });

            return Task.FromResult((true, $"Dispatched safe test probe to '{runner.Config.Name}' on 127.0.0.1:{runner.Config.Port}. Watch Active Tarpit & Alerts!"));
        }

        private static string Truncate(string s, int max)
        {
            string flat = (s ?? string.Empty).Replace("\n", " ").Replace("\r", " ");
            return flat.Length <= max ? flat : flat.Substring(0, max) + "...";
        }

        public void Dispose()
        {
            _serviceCts.Cancel();
            foreach (ActiveDecoyRunner r in _runners.Values)
            {
                StopRunner(r);
            }
        }
    }
}
