using System;
using System.Collections.Generic;

namespace AegisShield.Models
{
    public enum AlertSeverity
    {
        Info,
        Low,
        Medium,
        High,
        Critical
    }

    public enum DefenseModule
    {
        NetworkWatchdog,
        HoneypotTarpit,
        Firewall,
        PhishingScanner,
        AiFirewall
    }

    public enum DecoyProfileType
    {
        FakeOllamaApi,
        FakeOpenAiServer,
        FakeSshBanner,
        FakeEnvConfigHttp
    }

    public enum DecoyResponseMode
    {
        AlertOnly,
        EndlessTarpit,
        AutoBlockFirewall,
        TarpitAndBlock
    }

    public class SecurityAlert
    {
        public string Id { get; set; } = Guid.NewGuid().ToString("N");
        public DateTime Timestamp { get; set; } = DateTime.Now;
        public AlertSeverity Severity { get; set; } = AlertSeverity.Medium;
        public DefenseModule Module { get; set; } = DefenseModule.NetworkWatchdog;
        public string DedupKey { get; set; } = string.Empty;
        public string Title { get; set; } = string.Empty;
        public string Summary { get; set; } = string.Empty;
        public string Details { get; set; } = string.Empty;
        public string RecommendedAction { get; set; } = string.Empty;
        public string SourceIp { get; set; } = string.Empty;
        public int TargetPort { get; set; }
        public int ProcessId { get; set; }
        public string ProcessName { get; set; } = string.Empty;
        public bool AutoMitigated { get; set; }
        public string MitigationNote { get; set; } = string.Empty;
        public bool Acknowledged { get; set; }
    }

    public class DecoyEndpointConfig
    {
        public string Id { get; set; } = Guid.NewGuid().ToString("N");
        public string Name { get; set; } = string.Empty;
        public int Port { get; set; }
        public DecoyProfileType Profile { get; set; } = DecoyProfileType.FakeOllamaApi;
        public DecoyResponseMode Mode { get; set; } = DecoyResponseMode.TarpitAndBlock;
        public bool Enabled { get; set; } = true;
        public bool BindLoopbackOnly { get; set; } = false;
    }

    public class DecoyRuntimeStatus
    {
        public string Id { get; set; } = string.Empty;
        public string Name { get; set; } = string.Empty;
        public int Port { get; set; }
        public string Profile { get; set; } = string.Empty;
        public string Mode { get; set; } = string.Empty;
        public bool Enabled { get; set; }
        public bool IsListening { get; set; }
        public string StatusText { get; set; } = string.Empty;
        public int TotalHits { get; set; }
        public int ActiveTarpitConnections { get; set; }
        public long TotalTarpitBytesDripped { get; set; }
        public double TotalAttackerSecondsWasted { get; set; }
        public DateTime? LastHitAt { get; set; }
    }

    public class HoneypotHitRecord
    {
        public string Id { get; set; } = Guid.NewGuid().ToString("N");
        public DateTime Timestamp { get; set; } = DateTime.Now;
        public string DecoyName { get; set; } = string.Empty;
        public int LocalPort { get; set; }
        public string RemoteIp { get; set; } = string.Empty;
        public int RemotePort { get; set; }
        public string CapturedPayloadPreview { get; set; } = string.Empty;
        public string ActionTaken { get; set; } = string.Empty;
        public double DurationSeconds { get; set; }
        public int BytesDripped { get; set; }
        public bool IsSimulatedTest { get; set; }
    }

    public class FirewallRuleRecord
    {
        public string Id { get; set; } = Guid.NewGuid().ToString("N");
        public string RuleBaseName { get; set; } = string.Empty;
        public string TargetIpOrPort { get; set; } = string.Empty;
        public string RuleType { get; set; } = "IP_BLOCK"; // IP_BLOCK or PORT_LOCKDOWN
        public string Reason { get; set; } = string.Empty;
        public DateTime CreatedAt { get; set; } = DateTime.Now;
        public string TriggeredByModule { get; set; } = string.Empty;
    }

    public class LiveConnectionInfo
    {
        public string Protocol { get; set; } = "TCP";
        public string LocalAddress { get; set; } = string.Empty;
        public int LocalPort { get; set; }
        public string RemoteAddress { get; set; } = string.Empty;
        public int RemotePort { get; set; }
        public string State { get; set; } = string.Empty;
        public int ProcessId { get; set; }
        public string ProcessName { get; set; } = string.Empty;
        public string Category { get; set; } = "Standard";
        public string RiskVerdict { get; set; } = "Normal";
        public bool IsSuspicious { get; set; }
        public bool CanLockPort { get; set; }
        public bool CanBlockRemoteIp { get; set; }
    }

    public class PhishingScanRequest
    {
        public string InputText { get; set; } = string.Empty;
        public bool UnrollRedirects { get; set; } = true;
        public bool CheckDomainAgeAndDns { get; set; } = true;
    }

    public class RedirectHop
    {
        public int Step { get; set; }
        public string Url { get; set; } = string.Empty;
        public int StatusCode { get; set; }
        public string StatusReason { get; set; } = string.Empty;
        public string ServerHeader { get; set; } = string.Empty;
    }

    public class UrlForensicsReport
    {
        public string OriginalUrl { get; set; } = string.Empty;
        public string FinalUrl { get; set; } = string.Empty;
        public string Host { get; set; } = string.Empty;
        public string AsciiPunycodeHost { get; set; } = string.Empty;
        public bool IsIdnHomographSuspect { get; set; }
        public string ImpersonatedBrandSuspect { get; set; } = string.Empty;
        public int? DomainAgeDays { get; set; }
        public string DomainCreatedDate { get; set; } = string.Empty;
        public string Registrar { get; set; } = string.Empty;
        public List<string> ResolvedIps { get; set; } = new List<string>();
        public bool HasMxRecord { get; set; }
        public bool HasSpfOrDmarc { get; set; }
        public string TlsIssuer { get; set; } = string.Empty;
        public int? TlsDaysRemaining { get; set; }
        public List<RedirectHop> RedirectChain { get; set; } = new List<RedirectHop>();
        public List<string> Findings { get; set; } = new List<string>();
        public int UrlRiskScore { get; set; }
    }

    public class PhishingScanResult
    {
        public DateTime ScannedAt { get; set; } = DateTime.Now;
        public int OverallRiskScore { get; set; }
        public string RiskLevel { get; set; } = "LOW"; // SAFE, LOW, MEDIUM, HIGH, CRITICAL
        public string VerdictSummary { get; set; } = string.Empty;
        public List<string> HeuristicFlags { get; set; } = new List<string>();
        public List<UrlForensicsReport> UrlReports { get; set; } = new List<UrlForensicsReport>();
    }

    public class AiFirewallInspectRequest
    {
        public string PromptText { get; set; } = string.Empty;
        public string Direction { get; set; } = "inbound"; // inbound (user/RAG -> LLM) or outbound (app -> external LLM)
        public string AppName { get; set; } = "Playground";
        public bool AutoRedactSecrets { get; set; } = true;
    }

    public class AiFirewallInspectionResult
    {
        public string Id { get; set; } = Guid.NewGuid().ToString("N");
        public DateTime Timestamp { get; set; } = DateTime.Now;
        public string AppName { get; set; } = string.Empty;
        public bool Allowed { get; set; } = true;
        public string Action { get; set; } = "ALLOW"; // ALLOW, REDACTED, BLOCKED
        public int RiskScore { get; set; }
        public int EstimatedTokens { get; set; }
        public List<string> TriggeredRules { get; set; } = new List<string>();
        public List<string> RedactedItems { get; set; } = new List<string>();
        public string SanitizedText { get; set; } = string.Empty;
    }

    public class AiFirewallPolicy
    {
        public bool ProxyEnabled { get; set; } = true;
        public int ProxyPort { get; set; } = 5181;
        public string UpstreamBaseUrl { get; set; } = "http://127.0.0.1:11434"; // Default local Ollama or OpenAI API
        public bool BlockPromptInjection { get; set; } = true;
        public bool BlockInvisibleUnicodeSmuggling { get; set; } = true;
        public bool RedactSecretsAndPii { get; set; } = true;
        public bool BlockOnSecretDetection { get; set; } = false; // false = redact & forward; true = hard block
        public int MaxRequestsPerMinute { get; set; } = 45;
        public int MaxEstimatedTokensPerHour { get; set; } = 150000;
    }

    public class SuiteConfig
    {
        public int DashboardPort { get; set; } = 5180;
        public bool AutoOpenBrowserOnLaunch { get; set; } = false;
        public bool DesktopNotificationsEnabled { get; set; } = true;
        public bool AutoBlockMaliciousIps { get; set; } = true;
        public bool NeverAutoBlockLanIps { get; set; } = true;
        public int TarpitDripIntervalMs { get; set; } = 1800;
        public int TarpitMaxHoldSeconds { get; set; } = 180;
        public List<string> WhitelistedIps { get; set; } = new List<string> { "127.0.0.1", "::1" };
        public List<DecoyEndpointConfig> Decoys { get; set; } = new List<DecoyEndpointConfig>();
        public List<FirewallRuleRecord> ActiveFirewallRules { get; set; } = new List<FirewallRuleRecord>();
        public AiFirewallPolicy AiPolicy { get; set; } = new AiFirewallPolicy();
    }
}
