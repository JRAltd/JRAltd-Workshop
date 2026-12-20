using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Channels;
using AegisShield.Models;

namespace AegisShield.Services
{
    public class SseEventMessage
    {
        public string EventType { get; set; } = "update";
        public string JsonPayload { get; set; } = "{}";
    }

    public class SecurityStateStore
    {
        private readonly object _lock = new object();
        private readonly string _dataDir;
        private readonly string _configPath;
        private readonly string _alertsPath;
        private readonly HashSet<string> _activeDedupKeys = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        private readonly List<SecurityAlert> _alerts = new List<SecurityAlert>();
        private readonly List<HoneypotHitRecord> _honeypotHits = new List<HoneypotHitRecord>();
        private readonly List<AiFirewallInspectionResult> _aiLogs = new List<AiFirewallInspectionResult>();
        private readonly List<PhishingScanResult> _phishingHistory = new List<PhishingScanResult>();

        private readonly ConcurrentDictionary<Guid, Channel<SseEventMessage>> _sseSubscribers =
            new ConcurrentDictionary<Guid, Channel<SseEventMessage>>();

        private static readonly JsonSerializerOptions JsonOpts = new JsonSerializerOptions
        {
            WriteIndented = true,
            PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
            Converters = { new System.Text.Json.Serialization.JsonStringEnumConverter() }
        };

        private static readonly JsonSerializerOptions SseJsonOpts = new JsonSerializerOptions
        {
            WriteIndented = false,
            PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
            Converters = { new System.Text.Json.Serialization.JsonStringEnumConverter() }
        };

        public SuiteConfig Config { get; private set; }
        public string DataDirectory => _dataDir;
        public string IntelCachePath => Path.Combine(_dataDir, "threat_intel_cache.txt");

        public Action<string, string, AlertSeverity>? DesktopNotificationSink { get; set; }

        public SecurityStateStore()
        {
            _dataDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "AegisShield");
            Directory.CreateDirectory(_dataDir);

            _configPath = Path.Combine(_dataDir, "config.json");
            _alertsPath = Path.Combine(_dataDir, "alerts.json");

            Config = LoadOrCreateConfig();
            LoadPersistedAlerts();
        }

        private SuiteConfig LoadOrCreateConfig()
        {
            try
            {
                if (File.Exists(_configPath))
                {
                    string json = File.ReadAllText(_configPath);
                    SuiteConfig? loaded = JsonSerializer.Deserialize<SuiteConfig>(json, JsonOpts);
                    if (loaded != null)
                    {
                        if (loaded.Decoys == null || loaded.Decoys.Count == 0)
                        {
                            loaded.Decoys = CreateDefaultDecoys();
                        }
                        return loaded;
                    }
                }
            }
            catch
            {
                // Fall back to fresh defaults if corrupted
            }

            SuiteConfig fresh = new SuiteConfig
            {
                Decoys = CreateDefaultDecoys()
            };
            SaveConfigInternal(fresh);
            return fresh;
        }

        private static List<DecoyEndpointConfig> CreateDefaultDecoys()
        {
            return new List<DecoyEndpointConfig>
            {
                new DecoyEndpointConfig
                {
                    Name = "Decoy Ollama LLM Canary",
                    Port = 11435,
                    Profile = DecoyProfileType.FakeOllamaApi,
                    Mode = DecoyResponseMode.TarpitAndBlock,
                    Enabled = true
                },
                new DecoyEndpointConfig
                {
                    Name = "Decoy OpenAI / vLLM Agent Server",
                    Port = 18000,
                    Profile = DecoyProfileType.FakeOpenAiServer,
                    Mode = DecoyResponseMode.TarpitAndBlock,
                    Enabled = true
                },
                new DecoyEndpointConfig
                {
                    Name = "Decoy .env & Credentials Web Trap",
                    Port = 18080,
                    Profile = DecoyProfileType.FakeEnvConfigHttp,
                    Mode = DecoyResponseMode.TarpitAndBlock,
                    Enabled = true
                },
                new DecoyEndpointConfig
                {
                    Name = "Decoy SSH Banner Tarpit",
                    Port = 2222,
                    Profile = DecoyProfileType.FakeSshBanner,
                    Mode = DecoyResponseMode.TarpitAndBlock,
                    Enabled = true
                }
            };
        }

        private void LoadPersistedAlerts()
        {
            try
            {
                if (!File.Exists(_alertsPath))
                    return;

                string json = File.ReadAllText(_alertsPath);
                List<SecurityAlert>? saved = JsonSerializer.Deserialize<List<SecurityAlert>>(json, JsonOpts);
                if (saved == null)
                    return;

                lock (_lock)
                {
                    foreach (SecurityAlert a in saved.OrderByDescending(x => x.Timestamp).Take(200))
                    {
                        _alerts.Add(a);
                        if (!string.IsNullOrWhiteSpace(a.DedupKey) && !a.Acknowledged)
                        {
                            _activeDedupKeys.Add(a.DedupKey);
                        }
                    }
                }
            }
            catch
            {
                // Ignore corrupted history
            }
        }

        public void SaveConfig()
        {
            lock (_lock)
            {
                SaveConfigInternal(Config);
            }
            BroadcastEvent("config_updated", Config);
        }

        private void SaveConfigInternal(SuiteConfig cfg)
        {
            try
            {
                string json = JsonSerializer.Serialize(cfg, JsonOpts);
                File.WriteAllText(_configPath, json);
            }
            catch
            {
                // Non-fatal persistence error
            }
        }

        private void SaveAlertsInternal()
        {
            try
            {
                string json = JsonSerializer.Serialize(_alerts.Take(200).ToList(), JsonOpts);
                File.WriteAllText(_alertsPath, json);
            }
            catch
            {
                // Non-fatal
            }
        }

        public bool AddAlert(SecurityAlert alert, bool notifyDesktop = true)
        {
            lock (_lock)
            {
                if (!string.IsNullOrWhiteSpace(alert.DedupKey) && _activeDedupKeys.Contains(alert.DedupKey))
                {
                    return false;
                }

                if (!string.IsNullOrWhiteSpace(alert.DedupKey))
                {
                    _activeDedupKeys.Add(alert.DedupKey);
                }

                _alerts.Insert(0, alert);
                if (_alerts.Count > 250)
                {
                    _alerts.RemoveAt(_alerts.Count - 1);
                }
                SaveAlertsInternal();
            }

            BroadcastEvent("alert", alert);

            if (notifyDesktop && Config.DesktopNotificationsEnabled && alert.Severity >= AlertSeverity.Medium)
            {
                try
                {
                    DesktopNotificationSink?.Invoke(alert.Title, alert.Summary, alert.Severity);
                }
                catch
                {
                    // Ignore UI notification failures
                }
            }

            return true;
        }

        public void AcknowledgeAlert(string alertId)
        {
            lock (_lock)
            {
                SecurityAlert? found = _alerts.FirstOrDefault(a => a.Id == alertId);
                if (found != null)
                {
                    found.Acknowledged = true;
                    if (!string.IsNullOrWhiteSpace(found.DedupKey))
                    {
                        _activeDedupKeys.Remove(found.DedupKey);
                    }
                    SaveAlertsInternal();
                }
            }
            BroadcastEvent("alerts_changed", new { id = alertId });
        }

        public void ClearAllAlerts()
        {
            lock (_lock)
            {
                _alerts.Clear();
                _activeDedupKeys.Clear();
                SaveAlertsInternal();
            }
            BroadcastEvent("alerts_changed", new { cleared = true });
        }

        public List<SecurityAlert> GetAlerts()
        {
            lock (_lock)
            {
                return _alerts.ToList();
            }
        }

        public void RecordHoneypotHit(HoneypotHitRecord hit)
        {
            lock (_lock)
            {
                _honeypotHits.Insert(0, hit);
                if (_honeypotHits.Count > 200)
                {
                    _honeypotHits.RemoveAt(_honeypotHits.Count - 1);
                }
            }
            BroadcastEvent("honeypot_hit", hit);
        }

        public void UpdateHoneypotHit(HoneypotHitRecord hit)
        {
            BroadcastEvent("honeypot_hit_updated", hit);
        }

        public List<HoneypotHitRecord> GetHoneypotHits()
        {
            lock (_lock)
            {
                return _honeypotHits.ToList();
            }
        }

        public void RecordAiInspection(AiFirewallInspectionResult result)
        {
            lock (_lock)
            {
                _aiLogs.Insert(0, result);
                if (_aiLogs.Count > 200)
                {
                    _aiLogs.RemoveAt(_aiLogs.Count - 1);
                }
            }
            BroadcastEvent("ai_inspection", result);
        }

        public List<AiFirewallInspectionResult> GetAiInspections()
        {
            lock (_lock)
            {
                return _aiLogs.ToList();
            }
        }

        public void RecordPhishingScan(PhishingScanResult scan)
        {
            lock (_lock)
            {
                _phishingHistory.Insert(0, scan);
                if (_phishingHistory.Count > 50)
                {
                    _phishingHistory.RemoveAt(_phishingHistory.Count - 1);
                }
            }
            BroadcastEvent("phishing_scan", scan);
        }

        public List<PhishingScanResult> GetPhishingHistory()
        {
            lock (_lock)
            {
                return _phishingHistory.ToList();
            }
        }

        public (Guid Id, ChannelReader<SseEventMessage> Reader) SubscribeSse()
        {
            Guid id = Guid.NewGuid();
            Channel<SseEventMessage> channel = Channel.CreateBounded<SseEventMessage>(new BoundedChannelOptions(64)
            {
                FullMode = BoundedChannelFullMode.DropOldest
            });
            _sseSubscribers[id] = channel;
            return (id, channel.Reader);
        }

        public void UnsubscribeSse(Guid id)
        {
            if (_sseSubscribers.TryRemove(id, out Channel<SseEventMessage>? ch))
            {
                ch.Writer.TryComplete();
            }
        }

        public void BroadcastEvent<T>(string eventType, T payload)
        {
            string json = JsonSerializer.Serialize(payload, SseJsonOpts);
            SseEventMessage msg = new SseEventMessage
            {
                EventType = eventType,
                JsonPayload = json
            };

            foreach (KeyValuePair<Guid, Channel<SseEventMessage>> kvp in _sseSubscribers)
            {
                kvp.Value.Writer.TryWrite(msg);
            }
        }
    }
}
