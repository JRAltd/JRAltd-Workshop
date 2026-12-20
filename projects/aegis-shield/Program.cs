using System;
using System.IO;
using System.Linq;
using System.Net;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using AegisShield.Models;
using AegisShield.Services;

namespace AegisShield
{
    public class ManualIpBlockDto
    {
        public string IpAddress { get; set; } = string.Empty;
        public string Reason { get; set; } = "Manual operator block";
    }

    public class LockPortDto
    {
        public int Port { get; set; }
        public string ServiceName { get; set; } = "Local Service";
    }

    public class GeneralSettingsUpdateDto
    {
        public bool AutoBlockMaliciousIps { get; set; }
        public bool NeverAutoBlockLanIps { get; set; }
        public bool DesktopNotificationsEnabled { get; set; }
        public int TarpitDripIntervalMs { get; set; } = 1800;
        public int TarpitMaxHoldSeconds { get; set; } = 180;
        public string WhitelistedIpsCsv { get; set; } = string.Empty;
    }

    public static class Program
    {
        public static async Task Main(string[] args)
        {
            bool headless = args.Any(a => string.Equals(a, "--headless", StringComparison.OrdinalIgnoreCase));
            bool openBrowser = args.Any(a => string.Equals(a, "--open", StringComparison.OrdinalIgnoreCase));

            // Ensure working directory resolves wwwroot reliably even when launched via elevated shortcut
            string exeDir = AppContext.BaseDirectory;
            string wwwrootCheck = Path.Combine(exeDir, "wwwroot");
            string contentRoot = Directory.Exists(wwwrootCheck) ? exeDir : Directory.GetCurrentDirectory();

            SecurityStateStore store = new SecurityStateStore();
            int dashboardPort = store.Config.DashboardPort > 0 ? store.Config.DashboardPort : 5180;
            int aiProxyPort = store.Config.AiPolicy.ProxyPort > 0 ? store.Config.AiPolicy.ProxyPort : 5181;

            // Prevent single-instance collision: if dashboard port is already running, just open browser and exit cleanly
            if (!IsLoopbackPortAvailable(dashboardPort))
            {
                if (!headless)
                {
                    WindowsTrayNotifier.OpenBrowser($"http://127.0.0.1:{dashboardPort}");
                }
                return;
            }

            WebApplicationBuilder builder = WebApplication.CreateBuilder(new WebApplicationOptions
            {
                Args = args,
                ContentRootPath = contentRoot
            });

            builder.Logging.ClearProviders();
            if (headless)
            {
                builder.Logging.AddConsole();
            }

            builder.Services.ConfigureHttpJsonOptions(opts =>
            {
                opts.SerializerOptions.PropertyNamingPolicy = JsonNamingPolicy.CamelCase;
                opts.SerializerOptions.Converters.Add(new JsonStringEnumConverter());
            });

            builder.WebHost.ConfigureKestrel(kestrel =>
            {
                kestrel.Listen(IPAddress.Loopback, dashboardPort);
                if (aiProxyPort != dashboardPort && IsLoopbackPortAvailable(aiProxyPort))
                {
                    kestrel.Listen(IPAddress.Loopback, aiProxyPort);
                }
            });

            builder.Services.AddSingleton(store);
            builder.Services.AddSingleton<FirewallDefenseService>();
            builder.Services.AddSingleton<DecoyHoneypotTarpitService>();
            builder.Services.AddHostedService(sp => sp.GetRequiredService<DecoyHoneypotTarpitService>());
            builder.Services.AddSingleton<NetworkWatchdogService>();
            builder.Services.AddHostedService(sp => sp.GetRequiredService<NetworkWatchdogService>());
            builder.Services.AddSingleton<PhishingScannerService>();
            builder.Services.AddSingleton<AiFirewallService>();

            WebApplication app = builder.Build();

            // Intercept requests arriving directly on the dedicated AI Guardrail Proxy port (127.0.0.1:5181)
            app.Use(async (ctx, next) =>
            {
                if (ctx.Connection.LocalPort == aiProxyPort && aiProxyPort != dashboardPort)
                {
                    AiFirewallService aiFw = ctx.RequestServices.GetRequiredService<AiFirewallService>();
                    await aiFw.HandleProxyHttpRequestAsync(ctx, ctx.Request.Path.Value ?? string.Empty);
                    return;
                }
                await next();
            });

            app.UseDefaultFiles();
            app.UseStaticFiles();

            // ---------------- REST & SSE API ----------------

            app.MapGet("/api/overview", (
                SecurityStateStore st,
                FirewallDefenseService fw,
                DecoyHoneypotTarpitService hp,
                NetworkWatchdogService wd,
                AiFirewallService ai) =>
            {
                var decoys = hp.GetRuntimeStatuses();
                var alerts = st.GetAlerts();
                var connections = wd.GetLatestConnections();
                var (reqsMin, tokensHr) = ai.GetBudgetUsage();
                bool isAdmin = FirewallDefenseService.IsRunningAsAdministrator();

                int unackedHigh = alerts.Count(a => !a.Acknowledged && a.Severity >= AlertSeverity.High);
                int score = Math.Clamp(100 - (wd.ExposedServiceCount * 15) - (unackedHigh * 10) + (isAdmin ? 0 : -5), 15, 100);

                return Results.Ok(new
                {
                    isAdmin,
                    dashboardUrl = $"http://127.0.0.1:{dashboardPort}",
                    aiProxyUrl = $"http://127.0.0.1:{aiProxyPort}",
                    securityScore = score,
                    config = st.Config,
                    decoys,
                    honeypotHits = st.GetHoneypotHits(),
                    alerts,
                    firewallRules = st.Config.ActiveFirewallRules,
                    protectedIps = fw.GetProtectedInfrastructureIps().OrderBy(x => x).ToList(),
                    watchdog = new
                    {
                        totalConnections = connections.Count,
                        exposedServices = wd.ExposedServiceCount,
                        suspiciousConnections = connections.Count(c => c.IsSuspicious),
                        threatIntelCount = wd.LoadedThreatIndicatorCount,
                        lastFeedRefresh = wd.LastFeedRefresh
                    },
                    aiFirewall = new
                    {
                        policy = st.Config.AiPolicy,
                        requestsLastMinute = reqsMin,
                        tokensLastHour = tokensHr,
                        recentLogs = st.GetAiInspections()
                    },
                    phishingHistory = st.GetPhishingHistory()
                });
            });

            // Live Server-Sent Events stream
            app.MapGet("/api/events", async (HttpContext ctx, SecurityStateStore st) =>
            {
                ctx.Response.Headers["Content-Type"] = "text/event-stream";
                ctx.Response.Headers["Cache-Control"] = "no-cache";
                ctx.Response.Headers["Connection"] = "keep-alive";

                var (subId, reader) = st.SubscribeSse();
                try
                {
                    await ctx.Response.WriteAsync("event: connected\ndata: {\"ok\":true}\n\n", ctx.RequestAborted);
                    await ctx.Response.Body.FlushAsync(ctx.RequestAborted);

                    await foreach (SseEventMessage msg in reader.ReadAllAsync(ctx.RequestAborted))
                    {
                        await ctx.Response.WriteAsync($"event: {msg.EventType}\ndata: {msg.JsonPayload}\n\n", ctx.RequestAborted);
                        await ctx.Response.Body.FlushAsync(ctx.RequestAborted);
                    }
                }
                catch (OperationCanceledException)
                {
                    // Browser closed tab
                }
                finally
                {
                    st.UnsubscribeSse(subId);
                }
            });

            // Watchdog & Connections
            app.MapGet("/api/connections", async (NetworkWatchdogService wd, bool? refresh) =>
            {
                if (refresh == true)
                {
                    await wd.PollConnectionsOnceAsync();
                }
                return Results.Ok(wd.GetLatestConnections());
            });

            app.MapPost("/api/watchdog/refresh-feeds", async (NetworkWatchdogService wd) =>
            {
                var (count, message) = await wd.RefreshThreatFeedsAsync();
                return Results.Ok(new { count, message });
            });

            // Honeypot & AI Tarpit Management
            app.MapGet("/api/decoys", (DecoyHoneypotTarpitService hp) => Results.Ok(hp.GetRuntimeStatuses()));
            app.MapGet("/api/honeypot/hits", (SecurityStateStore st) => Results.Ok(st.GetHoneypotHits()));

            app.MapPost("/api/decoys", (DecoyEndpointConfig dto, SecurityStateStore st, DecoyHoneypotTarpitService hp) =>
            {
                if (dto.Port <= 0 || dto.Port > 65535 || dto.Port == dashboardPort || dto.Port == aiProxyPort)
                {
                    return Results.BadRequest(new { message = "Choose a valid TCP port (1-65535) not used by AegisShield." });
                }
                if (st.Config.Decoys.Any(d => d.Port == dto.Port))
                {
                    return Results.BadRequest(new { message = $"A decoy trap is already configured for port {dto.Port}." });
                }

                dto.Id = Guid.NewGuid().ToString("N");
                if (string.IsNullOrWhiteSpace(dto.Name))
                    dto.Name = $"Custom Decoy Trap (:{dto.Port})";

                st.Config.Decoys.Add(dto);
                st.SaveConfig();
                hp.SyncRunnersWithConfig();
                return Results.Ok(hp.GetRuntimeStatuses());
            });

            app.MapPost("/api/decoys/{id}/toggle", (string id, SecurityStateStore st, DecoyHoneypotTarpitService hp) =>
            {
                DecoyEndpointConfig? found = st.Config.Decoys.FirstOrDefault(d => d.Id == id);
                if (found == null) return Results.NotFound();

                found.Enabled = !found.Enabled;
                st.SaveConfig();
                hp.SyncRunnersWithConfig();
                return Results.Ok(hp.GetRuntimeStatuses());
            });

            app.MapDelete("/api/decoys/{id}", (string id, SecurityStateStore st, DecoyHoneypotTarpitService hp) =>
            {
                int removed = st.Config.Decoys.RemoveAll(d => d.Id == id);
                if (removed == 0) return Results.NotFound();

                st.SaveConfig();
                hp.SyncRunnersWithConfig();
                return Results.Ok(hp.GetRuntimeStatuses());
            });

            app.MapPost("/api/decoys/{id}/test", async (string id, DecoyHoneypotTarpitService hp) =>
            {
                var (ok, message) = await hp.SimulateTestProbeAsync(id);
                return ok ? Results.Ok(new { message }) : Results.BadRequest(new { message });
            });

            // Firewall Operations
            app.MapPost("/api/firewall/block-ip", async (ManualIpBlockDto dto, FirewallDefenseService fw) =>
            {
                var (ok, message, record) = await fw.BlockIpAsync(dto.IpAddress, dto.Reason, "ManualOperator", isAutomated: false);
                return ok ? Results.Ok(new { message, record }) : Results.BadRequest(new { message });
            });

            app.MapPost("/api/firewall/lock-port", async (LockPortDto dto, FirewallDefenseService fw) =>
            {
                var (ok, message, record) = await fw.LockdownPortToLocalhostAsync(dto.Port, dto.ServiceName);
                return ok ? Results.Ok(new { message, record }) : Results.BadRequest(new { message });
            });

            app.MapDelete("/api/firewall/rules/{id}", async (string id, FirewallDefenseService fw) =>
            {
                var (ok, message) = await fw.RemoveRuleAsync(id);
                return ok ? Results.Ok(new { message }) : Results.BadRequest(new { message });
            });

            app.MapPost("/api/firewall/emergency-clear", async (FirewallDefenseService fw) =>
            {
                var (ok, message, count) = await fw.EmergencyClearAllRulesAsync();
                return ok ? Results.Ok(new { message, count }) : Results.BadRequest(new { message });
            });

            // Alerts
            app.MapPost("/api/alerts/{id}/ack", (string id, SecurityStateStore st) =>
            {
                st.AcknowledgeAlert(id);
                return Results.Ok(new { ok = true });
            });

            app.MapPost("/api/alerts/clear", (SecurityStateStore st) =>
            {
                st.ClearAllAlerts();
                return Results.Ok(new { ok = true });
            });

            // Phishing & URL Scanner
            app.MapPost("/api/phishing/analyze", async (PhishingScanRequest req, PhishingScannerService scanner) =>
            {
                PhishingScanResult res = await scanner.AnalyzeAsync(req);
                return Results.Ok(res);
            });

            // AI Firewall & Proxy
            app.MapPost("/api/ai-firewall/inspect", (AiFirewallInspectRequest req, AiFirewallService ai) =>
            {
                AiFirewallInspectionResult res = ai.InspectPayload(
                    req.PromptText,
                    req.AppName,
                    req.Direction,
                    req.AutoRedactSecrets,
                    countAgainstBudget: false);
                return Results.Ok(res);
            });

            app.MapPost("/api/ai-firewall/policy", (AiFirewallPolicy updated, SecurityStateStore st) =>
            {
                st.Config.AiPolicy.ProxyEnabled = updated.ProxyEnabled;
                st.Config.AiPolicy.UpstreamBaseUrl = string.IsNullOrWhiteSpace(updated.UpstreamBaseUrl)
                    ? "http://127.0.0.1:11434"
                    : updated.UpstreamBaseUrl.Trim();
                st.Config.AiPolicy.BlockPromptInjection = updated.BlockPromptInjection;
                st.Config.AiPolicy.BlockInvisibleUnicodeSmuggling = updated.BlockInvisibleUnicodeSmuggling;
                st.Config.AiPolicy.RedactSecretsAndPii = updated.RedactSecretsAndPii;
                st.Config.AiPolicy.BlockOnSecretDetection = updated.BlockOnSecretDetection;
                st.Config.AiPolicy.MaxRequestsPerMinute = Math.Clamp(updated.MaxRequestsPerMinute, 1, 10000);
                st.Config.AiPolicy.MaxEstimatedTokensPerHour = Math.Clamp(updated.MaxEstimatedTokensPerHour, 500, 50_000_000);
                st.SaveConfig();
                return Results.Ok(st.Config.AiPolicy);
            });

            app.MapMethods("/ai-proxy/{**forwardPath}", new[] { "GET", "POST", "PUT", "DELETE" },
                async (HttpContext ctx, string? forwardPath, AiFirewallService ai) =>
                {
                    await ai.HandleProxyHttpRequestAsync(ctx, forwardPath ?? string.Empty);
                });

            // General Settings & Elevation
            app.MapPost("/api/settings", (GeneralSettingsUpdateDto dto, SecurityStateStore st) =>
            {
                st.Config.AutoBlockMaliciousIps = dto.AutoBlockMaliciousIps;
                st.Config.NeverAutoBlockLanIps = dto.NeverAutoBlockLanIps;
                st.Config.DesktopNotificationsEnabled = dto.DesktopNotificationsEnabled;
                st.Config.TarpitDripIntervalMs = Math.Clamp(dto.TarpitDripIntervalMs, 250, 10000);
                st.Config.TarpitMaxHoldSeconds = Math.Clamp(dto.TarpitMaxHoldSeconds, 5, 600);

                if (!string.IsNullOrWhiteSpace(dto.WhitelistedIpsCsv))
                {
                    st.Config.WhitelistedIps = dto.WhitelistedIpsCsv
                        .Split(',', ';', '\n', ' ')
                        .Select(s => s.Trim())
                        .Where(s => !string.IsNullOrEmpty(s))
                        .Distinct(StringComparer.OrdinalIgnoreCase)
                        .ToList();
                }

                st.SaveConfig();
                return Results.Ok(st.Config);
            });

            app.MapPost("/api/system/elevate", (IHostApplicationLifetime lifetime) =>
            {
                if (FirewallDefenseService.IsRunningAsAdministrator())
                {
                    return Results.Ok(new { message = "Already running as Administrator." });
                }

                if (WindowsTrayNotifier.TryRelaunchAsAdmin())
                {
                    _ = Task.Run(async () =>
                    {
                        await Task.Delay(600);
                        lifetime.StopApplication();
                    });
                    return Results.Ok(new { message = "Relaunching AegisShield with Administrator UAC prompt..." });
                }

                return Results.BadRequest(new { message = "UAC elevation was cancelled or unavailable." });
            });

            // Start optional Windows Tray Icon + Desktop Toast Sink
            WindowsTrayNotifier? tray = null;
            if (!headless)
            {
                FirewallDefenseService fwService = app.Services.GetRequiredService<FirewallDefenseService>();
                IHostApplicationLifetime lifetime = app.Services.GetRequiredService<IHostApplicationLifetime>();

                tray = new WindowsTrayNotifier(
                    $"http://127.0.0.1:{dashboardPort}",
                    () => fwService.EmergencyClearAllRulesAsync(),
                    () => lifetime.StopApplication());
                tray.Start();
                store.DesktopNotificationSink = tray.ShowNotification;
            }

            try
            {
                await app.StartAsync();

                if (!headless && (openBrowser || store.Config.AutoOpenBrowserOnLaunch))
                {
                    WindowsTrayNotifier.OpenBrowser($"http://127.0.0.1:{dashboardPort}");
                }

                await app.WaitForShutdownAsync();
            }
            finally
            {
                tray?.Dispose();
            }
        }

        private static bool IsLoopbackPortAvailable(int port)
        {
            try
            {
                System.Net.Sockets.TcpListener probe = new System.Net.Sockets.TcpListener(IPAddress.Loopback, port);
                probe.Start();
                probe.Stop();
                return true;
            }
            catch
            {
                return false;
            }
        }
    }
}
