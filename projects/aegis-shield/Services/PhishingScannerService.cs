using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using AegisShield.Models;

namespace AegisShield.Services
{
    public class PhishingScannerService
    {
        private readonly SecurityStateStore _store;
        private readonly NetworkWatchdogService _watchdog;
        private readonly HttpClient _metaHttp;

        private static readonly Regex UrlRegex = new Regex(
            @"https?://[^\s<>""'`)\]]+",
            RegexOptions.IgnoreCase | RegexOptions.Compiled);

        private static readonly Regex HtmlAnchorRegex = new Regex(
            @"<a\s+[^>]*href\s*=\s*[""']([^""']+)[""'][^>]*>(.*?)</a>",
            RegexOptions.IgnoreCase | RegexOptions.Singleline | RegexOptions.Compiled);

        private static readonly Regex MarkdownLinkRegex = new Regex(
            @"\[([^\]]+)\]\((https?://[^)\s]+)\)",
            RegexOptions.IgnoreCase | RegexOptions.Compiled);

        private static readonly HashSet<string> HighAbuseTlds = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "zip", "mov", "top", "xyz", "click", "loan", "work", "gq", "tk", "ml", "cf", "ga", "rest", "icu", "buzz", "support", "verify"
        };

        private static readonly HashSet<string> CommonUrlShorteners = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "rebrand.ly", "cutt.ly", "shorturl.at", "rb.gy"
        };

        private static readonly (string Brand, string[] OfficialDomains)[] ProtectedBrands = new[]
        {
            ("microsoft", new[] { "microsoft.com", "live.com", "office.com", "outlook.com", "microsoftonline.com" }),
            ("google",    new[] { "google.com", "gmail.com", "youtube.com", "googleapis.com" }),
            ("apple",     new[] { "apple.com", "icloud.com" }),
            ("paypal",    new[] { "paypal.com", "paypal.me" }),
            ("amazon",    new[] { "amazon.com", "aws.amazon.com", "amzn.to" }),
            ("chase",     new[] { "chase.com" }),
            ("wellsfargo",new[] { "wellsfargo.com" }),
            ("bankofamerica", new[] { "bankofamerica.com", "bofa.com" }),
            ("coinbase",  new[] { "coinbase.com" }),
            ("openai",    new[] { "openai.com", "chatgpt.com" }),
            ("github",    new[] { "github.com", "githubusercontent.com" }),
            ("docusign",  new[] { "docusign.com", "docusign.net" }),
            ("netflix",   new[] { "netflix.com" }),
            ("stripe",    new[] { "stripe.com" })
        };

        private static readonly (string Pattern, string Label, int Weight)[] SocialEngineeringSignals = new[]
        {
            (@"\b(urgent|immediately|immediate action|within 24 hours|account suspended|locked|unauthorized login|unusual sign-in|final notice)\b",
                "High-urgency pressure tactic ('account suspended / immediate action')", 18),
            (@"\b(verify your identity|confirm your password|update payment|billing failure|re-authenticate|security alert)\b",
                "Credential or payment harvesting call-to-action", 18),
            (@"\b(seed phrase|recovery phrase|private key|wallet connect|airdrop claim|gift card|wire transfer|bitcoin|usdt)\b",
                "Crypto wallet / irreversible payment lure", 26),
            (@"\b(one-time code|otp|2fa code|verification code|authenticator code)\b",
                "Real-time MFA / 2FA interception language", 22),
            (@"\b(kindly|dear valued customer|dear user|security department team)\b",
                "Generic impersonation greeting often seen in mass AI phishing", 12),
            (@"\.(exe|scr|bat|cmd|ps1|vbs|js|iso|lnk|hta|msi)\b",
                "References high-risk executable or script attachment extension", 28)
        };

        public PhishingScannerService(SecurityStateStore store, NetworkWatchdogService watchdog)
        {
            _store = store;
            _watchdog = watchdog;
            _metaHttp = new HttpClient { Timeout = TimeSpan.FromSeconds(4) };
            _metaHttp.DefaultRequestHeaders.UserAgent.ParseAdd("AegisShield-LinkAnalyzer/1.0");
        }

        public async Task<PhishingScanResult> AnalyzeAsync(PhishingScanRequest request)
        {
            string text = request?.InputText ?? string.Empty;
            PhishingScanResult result = new PhishingScanResult();

            if (string.IsNullOrWhiteSpace(text))
            {
                result.RiskLevel = "SAFE";
                result.VerdictSummary = "No text or URLs provided.";
                return result;
            }

            int messageScore = 0;

            // 1. Hidden Unicode / BiDi Override / Zero-Width Obfuscation Check
            if (ContainsBidiOverride(text))
            {
                messageScore += 45;
                result.HeuristicFlags.Add("CRITICAL: Contains Unicode Right-to-Left Override (RLO) characters used to disguise `.exe`/`.scr` malware extensions as PDFs.");
            }
            if (ContainsZeroWidthCharacters(text))
            {
                messageScore += 18;
                result.HeuristicFlags.Add("Contains hidden zero-width Unicode characters often used to evade spam filters or watermark AI text.");
            }

            // 2. Link Display-Text vs Actual Href Mismatch (HTML & Markdown)
            CheckLinkDisplayMismatches(text, result.HeuristicFlags, ref messageScore);

            // 3. Social Engineering & AI Scam Linguistic Signals
            int matchedSignals = 0;
            foreach (var (pattern, label, weight) in SocialEngineeringSignals)
            {
                if (Regex.IsMatch(text, pattern, RegexOptions.IgnoreCase))
                {
                    matchedSignals++;
                    messageScore += weight;
                    result.HeuristicFlags.Add(label);
                }
            }

            if (matchedSignals >= 3)
            {
                messageScore += 15;
                result.HeuristicFlags.Add("Compound Lure Warning: Combines urgency, account threat, and credential/payment demand.");
            }

            // 4. Extract & Analyze URLs
            List<string> urls = ExtractDistinctUrls(text).Take(5).ToList();
            foreach (string rawUrl in urls)
            {
                UrlForensicsReport urlReport = await AnalyzeSingleUrlAsync(
                    rawUrl,
                    request?.UnrollRedirects ?? true,
                    request?.CheckDomainAgeAndDns ?? true);
                result.UrlReports.Add(urlReport);
            }

            int maxUrlScore = result.UrlReports.Count > 0 ? result.UrlReports.Max(u => u.UrlRiskScore) : 0;
            int combined = Math.Clamp(Math.Max(maxUrlScore, messageScore) + (maxUrlScore > 25 && messageScore > 25 ? 20 : 0), 0, 100);

            result.OverallRiskScore = combined;
            result.RiskLevel = combined switch
            {
                >= 75 => "CRITICAL",
                >= 50 => "HIGH",
                >= 25 => "MEDIUM",
                > 0 => "LOW",
                _ => "SAFE"
            };

            result.VerdictSummary = BuildVerdictSummary(result);

            _store.RecordPhishingScan(result);

            if (result.OverallRiskScore >= 70)
            {
                _store.AddAlert(new SecurityAlert
                {
                    Severity = AlertSeverity.High,
                    Module = DefenseModule.PhishingScanner,
                    Title = $"High-Risk Phishing / Scam Lure Detected (Score {result.OverallRiskScore}/100)",
                    Summary = result.VerdictSummary,
                    Details = string.Join("\n", result.HeuristicFlags.Concat(result.UrlReports.SelectMany(u => u.Findings))),
                    RecommendedAction = "Do not click links, enter credentials, or download attachments from this message."
                }, notifyDesktop: false);
            }

            return result;
        }

        private async Task<UrlForensicsReport> AnalyzeSingleUrlAsync(string rawUrl, bool unrollRedirects, bool checkNetworkForensics)
        {
            UrlForensicsReport report = new UrlForensicsReport
            {
                OriginalUrl = rawUrl,
                FinalUrl = rawUrl
            };

            if (!Uri.TryCreate(rawUrl, UriKind.Absolute, out Uri? initialUri) ||
                (initialUri.Scheme != Uri.UriSchemeHttp && initialUri.Scheme != Uri.UriSchemeHttps))
            {
                report.Findings.Add("Malformed or non-HTTP(S) URI.");
                report.UrlRiskScore = 20;
                return report;
            }

            // 1. Safe Redirect Chain Unroller
            Uri targetUri = initialUri;
            if (CommonUrlShorteners.Contains(initialUri.Host))
            {
                report.Findings.Add($"Uses link shortener '{initialUri.Host}' to conceal destination domain.");
                report.UrlRiskScore += 15;
            }

            if (unrollRedirects)
            {
                targetUri = await UnrollRedirectChainSafelyAsync(initialUri, report);
                report.FinalUrl = targetUri.ToString();
                if (report.RedirectChain.Count > 1 &&
                    !string.Equals(initialUri.Host, targetUri.Host, StringComparison.OrdinalIgnoreCase))
                {
                    report.Findings.Add($"Redirected cross-domain from '{initialUri.Host}' -> '{targetUri.Host}' ({report.RedirectChain.Count - 1} hop(s)).");
                    report.UrlRiskScore += 12;
                }
            }

            string host = targetUri.Host;
            report.Host = host;

            // 2. Check URL Obfuscation (@ userinfo, raw IP, HTTP cleartext, excessive subdomains, TLD)
            if (!string.IsNullOrEmpty(targetUri.UserInfo))
            {
                report.UrlRiskScore += 50;
                report.Findings.Add($"CRITICAL: URL contains '@' credential-prefix trick ('{targetUri.UserInfo}@') to disguise actual host '{host}'.");
            }

            if (targetUri.Scheme == Uri.UriSchemeHttp)
            {
                report.UrlRiskScore += 15;
                report.Findings.Add("Uses unencrypted HTTP instead of HTTPS.");
            }

            if (IPAddress.TryParse(host, out IPAddress? literalIp))
            {
                report.UrlRiskScore += 45;
                report.Findings.Add($"Host is a raw IP address ({literalIp}) rather than a verified domain name.");
            }
            else
            {
                AnalyzeDomainSpoofingAndStructure(host, targetUri.PathAndQuery, report);
            }

            // 3. Network Forensics: DNS, Threat Intel IPs, RDAP Domain Registration Age, TLS Cert
            if (checkNetworkForensics && !IPAddress.TryParse(host, out _))
            {
                await EnrichNetworkForensicsAsync(host, targetUri.Scheme == Uri.UriSchemeHttps, report);
            }

            report.UrlRiskScore = Math.Clamp(report.UrlRiskScore, 0, 100);
            if (report.Findings.Count == 0)
            {
                report.Findings.Add("No spoofing, redirect masking, or infrastructure red flags detected.");
            }

            return report;
        }

        private void AnalyzeDomainSpoofingAndStructure(string host, string pathAndQuery, UrlForensicsReport report)
        {
            IdnMapping idn = new IdnMapping();
            try
            {
                report.AsciiPunycodeHost = idn.GetAscii(host);
            }
            catch
            {
                report.AsciiPunycodeHost = host;
            }

            if (report.AsciiPunycodeHost.Contains("xn--", StringComparison.OrdinalIgnoreCase) || HasMixedUnicodeScripts(host))
            {
                report.IsIdnHomographSuspect = true;
                report.UrlRiskScore += 55;
                report.Findings.Add($"CRITICAL IDN Homograph Alert: Domain uses lookalike Unicode/Punycode ('{report.AsciiPunycodeHost}').");
            }

            string[] labels = report.AsciiPunycodeHost.ToLowerInvariant().Split('.');
            string tld = labels.Length > 0 ? labels[labels.Length - 1] : string.Empty;
            string registrable = GetRegistrableDomain(labels);

            if (HighAbuseTlds.Contains(tld))
            {
                report.UrlRiskScore += 22;
                report.Findings.Add($"Uses high-abuse top-level domain '.{tld}'.");
            }

            if (labels.Length >= 5)
            {
                report.UrlRiskScore += 18;
                report.Findings.Add($"Deeply nested subdomain structure ({labels.Length} labels) often used to push real domain off-screen on mobile.");
            }

            // Brand lookalike / typosquatting skeleton check
            string normalizedHostSkeleton = NormalizeLookalikeSkeleton(registrable.Split('.')[0]);
            foreach (var (brand, officialDomains) in ProtectedBrands)
            {
                bool isOfficial = officialDomains.Any(od =>
                    string.Equals(report.AsciiPunycodeHost, od, StringComparison.OrdinalIgnoreCase) ||
                    report.AsciiPunycodeHost.EndsWith("." + od, StringComparison.OrdinalIgnoreCase));

                if (!isOfficial)
                {
                    if (normalizedHostSkeleton.Contains(brand, StringComparison.OrdinalIgnoreCase) ||
                        LevenshteinDistance(normalizedHostSkeleton, brand) == 1)
                    {
                        report.ImpersonatedBrandSuspect = brand;
                        report.UrlRiskScore += 55;
                        report.Findings.Add($"CRITICAL Brand Impersonation Suspect: '{report.AsciiPunycodeHost}' mimics '{brand}' but is NOT an official {brand} domain.");
                        break;
                    }
                }
            }

            if (Regex.IsMatch(pathAndQuery, @"/(login|signin|verify|auth|wallet|secure|update-billing|webscr|account)", RegexOptions.IgnoreCase) &&
                report.UrlRiskScore >= 20)
            {
                report.UrlRiskScore += 18;
                report.Findings.Add("Suspicious domain hosts a sensitive authentication/login/wallet URL path.");
            }
        }

        private async Task<Uri> UnrollRedirectChainSafelyAsync(Uri startUri, UrlForensicsReport report)
        {
            SocketsHttpHandler handler = new SocketsHttpHandler
            {
                AllowAutoRedirect = false,
                ConnectTimeout = TimeSpan.FromSeconds(3.5)
            };

            using HttpClient client = new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(4.5) };
            client.DefaultRequestHeaders.UserAgent.ParseAdd("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AegisShieldSafeUnroller/1.0");

            Uri current = startUri;
            for (int step = 1; step <= 8; step++)
            {
                // SSRF Guard: resolve target host and block private/loopback/LAN hops
                if (!await IsPublicRoutableHostAsync(current.Host))
                {
                    report.Findings.Add($"Blocked redirect/probe to private or local network address '{current.Host}' (SSRF protection).");
                    report.UrlRiskScore += 35;
                    break;
                }

                try
                {
                    using HttpRequestMessage req = new HttpRequestMessage(HttpMethod.Get, current);
                    using HttpResponseMessage resp = await client.SendAsync(req, HttpCompletionOption.ResponseHeadersRead);

                    int code = (int)resp.StatusCode;
                    report.RedirectChain.Add(new RedirectHop
                    {
                        Step = step,
                        Url = current.ToString(),
                        StatusCode = code,
                        StatusReason = resp.ReasonPhrase ?? string.Empty,
                        ServerHeader = resp.Headers.Server.ToString()
                    });

                    if (code >= 300 && code < 400 && resp.Headers.Location != null)
                    {
                        Uri next = resp.Headers.Location.IsAbsoluteUri
                            ? resp.Headers.Location
                            : new Uri(current, resp.Headers.Location);
                        current = next;
                        continue;
                    }

                    break;
                }
                catch (Exception ex)
                {
                    report.RedirectChain.Add(new RedirectHop
                    {
                        Step = step,
                        Url = current.ToString(),
                        StatusCode = 0,
                        StatusReason = $"Unreachable ({ex.GetType().Name})"
                    });
                    break;
                }
            }

            return current;
        }

        private async Task EnrichNetworkForensicsAsync(string host, bool isHttps, UrlForensicsReport report)
        {
            // 1. DNS Resolution + Threat Intel IP Cross-Check
            try
            {
                IPAddress[] addrs = await Dns.GetHostAddressesAsync(host);
                foreach (IPAddress ip in addrs.Take(6))
                {
                    string ipStr = ip.ToString();
                    report.ResolvedIps.Add(ipStr);

                    if (_watchdog.TryLookupMaliciousIp(ipStr, out string feedName))
                    {
                        report.UrlRiskScore += 65;
                        report.Findings.Add($"CRITICAL: Domain resolves to known malicious IP {ipStr} ({feedName}).");
                    }
                }
            }
            catch
            {
                report.Findings.Add("Domain failed DNS resolution (NXDOMAIN or dead sinkholed domain).");
                report.UrlRiskScore += 20;
                return;
            }

            string registrable = GetRegistrableDomain(report.AsciiPunycodeHost.ToLowerInvariant().Split('.'));

            // Run RDAP domain age, DNS MX/SPF check, and TLS check concurrently
            Task rdapTask = LookupRdapDomainAgeAsync(registrable, report);
            Task dnsAuthTask = LookupDnsEmailAuthAsync(registrable, report);
            Task tlsTask = isHttps ? InspectTlsCertificateAsync(host, report) : Task.CompletedTask;

            await Task.WhenAll(rdapTask, dnsAuthTask, tlsTask);
        }

        private async Task LookupRdapDomainAgeAsync(string registrableDomain, UrlForensicsReport report)
        {
            if (string.IsNullOrWhiteSpace(registrableDomain))
                return;

            try
            {
                using CancellationTokenSource cts = new CancellationTokenSource(TimeSpan.FromSeconds(3.5));
                using HttpResponseMessage resp = await _metaHttp.GetAsync($"https://rdap.org/domain/{registrableDomain}", cts.Token);
                if (!resp.IsSuccessStatusCode)
                    return;

                string json = await resp.Content.ReadAsStringAsync(cts.Token);
                using JsonDocument doc = JsonDocument.Parse(json);

                if (doc.RootElement.TryGetProperty("events", out JsonElement events) && events.ValueKind == JsonValueKind.Array)
                {
                    foreach (JsonElement ev in events.EnumerateArray())
                    {
                        string action = ev.TryGetProperty("eventAction", out JsonElement actEl) ? actEl.GetString() ?? "" : "";
                        if (string.Equals(action, "registration", StringComparison.OrdinalIgnoreCase) &&
                            ev.TryGetProperty("eventDate", out JsonElement dateEl) &&
                            DateTimeOffset.TryParse(dateEl.GetString(), out DateTimeOffset created))
                        {
                            int days = Math.Max(0, (int)(DateTimeOffset.UtcNow - created).TotalDays);
                            report.DomainAgeDays = days;
                            report.DomainCreatedDate = created.ToString("yyyy-MM-dd");

                            if (days < 14)
                            {
                                report.UrlRiskScore += 50;
                                report.Findings.Add($"CRITICAL Newly Registered Domain: '{registrableDomain}' was registered only {days} day(s) ago ({report.DomainCreatedDate}).");
                            }
                            else if (days < 45)
                            {
                                report.UrlRiskScore += 30;
                                report.Findings.Add($"Young Domain Warning: '{registrableDomain}' is only {days} days old (registered {report.DomainCreatedDate}).");
                            }
                            break;
                        }
                    }
                }
            }
            catch
            {
                // RDAP optional enrichment; non-fatal if TLD lacks RDAP
            }
        }

        private async Task LookupDnsEmailAuthAsync(string registrableDomain, UrlForensicsReport report)
        {
            try
            {
                using CancellationTokenSource cts = new CancellationTokenSource(TimeSpan.FromSeconds(3));
                using HttpRequestMessage mxReq = new HttpRequestMessage(
                    HttpMethod.Get, $"https://cloudflare-dns.com/dns-query?name={Uri.EscapeDataString(registrableDomain)}&type=MX");
                mxReq.Headers.Accept.ParseAdd("application/dns-json");
                using HttpResponseMessage mxResp = await _metaHttp.SendAsync(mxReq, cts.Token);
                if (mxResp.IsSuccessStatusCode)
                {
                    string body = await mxResp.Content.ReadAsStringAsync(cts.Token);
                    report.HasMxRecord = body.Contains("\"Answer\"", StringComparison.OrdinalIgnoreCase);
                }

                using HttpRequestMessage txtReq = new HttpRequestMessage(
                    HttpMethod.Get, $"https://cloudflare-dns.com/dns-query?name={Uri.EscapeDataString(registrableDomain)}&type=TXT");
                txtReq.Headers.Accept.ParseAdd("application/dns-json");
                using HttpResponseMessage txtResp = await _metaHttp.SendAsync(txtReq, cts.Token);
                if (txtResp.IsSuccessStatusCode)
                {
                    string txtBody = await txtResp.Content.ReadAsStringAsync(cts.Token);
                    report.HasSpfOrDmarc = txtBody.Contains("v=spf1", StringComparison.OrdinalIgnoreCase);
                }
            }
            catch
            {
                // Non-fatal
            }
        }

        private static async Task InspectTlsCertificateAsync(string host, UrlForensicsReport report)
        {
            try
            {
                using CancellationTokenSource cts = new CancellationTokenSource(TimeSpan.FromSeconds(3));
                using TcpClient tcp = new TcpClient();
                await tcp.ConnectAsync(host, 443, cts.Token);

                X509Certificate2? captured = null;
                using SslStream ssl = new SslStream(tcp.GetStream(), false, (_, cert, _, errors) =>
                {
                    if (cert != null)
                        captured = new X509Certificate2(cert);
                    if (errors != SslPolicyErrors.None)
                    {
                        report.UrlRiskScore += 35;
                        report.Findings.Add($"Invalid or untrusted TLS certificate ({errors}).");
                    }
                    return true;
                });

                await ssl.AuthenticateAsClientAsync(new SslClientAuthenticationOptions { TargetHost = host }, cts.Token);
                if (captured != null)
                {
                    report.TlsIssuer = captured.GetNameInfo(X509NameType.SimpleName, forIssuer: true);
                    report.TlsDaysRemaining = (int)(captured.NotAfter.ToUniversalTime() - DateTime.UtcNow).TotalDays;
                }
            }
            catch
            {
                // Ignore handshake timeouts
            }
        }

        private static async Task<bool> IsPublicRoutableHostAsync(string host)
        {
            try
            {
                if (IPAddress.TryParse(host, out IPAddress? literal))
                {
                    return !FirewallDefenseService.IsPrivateOrLocalAddress(literal);
                }

                IPAddress[] resolved = await Dns.GetHostAddressesAsync(host);
                if (resolved.Length == 0)
                    return false;

                return resolved.All(ip => !FirewallDefenseService.IsPrivateOrLocalAddress(ip));
            }
            catch
            {
                return false;
            }
        }

        private static void CheckLinkDisplayMismatches(string text, List<string> flags, ref int score)
        {
            foreach (Match m in HtmlAnchorRegex.Matches(text))
            {
                string href = m.Groups[1].Value.Trim();
                string label = Regex.Replace(m.Groups[2].Value, "<.*?>", string.Empty).Trim();
                EvaluateDisplayVsTarget(label, href, flags, ref score);
            }

            foreach (Match m in MarkdownLinkRegex.Matches(text))
            {
                EvaluateDisplayVsTarget(m.Groups[1].Value.Trim(), m.Groups[2].Value.Trim(), flags, ref score);
            }
        }

        private static void EvaluateDisplayVsTarget(string displayLabel, string actualHref, List<string> flags, ref int score)
        {
            if (Uri.TryCreate(actualHref, UriKind.Absolute, out Uri? hrefUri) &&
                Regex.IsMatch(displayLabel, @"^[a-z0-9.-]+\.[a-z]{2,}(/.*)?$", RegexOptions.IgnoreCase))
            {
                string shownHost = displayLabel.Split('/')[0].ToLowerInvariant();
                string realHost = hrefUri.Host.ToLowerInvariant();
                if (!string.Equals(shownHost, realHost, StringComparison.OrdinalIgnoreCase) &&
                    !realHost.EndsWith("." + shownHost, StringComparison.OrdinalIgnoreCase))
                {
                    score += 50;
                    flags.Add($"CRITICAL Deceptive Link Text: Link displays '{shownHost}' but actually navigates to '{realHost}'.");
                }
            }
        }

        private static IEnumerable<string> ExtractDistinctUrls(string text)
        {
            HashSet<string> seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (Match m in UrlRegex.Matches(text))
            {
                string cleaned = m.Value.TrimEnd('.', ',', ';', '!', '?');
                if (seen.Add(cleaned))
                    yield return cleaned;
            }
        }

        private static bool ContainsBidiOverride(string s)
        {
            foreach (char c in s)
            {
                if ((c >= '\u202A' && c <= '\u202E') || (c >= '\u2066' && c <= '\u2069'))
                    return true;
            }
            return false;
        }

        private static bool ContainsZeroWidthCharacters(string s)
        {
            foreach (char c in s)
            {
                if (c == '\u200B' || c == '\u200C' || c == '\u200D' || c == '\uFEFF')
                    return true;
            }
            return false;
        }

        private static bool HasMixedUnicodeScripts(string host)
        {
            bool hasLatin = false;
            bool hasNonLatin = false;
            foreach (char c in host)
            {
                if (c == '.' || c == '-' || (c >= '0' && c <= '9'))
                    continue;
                if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'))
                    hasLatin = true;
                else if (c > 127)
                    hasNonLatin = true;
            }
            return hasLatin && hasNonLatin;
        }

        private static string GetRegistrableDomain(string[] labels)
        {
            if (labels.Length <= 2)
                return string.Join(".", labels);

            // Handle common 2-part ccTLD suffixes like .co.uk, .com.au
            string secondLast = labels[labels.Length - 2];
            if (labels[labels.Length - 1].Length == 2 &&
                (secondLast == "co" || secondLast == "com" || secondLast == "org" || secondLast == "net" || secondLast == "gov"))
            {
                return labels.Length >= 3
                    ? $"{labels[labels.Length - 3]}.{secondLast}.{labels[labels.Length - 1]}"
                    : string.Join(".", labels);
            }

            return $"{secondLast}.{labels[labels.Length - 1]}";
        }

        private static string NormalizeLookalikeSkeleton(string label)
        {
            return label
                .Replace("0", "o")
                .Replace("1", "l")
                .Replace("3", "e")
                .Replace("5", "s")
                .Replace("rn", "m")
                .Replace("vv", "w")
                .Replace("-", "");
        }

        private static int LevenshteinDistance(string a, string b)
        {
            if (string.IsNullOrEmpty(a)) return b?.Length ?? 0;
            if (string.IsNullOrEmpty(b)) return a.Length;

            int[,] dp = new int[a.Length + 1, b.Length + 1];
            for (int i = 0; i <= a.Length; i++) dp[i, 0] = i;
            for (int j = 0; j <= b.Length; j++) dp[0, j] = j;

            for (int i = 1; i <= a.Length; i++)
            {
                for (int j = 1; j <= b.Length; j++)
                {
                    int cost = a[i - 1] == b[j - 1] ? 0 : 1;
                    dp[i, j] = Math.Min(
                        Math.Min(dp[i - 1, j] + 1, dp[i, j - 1] + 1),
                        dp[i - 1, j - 1] + cost);
                }
            }
            return dp[a.Length, b.Length];
        }

        private static string BuildVerdictSummary(PhishingScanResult res)
        {
            int totalFlags = res.HeuristicFlags.Count + res.UrlReports.Sum(u => u.Findings.Count(f => !f.StartsWith("No spoofing")));
            return res.RiskLevel switch
            {
                "CRITICAL" => $"CRITICAL Phishing/Scam Threat ({res.OverallRiskScore}/100) — Detected strong spoofing, newly registered domain, or credential-harvesting markers.",
                "HIGH" => $"High Risk ({res.OverallRiskScore}/100) — Multiple suspicious URL or social-engineering indicators ({totalFlags} flag(s)).",
                "MEDIUM" => $"Moderate Caution ({res.OverallRiskScore}/100) — Contains urgency/redirect traits worth verifying independently.",
                "LOW" => $"Low Risk ({res.OverallRiskScore}/100) — Minor caution signals, no critical spoofing found.",
                _ => "Clean — No phishing, brand spoofing, or malicious redirect patterns detected."
            };
        }
    }
}
