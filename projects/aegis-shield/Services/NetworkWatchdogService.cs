using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Extensions.Hosting;
using AegisShield.Models;

namespace AegisShield.Services
{
    public class NetworkWatchdogService : BackgroundService
    {
        private readonly SecurityStateStore _store;
        private readonly FirewallDefenseService _firewall;
        private readonly DecoyHoneypotTarpitService _honeypot;
        private readonly HttpClient _http;

        private readonly ConcurrentDictionary<string, string> _maliciousIps =
            new ConcurrentDictionary<string, string>(StringComparer.OrdinalIgnoreCase);

        private readonly ConcurrentDictionary<int, (string Name, DateTime CachedAt)> _pidCache =
            new ConcurrentDictionary<int, (string, DateTime)>();

        // Track periodic C2 beacon intervals per (Process|RemoteIp:Port)
        private readonly ConcurrentDictionary<string, List<DateTime>> _beaconHistory =
            new ConcurrentDictionary<string, List<DateTime>>(StringComparer.OrdinalIgnoreCase);

        // Track outbound unique destination fanout per process (detect infected agent/worm scanning)
        private readonly ConcurrentDictionary<string, (DateTime WindowStart, HashSet<string> UniqueTargets)> _processFanout =
            new ConcurrentDictionary<string, (DateTime, HashSet<string>)>(StringComparer.OrdinalIgnoreCase);

        private List<LiveConnectionInfo> _latestConnections = new List<LiveConnectionInfo>();
        private readonly object _connLock = new object();

        public int ExposedServiceCount { get; private set; }
        public int LoadedThreatIndicatorCount => _maliciousIps.Count;
        public DateTime? LastFeedRefresh { get; private set; }

        public static readonly IReadOnlyDictionary<int, (string Name, bool IsAiPort, string Risk)> MonitoredHighRiskPorts =
            new Dictionary<int, (string, bool, string)>
            {
                { 11434, ("Ollama LLM API", true, "Unauthenticated local LLM inference & model hijack endpoint") },
                { 1234,  ("LM Studio API", true, "OpenAI-compatible local model server") },
                { 8000,  ("vLLM / FastAPI AI Server", true, "Local AI inference or autonomous agent endpoint") },
                { 8188,  ("ComfyUI Server", true, "Generative AI workflow server (custom node RCE target)") },
                { 7860,  ("Gradio AI Web UI", true, "ML web UI frequently exposed without authentication") },
                { 8888,  ("Jupyter Notebook", true, "Interactive code execution server targeted by automated worms") },
                { 8265,  ("Ray Cluster Dashboard", true, "Distributed AI compute cluster (ShadowRay RCE target)") },
                { 6333,  ("Qdrant Vector DB", true, "AI embedding & RAG document database") },
                { 2375,  ("Docker Daemon (Unencrypted)", false, "CRITICAL: Full remote container takeover") },
                { 3389,  ("Windows RDP", false, "Primary automated ransomware & brute-force target") },
                { 445,   ("SMB File Sharing", false, "Lateral worm propagation vector") },
                { 22,    ("SSH Server", false, "Automated credential-stuffing botnet target") },
                { 5900,  ("VNC Remote Desktop", false, "Remote desktop access endpoint") },
                { 23,    ("Telnet", false, "Cleartext IoT/botnet target") }
            };

        private static readonly HashSet<string> ReverseTunnelBinaries = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "ngrok", "cloudflared", "frpc", "frps", "chisel", "bore", "socat", "ncat", "nc", "localtunnel"
        };

        private static readonly HashSet<string> KnownBrowsers = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "arc"
        };

        private static readonly (string Name, string Url)[] ThreatFeeds = new[]
        {
            ("Abuse.ch Feodo C2 Botnet", "https://feodotracker.abuse.ch/downloads/ipblocklist_recommended.txt"),
            ("Emerging Threats Compromised IPs", "https://rules.emergingthreats.net/blockrules/compromised-ips.txt")
        };

        public NetworkWatchdogService(
            SecurityStateStore store,
            FirewallDefenseService firewall,
            DecoyHoneypotTarpitService honeypot)
        {
            _store = store;
            _firewall = firewall;
            _honeypot = honeypot;
            _http = new HttpClient { Timeout = TimeSpan.FromSeconds(12) };
            _http.DefaultRequestHeaders.UserAgent.ParseAdd("AegisShield-LocalDefense/1.0");

            SeedBuiltInTestIndicators();
            LoadCachedThreatFeeds();
        }

        private void SeedBuiltInTestIndicators()
        {
            // RFC 5737 TEST-NET addresses for safe offline verification
            _maliciousIps["198.51.100.66"] = "Test Indicator: Simulated Autonomous AI C2 Node (TEST-NET-2)";
            _maliciousIps["203.0.113.99"] = "Test Indicator: Simulated ShadowRay Exploit Scanner (TEST-NET-3)";
        }

        private void LoadCachedThreatFeeds()
        {
            try
            {
                if (!File.Exists(_store.IntelCachePath))
                    return;

                foreach (string raw in File.ReadAllLines(_store.IntelCachePath))
                {
                    string line = raw.Trim();
                    if (string.IsNullOrEmpty(line) || line.StartsWith("#"))
                        continue;
                    string[] parts = line.Split('|', 2);
                    if (parts.Length == 2 && IPAddress.TryParse(parts[0], out _))
                    {
                        _maliciousIps[parts[0]] = parts[1];
                    }
                }
            }
            catch
            {
                // Ignore cache errors
            }
        }

        public async Task<(int Count, string Message)> RefreshThreatFeedsAsync()
        {
            int added = 0;
            List<string> cacheLines = new List<string>();

            foreach (var (feedName, url) in ThreatFeeds)
            {
                try
                {
                    string body = await _http.GetStringAsync(url);
                    foreach (string raw in body.Split('\n'))
                    {
                        string line = raw.Trim();
                        if (string.IsNullOrEmpty(line) || line.StartsWith("#") || line.StartsWith(";"))
                            continue;

                        string ipToken = line.Split(' ', '\t', ',')[0].Trim();
                        if (IPAddress.TryParse(ipToken, out _))
                        {
                            _maliciousIps[ipToken] = feedName;
                            cacheLines.Add($"{ipToken}|{feedName}");
                            added++;
                        }
                    }
                }
                catch
                {
                    // Offline or feed unreachable; keep existing cache
                }
            }

            if (cacheLines.Count > 0)
            {
                try
                {
                    await File.WriteAllLinesAsync(_store.IntelCachePath, cacheLines);
                }
                catch { }
            }

            LastFeedRefresh = DateTime.Now;
            return (_maliciousIps.Count, $"Loaded {_maliciousIps.Count:N0} threat intelligence IP indicators.");
        }

        public bool TryLookupMaliciousIp(string ip, out string feedSource)
        {
            return _maliciousIps.TryGetValue(ip ?? string.Empty, out feedSource!);
        }

        public List<LiveConnectionInfo> GetLatestConnections()
        {
            lock (_connLock)
            {
                return _latestConnections.ToList();
            }
        }

        protected override async Task ExecuteAsync(CancellationToken stoppingToken)
        {
            // Kick off initial threat-feed refresh without delaying startup
            _ = Task.Run(async () =>
            {
                await RefreshThreatFeedsAsync();
            }, stoppingToken);

            DateTime nextFeedRefresh = DateTime.UtcNow.AddHours(6);

            while (!stoppingToken.IsCancellationRequested)
            {
                try
                {
                    await PollConnectionsOnceAsync();

                    if (DateTime.UtcNow >= nextFeedRefresh)
                    {
                        nextFeedRefresh = DateTime.UtcNow.AddHours(6);
                        _ = Task.Run(RefreshThreatFeedsAsync, stoppingToken);
                    }
                }
                catch
                {
                    // Keep watchdog resilient
                }

                await Task.Delay(4000, stoppingToken);
            }
        }

        public async Task PollConnectionsOnceAsync()
        {
            List<RawTcpRow> rows = ReadIPv4TcpTable();
            HashSet<int> decoyPorts = _honeypot.GetActiveDecoyPorts();
            HashSet<string> lockedPorts = new HashSet<string>(
                _store.Config.ActiveFirewallRules
                    .Where(r => r.RuleType == "PORT_LOCKDOWN")
                    .Select(r => r.TargetIpOrPort),
                StringComparer.OrdinalIgnoreCase);
            HashSet<string> blockedIps = new HashSet<string>(
                _store.Config.ActiveFirewallRules
                    .Where(r => r.RuleType == "IP_BLOCK")
                    .Select(r => r.TargetIpOrPort),
                StringComparer.OrdinalIgnoreCase);

            List<LiveConnectionInfo> views = new List<LiveConnectionInfo>(rows.Count);
            int exposedCount = 0;
            DateTime now = DateTime.UtcNow;

            foreach (RawTcpRow row in rows)
            {
                string procName = GetProcessNameFast(row.OwningPid);
                string stateName = FormatTcpState(row.State);

                // 1. Listeners (State == 2)
                if (row.State == 2)
                {
                    bool isAegisCore = row.LocalPort == _store.Config.DashboardPort ||
                                       row.LocalPort == _store.Config.AiPolicy.ProxyPort;
                    bool isDecoy = decoyPorts.Contains(row.LocalPort);

                    string category = isDecoy ? "Aegis Decoy Trap" : (isAegisCore ? "Aegis Core" : "Listener");
                    string verdict = isDecoy ? "Armed Honeypot" : (row.LocalIp == "127.0.0.1" ? "Localhost Only" : "LAN/Wildcard Listener");
                    bool suspicious = false;
                    bool canLock = false;

                    if (!isDecoy && !isAegisCore && row.LocalIp == "0.0.0.0")
                    {
                        bool alreadyLocked = lockedPorts.Contains($"TCP:{row.LocalPort}");
                        if (MonitoredHighRiskPorts.TryGetValue(row.LocalPort, out var meta))
                        {
                            category = meta.IsAiPort ? "AI Service" : "Admin Surface";
                            if (alreadyLocked)
                            {
                                verdict = "Locked to Localhost (Firewall)";
                            }
                            else
                            {
                                suspicious = true;
                                canLock = true;
                                exposedCount++;
                                verdict = meta.IsAiPort ? "EXPOSED AI PORT (0.0.0.0)" : "EXPOSED ADMIN PORT (0.0.0.0)";

                                _store.AddAlert(new SecurityAlert
                                {
                                    Severity = (meta.IsAiPort || row.LocalPort == 2375) ? AlertSeverity.High : AlertSeverity.Medium,
                                    Module = DefenseModule.NetworkWatchdog,
                                    DedupKey = $"EXPOSED_PORT_{row.LocalPort}_{row.OwningPid}",
                                    Title = $"Exposed {(meta.IsAiPort ? "Local AI Service" : "Admin Port")}: {meta.Name} (:{row.LocalPort})",
                                    Summary = $"Process '{procName}' (PID {row.OwningPid}) is bound to 0.0.0.0:{row.LocalPort}, exposing {meta.Name} beyond localhost.",
                                    Details = $"Risk: {meta.Risk}\nProcess: {procName} (PID {row.OwningPid})\nBinding: 0.0.0.0:{row.LocalPort}",
                                    RecommendedAction = $"Click 'Lock Port {row.LocalPort} to Localhost' in Network Watchdog if external LAN access is not needed.",
                                    SourceIp = "0.0.0.0",
                                    TargetPort = row.LocalPort,
                                    ProcessId = row.OwningPid,
                                    ProcessName = procName
                                });
                            }
                        }
                    }

                    views.Add(new LiveConnectionInfo
                    {
                        Protocol = "TCP",
                        LocalAddress = row.LocalIp,
                        LocalPort = row.LocalPort,
                        RemoteAddress = "*",
                        RemotePort = 0,
                        State = stateName,
                        ProcessId = row.OwningPid,
                        ProcessName = procName,
                        Category = category,
                        RiskVerdict = verdict,
                        IsSuspicious = suspicious,
                        CanLockPort = canLock,
                        CanBlockRemoteIp = false
                    });
                    continue;
                }

                // 2. Active / Outbound / Inbound Connections
                bool isLoopback = row.RemoteIp.StartsWith("127.") || row.RemoteIp == "0.0.0.0";
                string connCategory = isLoopback ? "Loopback" : "Outbound/Active";
                string connVerdict = "Normal";
                bool connSuspicious = false;

                if (!isLoopback)
                {
                    // A. Reverse Tunnel Process Check
                    if (ReverseTunnelBinaries.Contains(procName))
                    {
                        connSuspicious = true;
                        connCategory = "Reverse Tunnel";
                        connVerdict = "Active Tunnel Binary";
                        _store.AddAlert(new SecurityAlert
                        {
                            Severity = AlertSeverity.High,
                            Module = DefenseModule.NetworkWatchdog,
                            DedupKey = $"TUNNEL_PROC_{procName}_{row.OwningPid}",
                            Title = $"Active Reverse-Tunnel Process Detected: {procName}",
                            Summary = $"'{procName}' (PID {row.OwningPid}) maintains an external tunnel to {row.RemoteIp}:{row.RemotePort}.",
                            Details = "Reverse-tunnel tools can expose local services or AI APIs straight to the public internet bypassing router NAT.",
                            RecommendedAction = "Verify you intentionally started this tunnel; otherwise terminate the process and block the remote endpoint.",
                            SourceIp = row.RemoteIp,
                            TargetPort = row.RemotePort,
                            ProcessId = row.OwningPid,
                            ProcessName = procName
                        });
                    }

                    // B. Threat Intelligence C2 / Malicious IP Match
                    if (_maliciousIps.TryGetValue(row.RemoteIp, out string? feedHit))
                    {
                        connSuspicious = true;
                        connCategory = "Threat Intel Hit";
                        connVerdict = $"MALICIOUS IP ({feedHit})";

                        bool autoBlocked = false;
                        if (_store.Config.AutoBlockMaliciousIps && !blockedIps.Contains(row.RemoteIp))
                        {
                            var (ok, _, _) = await _firewall.BlockIpAsync(
                                row.RemoteIp,
                                $"Matched threat intelligence feed ({feedHit}) from process {procName}",
                                "NetworkWatchdog",
                                isAutomated: true);
                            autoBlocked = ok;
                            if (ok) blockedIps.Add(row.RemoteIp);
                        }

                        _store.AddAlert(new SecurityAlert
                        {
                            Severity = AlertSeverity.Critical,
                            Module = DefenseModule.NetworkWatchdog,
                            DedupKey = $"THREAT_IP_{row.RemoteIp}",
                            Title = $"Known Malicious IP Connection: {row.RemoteIp} ({feedHit})",
                            Summary = $"Process '{procName}' (PID {row.OwningPid}) connected to known botnet/C2 IP {row.RemoteIp}:{row.RemotePort}.",
                            Details = $"Feed: {feedHit}\nProcess: {procName} (PID {row.OwningPid})\nEndpoint: {row.RemoteIp}:{row.RemotePort}",
                            RecommendedAction = autoBlocked
                                ? $"IP {row.RemoteIp} was automatically blocked in Windows Firewall. Inspect '{procName}' immediately."
                                : $"Block {row.RemoteIp} in Windows Firewall and inspect process '{procName}'.",
                            SourceIp = row.RemoteIp,
                            TargetPort = row.RemotePort,
                            ProcessId = row.OwningPid,
                            ProcessName = procName,
                            AutoMitigated = autoBlocked,
                            MitigationNote = autoBlocked ? "Auto-blocked in Windows Firewall" : string.Empty
                        });
                    }

                    // C. High-Fanout Outbound Scanning / Worm Behavior (non-browser opening 30+ unique remote IPs in 60s)
                    if (!KnownBrowsers.Contains(procName) && row.State == 5) // ESTABLISHED or SYN_SENT
                    {
                        CheckProcessOutboundFanout(procName, row.OwningPid, row.RemoteIp, now);
                        CheckPeriodicC2Beaconing(procName, row.OwningPid, row.RemoteIp, row.RemotePort, now);
                    }
                }

                views.Add(new LiveConnectionInfo
                {
                    Protocol = "TCP",
                    LocalAddress = row.LocalIp,
                    LocalPort = row.LocalPort,
                    RemoteAddress = row.RemoteIp,
                    RemotePort = row.RemotePort,
                    State = stateName,
                    ProcessId = row.OwningPid,
                    ProcessName = procName,
                    Category = connCategory,
                    RiskVerdict = connVerdict,
                    IsSuspicious = connSuspicious,
                    CanLockPort = false,
                    CanBlockRemoteIp = !isLoopback && !blockedIps.Contains(row.RemoteIp)
                });
            }

            ExposedServiceCount = exposedCount;

            List<LiveConnectionInfo> sorted = views
                .OrderByDescending(v => v.IsSuspicious)
                .ThenBy(v => v.State == "LISTEN" ? 0 : 1)
                .ThenBy(v => v.LocalPort)
                .ToList();

            lock (_connLock)
            {
                _latestConnections = sorted;
            }

            _store.BroadcastEvent("watchdog_summary", new
            {
                totalConnections = sorted.Count,
                exposedServices = exposedCount,
                suspiciousCount = sorted.Count(c => c.IsSuspicious),
                threatIntelCount = _maliciousIps.Count
            });
        }

        private void CheckProcessOutboundFanout(string procName, int pid, string remoteIp, DateTime nowUtc)
        {
            string key = $"{procName}|{pid}";
            var entry = _processFanout.AddOrUpdate(
                key,
                _ => (nowUtc, new HashSet<string>(StringComparer.OrdinalIgnoreCase) { remoteIp }),
                (_, existing) =>
                {
                    if ((nowUtc - existing.WindowStart).TotalSeconds > 60)
                    {
                        return (nowUtc, new HashSet<string>(StringComparer.OrdinalIgnoreCase) { remoteIp });
                    }
                    lock (existing.UniqueTargets)
                    {
                        existing.UniqueTargets.Add(remoteIp);
                    }
                    return existing;
                });

            int count;
            lock (entry.UniqueTargets)
            {
                count = entry.UniqueTargets.Count;
            }

            if (count >= 35)
            {
                _store.AddAlert(new SecurityAlert
                {
                    Severity = AlertSeverity.High,
                    Module = DefenseModule.NetworkWatchdog,
                    DedupKey = $"OUTBOUND_FANOUT_{procName}_{pid}",
                    Title = $"Outbound Connection Spike: '{procName}' contacted {count} unique IPs in <60s",
                    Summary = $"Non-browser process '{procName}' (PID {pid}) rapidly contacted {count} distinct external IP addresses.",
                    Details = "Rapid outbound multi-host fanout from a background binary or script can indicate automated scanning, P2P botnet activity, or mass exfiltration.",
                    RecommendedAction = $"Verify whether '{procName}' is a legitimate P2P/updater tool; otherwise isolate or terminate PID {pid}.",
                    ProcessId = pid,
                    ProcessName = procName
                });
            }
        }

        private void CheckPeriodicC2Beaconing(string procName, int pid, string remoteIp, int remotePort, DateTime nowUtc)
        {
            if (KnownBrowsers.Contains(procName) || string.Equals(procName, "svchost", StringComparison.OrdinalIgnoreCase))
                return;

            string key = $"{procName}|{remoteIp}:{remotePort}";
            List<DateTime> stamps = _beaconHistory.GetOrAdd(key, _ => new List<DateTime>());

            lock (stamps)
            {
                // Record new sample only if at least 10 seconds elapsed since last observation
                if (stamps.Count > 0 && (nowUtc - stamps[stamps.Count - 1]).TotalSeconds < 10)
                    return;

                stamps.Add(nowUtc);
                if (stamps.Count > 8)
                    stamps.RemoveAt(0);

                if (stamps.Count >= 6)
                {
                    List<double> deltas = new List<double>();
                    for (int i = 1; i < stamps.Count; i++)
                    {
                        deltas.Add((stamps[i] - stamps[i - 1]).TotalSeconds);
                    }

                    double avg = deltas.Average();
                    if (avg >= 12 && avg <= 300)
                    {
                        double variance = deltas.Select(d => (d - avg) * (d - avg)).Average();
                        double stdDev = Math.Sqrt(variance);
                        double coeffVar = stdDev / avg;

                        // Very low jitter (< 0.08) across 6+ intervals indicates robotic heartbeat polling
                        if (coeffVar < 0.06)
                        {
                            _store.AddAlert(new SecurityAlert
                            {
                                Severity = AlertSeverity.Medium,
                                Module = DefenseModule.NetworkWatchdog,
                                DedupKey = $"BEACON_{procName}_{remoteIp}_{remotePort}",
                                Title = $"Robotic Heartbeat / Beaconing Pattern: {procName} -> {remoteIp}:{remotePort}",
                                Summary = $"'{procName}' connects to {remoteIp}:{remotePort} on a strict ~{avg:F0}s cadence (jitter {coeffVar:P1}).",
                                Details = "Automated implants and C2 agents frequently poll external servers on fixed intervals.",
                                RecommendedAction = $"Confirm {remoteIp} belongs to a trusted service for '{procName}'.",
                                SourceIp = remoteIp,
                                TargetPort = remotePort,
                                ProcessId = pid,
                                ProcessName = procName
                            });
                        }
                    }
                }
            }
        }

        private string GetProcessNameFast(int pid)
        {
            if (pid == 0) return "Idle";
            if (pid == 4) return "System";

            DateTime now = DateTime.UtcNow;
            if (_pidCache.TryGetValue(pid, out var cached) && (now - cached.CachedAt).TotalSeconds < 30)
            {
                return cached.Name;
            }

            string resolved = $"PID-{pid}";
            try
            {
                using Process p = Process.GetProcessById(pid);
                resolved = p.ProcessName;
            }
            catch
            {
                // Process exited or access denied
            }

            _pidCache[pid] = (resolved, now);
            return resolved;
        }

        private static string FormatTcpState(uint state)
        {
            return state switch
            {
                1 => "CLOSED",
                2 => "LISTEN",
                3 => "SYN_SENT",
                4 => "SYN_RCVD",
                5 => "ESTABLISHED",
                6 => "FIN_WAIT1",
                7 => "FIN_WAIT2",
                8 => "CLOSE_WAIT",
                9 => "CLOSING",
                10 => "LAST_ACK",
                11 => "TIME_WAIT",
                12 => "DELETE_TCB",
                _ => $"STATE_{state}"
            };
        }

        private struct RawTcpRow
        {
            public uint State;
            public string LocalIp;
            public int LocalPort;
            public string RemoteIp;
            public int RemotePort;
            public int OwningPid;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct MibTcpRowOwnerPid
        {
            public uint state;
            public uint localAddr;
            [MarshalAs(UnmanagedType.ByValArray, SizeConst = 4)]
            public byte[] localPort;
            public uint remoteAddr;
            [MarshalAs(UnmanagedType.ByValArray, SizeConst = 4)]
            public byte[] remotePort;
            public uint owningPid;
        }

        [DllImport("iphlpapi.dll", SetLastError = true)]
        private static extern uint GetExtendedTcpTable(
            IntPtr pTcpTable,
            ref int dwOutBufLen,
            bool sort,
            int ipVersion,
            int tblClass,
            uint reserved = 0);

        private static List<RawTcpRow> ReadIPv4TcpTable()
        {
            List<RawTcpRow> list = new List<RawTcpRow>();
            int bufferSize = 0;
            const int AF_INET = 2;
            const int TCP_TABLE_OWNER_PID_ALL = 5;

            uint ret = GetExtendedTcpTable(IntPtr.Zero, ref bufferSize, true, AF_INET, TCP_TABLE_OWNER_PID_ALL);
            if (bufferSize <= 0)
                return list;

            IntPtr buffer = Marshal.AllocHGlobal(bufferSize);
            try
            {
                ret = GetExtendedTcpTable(buffer, ref bufferSize, true, AF_INET, TCP_TABLE_OWNER_PID_ALL);
                if (ret != 0)
                    return list;

                int rowCount = Marshal.ReadInt32(buffer);
                IntPtr rowPtr = IntPtr.Add(buffer, sizeof(int));
                int rowSize = Marshal.SizeOf<MibTcpRowOwnerPid>();

                for (int i = 0; i < rowCount; i++)
                {
                    MibTcpRowOwnerPid row = Marshal.PtrToStructure<MibTcpRowOwnerPid>(rowPtr);
                    int lPort = (row.localPort[0] << 8) + row.localPort[1];
                    int rPort = row.state == 2 ? 0 : (row.remotePort[0] << 8) + row.remotePort[1];

                    list.Add(new RawTcpRow
                    {
                        State = row.state,
                        LocalIp = new IPAddress(row.localAddr).ToString(),
                        LocalPort = lPort,
                        RemoteIp = new IPAddress(row.remoteAddr).ToString(),
                        RemotePort = rPort,
                        OwningPid = (int)row.owningPid
                    });

                    rowPtr = IntPtr.Add(rowPtr, rowSize);
                }
            }
            finally
            {
                Marshal.FreeHGlobal(buffer);
            }

            return list;
        }
    }
}
