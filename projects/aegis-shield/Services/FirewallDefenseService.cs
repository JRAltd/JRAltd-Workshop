using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Security.Principal;
using System.Threading.Tasks;
using AegisShield.Models;

namespace AegisShield.Services
{
    public class FirewallDefenseService
    {
        public const string RulePrefix = "AegisShield_";
        private readonly SecurityStateStore _store;

        public FirewallDefenseService(SecurityStateStore store)
        {
            _store = store;
        }

        public static bool IsRunningAsAdministrator()
        {
            try
            {
                using WindowsIdentity identity = WindowsIdentity.GetCurrent();
                WindowsPrincipal principal = new WindowsPrincipal(identity);
                return principal.IsInRole(WindowsBuiltInRole.Administrator);
            }
            catch
            {
                return false;
            }
        }

        public HashSet<string> GetProtectedInfrastructureIps()
        {
            HashSet<string> protectedIps = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
            {
                "127.0.0.1",
                "::1",
                "0.0.0.0",
                "::"
            };

            foreach (string wl in _store.Config.WhitelistedIps)
            {
                if (!string.IsNullOrWhiteSpace(wl))
                {
                    protectedIps.Add(wl.Trim());
                }
            }

            try
            {
                foreach (NetworkInterface nic in NetworkInterface.GetAllNetworkInterfaces())
                {
                    IPInterfaceProperties props = nic.GetIPProperties();
                    foreach (UnicastIPAddressInformation uni in props.UnicastAddresses)
                    {
                        protectedIps.Add(uni.Address.ToString().Split('%')[0]);
                    }
                    foreach (GatewayIPAddressInformation gw in props.GatewayAddresses)
                    {
                        protectedIps.Add(gw.Address.ToString().Split('%')[0]);
                    }
                    foreach (IPAddress dns in props.DnsAddresses)
                    {
                        protectedIps.Add(dns.ToString().Split('%')[0]);
                    }
                }
            }
            catch
            {
                // Ignore NIC enumeration errors
            }

            return protectedIps;
        }

        public static bool IsPrivateOrLocalAddress(IPAddress ip)
        {
            if (IPAddress.IsLoopback(ip))
                return true;

            if (ip.IsIPv4MappedToIPv6)
                ip = ip.MapToIPv4();

            if (ip.AddressFamily == AddressFamily.InterNetwork)
            {
                byte[] b = ip.GetAddressBytes();
                // 10.0.0.0/8
                if (b[0] == 10) return true;
                // 172.16.0.0/12
                if (b[0] == 172 && b[1] >= 16 && b[1] <= 31) return true;
                // 192.168.0.0/16
                if (b[0] == 192 && b[1] == 168) return true;
                // 169.254.0.0/16 link-local
                if (b[0] == 169 && b[1] == 254) return true;
                // 127.0.0.0/8
                if (b[0] == 127) return true;
                // Multicast / broadcast
                if (b[0] >= 224) return true;
            }
            else if (ip.AddressFamily == AddressFamily.InterNetworkV6)
            {
                if (ip.IsIPv6LinkLocal || ip.IsIPv6SiteLocal || ip.IsIPv6Multicast)
                    return true;
                byte[] b = ip.GetAddressBytes();
                // fc00::/7 Unique Local Address
                if ((b[0] & 0xFE) == 0xFC)
                    return true;
            }

            return false;
        }

        public async Task<(bool Success, string Message, FirewallRuleRecord? Record)> BlockIpAsync(
            string rawIp,
            string reason,
            string triggeredByModule,
            bool isAutomated = false)
        {
            string cleanedIp = (rawIp ?? string.Empty).Trim().Split('%')[0];
            if (!IPAddress.TryParse(cleanedIp, out IPAddress? parsed))
            {
                return (false, $"Invalid IP address '{rawIp}'.", null);
            }

            if (parsed.IsIPv4MappedToIPv6)
            {
                parsed = parsed.MapToIPv4();
                cleanedIp = parsed.ToString();
            }

            HashSet<string> protectedIps = GetProtectedInfrastructureIps();
            if (protectedIps.Contains(cleanedIp) || IPAddress.IsLoopback(parsed))
            {
                return (false, $"Safety Guard: Refused to block protected local/gateway/DNS/whitelisted IP {cleanedIp}.", null);
            }

            if (isAutomated && _store.Config.NeverAutoBlockLanIps && IsPrivateOrLocalAddress(parsed))
            {
                return (false, $"LAN Safety Guard: {cleanedIp} is a private LAN IP (auto-blocking LAN devices is disabled in policy; manual block remains available).", null);
            }

            FirewallRuleRecord? existing = _store.Config.ActiveFirewallRules.FirstOrDefault(
                r => r.RuleType == "IP_BLOCK" && string.Equals(r.TargetIpOrPort, cleanedIp, StringComparison.OrdinalIgnoreCase));
            if (existing != null)
            {
                return (true, $"IP {cleanedIp} is already blocked by rule {existing.RuleBaseName}.", existing);
            }

            if (!IsRunningAsAdministrator())
            {
                return (false, $"Administrator privileges required to add Windows Firewall block for {cleanedIp}. Relaunch AegisShield as Admin.", null);
            }

            string safeTag = cleanedIp.Replace(".", "_").Replace(":", "_");
            string baseName = $"{RulePrefix}BlockIP_{safeTag}";

            var (okIn, outIn) = await RunNetshAsync(
                $"advfirewall firewall add rule name=\"{baseName}_IN\" dir=in action=block remoteip={cleanedIp} profile=any description=\"AegisShield block: {SanitizeArg(reason)}\"");
            var (okOut, outOut) = await RunNetshAsync(
                $"advfirewall firewall add rule name=\"{baseName}_OUT\" dir=out action=block remoteip={cleanedIp} profile=any description=\"AegisShield block: {SanitizeArg(reason)}\"");

            if (!okIn && !okOut)
            {
                return (false, $"Windows Firewall netsh failed: {outIn} {outOut}".Trim(), null);
            }

            FirewallRuleRecord rec = new FirewallRuleRecord
            {
                RuleBaseName = baseName,
                TargetIpOrPort = cleanedIp,
                RuleType = "IP_BLOCK",
                Reason = reason,
                TriggeredByModule = triggeredByModule,
                CreatedAt = DateTime.Now
            };

            _store.Config.ActiveFirewallRules.Insert(0, rec);
            _store.SaveConfig();
            _store.BroadcastEvent("firewall_updated", _store.Config.ActiveFirewallRules);

            return (true, $"Blocked inbound & outbound traffic for {cleanedIp} in Windows Firewall.", rec);
        }

        public async Task<(bool Success, string Message, FirewallRuleRecord? Record)> LockdownPortToLocalhostAsync(int port, string serviceName)
        {
            if (port <= 0 || port > 65535)
            {
                return (false, "Invalid TCP port.", null);
            }

            if (port == _store.Config.DashboardPort || port == _store.Config.AiPolicy.ProxyPort)
            {
                return (false, $"Port {port} belongs to AegisShield itself and is already bound exclusively to 127.0.0.1.", null);
            }

            if (!IsRunningAsAdministrator())
            {
                return (false, "Administrator privileges required to modify Windows Firewall rules.", null);
            }

            string baseName = $"{RulePrefix}LockPort_{port}";
            FirewallRuleRecord? existing = _store.Config.ActiveFirewallRules.FirstOrDefault(
                r => string.Equals(r.RuleBaseName, baseName, StringComparison.OrdinalIgnoreCase));
            if (existing != null)
            {
                return (true, $"Port {port} is already locked to localhost.", existing);
            }

            // Block non-loopback IPv4 ranges inbound to this TCP port while keeping 127.0.0.0/8 unrestricted
            string nonLoopbackRanges = "0.0.0.0-126.255.255.255,128.0.0.0-255.255.255.255";
            var (ok, output) = await RunNetshAsync(
                $"advfirewall firewall add rule name=\"{baseName}_IN\" dir=in action=block protocol=TCP localport={port} remoteip={nonLoopbackRanges} profile=any description=\"AegisShield localhost lockdown for {SanitizeArg(serviceName)}\"");

            if (!ok)
            {
                return (false, $"Failed to lock port {port}: {output}", null);
            }

            FirewallRuleRecord rec = new FirewallRuleRecord
            {
                RuleBaseName = baseName,
                TargetIpOrPort = $"TCP:{port}",
                RuleType = "PORT_LOCKDOWN",
                Reason = $"Restricted {serviceName} (0.0.0.0:{port}) to localhost-only access",
                TriggeredByModule = "NetworkWatchdog",
                CreatedAt = DateTime.Now
            };

            _store.Config.ActiveFirewallRules.Insert(0, rec);
            _store.SaveConfig();
            _store.BroadcastEvent("firewall_updated", _store.Config.ActiveFirewallRules);

            return (true, $"Locked TCP port {port} ({serviceName}) to localhost (127.0.0.1) in Windows Firewall.", rec);
        }

        public async Task<(bool Success, string Message)> RemoveRuleAsync(string ruleIdOrBaseName)
        {
            FirewallRuleRecord? rec = _store.Config.ActiveFirewallRules.FirstOrDefault(
                r => r.Id == ruleIdOrBaseName || string.Equals(r.RuleBaseName, ruleIdOrBaseName, StringComparison.OrdinalIgnoreCase));

            string baseName = rec?.RuleBaseName ?? ruleIdOrBaseName;

            if (!IsRunningAsAdministrator())
            {
                return (false, "Administrator privileges required to remove Windows Firewall rules.");
            }

            await RunNetshAsync($"advfirewall firewall delete rule name=\"{baseName}_IN\"");
            await RunNetshAsync($"advfirewall firewall delete rule name=\"{baseName}_OUT\"");
            await RunNetshAsync($"advfirewall firewall delete rule name=\"{baseName}\"");

            if (rec != null)
            {
                _store.Config.ActiveFirewallRules.Remove(rec);
                _store.SaveConfig();
                _store.BroadcastEvent("firewall_updated", _store.Config.ActiveFirewallRules);
            }

            return (true, $"Removed firewall rule {baseName}.");
        }

        public async Task<(bool Success, string Message, int RemovedCount)> EmergencyClearAllRulesAsync()
        {
            if (!IsRunningAsAdministrator())
            {
                return (false, "Administrator privileges required to purge Windows Firewall rules.", 0);
            }

            int removed = 0;
            List<FirewallRuleRecord> snapshot = _store.Config.ActiveFirewallRules.ToList();
            foreach (FirewallRuleRecord r in snapshot)
            {
                await RunNetshAsync($"advfirewall firewall delete rule name=\"{r.RuleBaseName}_IN\"");
                await RunNetshAsync($"advfirewall firewall delete rule name=\"{r.RuleBaseName}_OUT\"");
                await RunNetshAsync($"advfirewall firewall delete rule name=\"{r.RuleBaseName}\"");
                removed++;
            }

            _store.Config.ActiveFirewallRules.Clear();
            _store.SaveConfig();
            _store.BroadcastEvent("firewall_updated", _store.Config.ActiveFirewallRules);

            return (true, $"Cleared {removed} AegisShield firewall rule set(s).", removed);
        }

        private static string SanitizeArg(string text)
        {
            if (string.IsNullOrWhiteSpace(text))
                return "Security block";
            return text.Replace("\"", "'").Replace("\r", " ").Replace("\n", " ");
        }

        private static async Task<(bool Success, string Output)> RunNetshAsync(string arguments)
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo
                {
                    FileName = "netsh",
                    Arguments = arguments,
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true
                };

                using Process? proc = Process.Start(psi);
                if (proc == null)
                    return (false, "Failed to start netsh.");

                string stdout = await proc.StandardOutput.ReadToEndAsync();
                string stderr = await proc.StandardError.ReadToEndAsync();
                await proc.WaitForExitAsync();

                return (proc.ExitCode == 0, $"{stdout} {stderr}".Trim());
            }
            catch (Exception ex)
            {
                return (false, ex.Message);
            }
        }
    }
}
