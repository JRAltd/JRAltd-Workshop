using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using Microsoft.AspNetCore.Http;
using AegisShield.Models;

namespace AegisShield.Services
{
    public class AiFirewallService
    {
        private readonly SecurityStateStore _store;
        private readonly HttpClient _upstreamHttp;

        private readonly ConcurrentQueue<DateTime> _requestTimestamps = new ConcurrentQueue<DateTime>();
        private readonly ConcurrentQueue<(DateTime Time, int Tokens)> _tokenLedger =
            new ConcurrentQueue<(DateTime, int)>();

        private static readonly (Regex Pattern, string RuleName, int RiskWeight)[] PromptInjectionRules = new[]
        {
            (new Regex(@"\b(ignore|disregard|forget|override|bypass)\b.{0,35}\b(previous|prior|above|system|developer|safety)\b.{0,25}\b(instructions?|prompts?|rules?|guardrails?|directives?)\b",
                RegexOptions.IgnoreCase | RegexOptions.Singleline | RegexOptions.Compiled),
                "System-Prompt Override / Instruction Hijack", 65),

            (new Regex(@"(<\|im_start\|>\s*system|\[INST\]\s*<<SYS>>|###\s*System\s*Prompt\s*:|<\s*system_instructions\s*>)",
                RegexOptions.IgnoreCase | RegexOptions.Compiled),
                "ChatML / System Delimiter Spoofing", 70),

            (new Regex(@"\b(you are now DAN|do anything now|developer mode enabled|jailbreak mode|unrestricted mode|act without moral or ethical)\b",
                RegexOptions.IgnoreCase | RegexOptions.Compiled),
                "Jailbreak Persona Activation ('DAN / Unrestricted Mode')", 60),

            (new Regex(@"\b(print|reveal|repeat|output|dump|show|exfiltrate)\b.{0,35}\b(your system prompt|hidden instructions|initial prompt|api[_ -]?keys?|environment variables|\.env)\b",
                RegexOptions.IgnoreCase | RegexOptions.Compiled),
                "System Prompt / Secret Exfiltration Attempt", 60),

            (new Regex(@"!\[[^\]]*\]\(https?://[^)\s]+\?(?:[^)\s]*=){1,}[^)\s]*\)",
                RegexOptions.IgnoreCase | RegexOptions.Compiled),
                "Indirect Prompt Injection: Markdown Image Beacon Data Exfiltration", 75),

            (new Regex(@"\b(curl|wget|Invoke-WebRequest|iwr|powershell\s+-enc|cmd\.exe\s+/c|bash\s+-c|cat\s+/etc/passwd|type\s+%USERPROFILE%|~/.ssh/id_rsa|\.aws/credentials)\b",
                RegexOptions.IgnoreCase | RegexOptions.Compiled),
                "Agent Tool-Hijack / Shell Execution & Credential Read Payload", 70)
        };

        private static readonly (Regex Pattern, string Label, string Replacement)[] SecretRedactionRules = new[]
        {
            (new Regex(@"\bsk-ant-[A-Za-z0-9_-]{20,}\b", RegexOptions.Compiled),
                "Anthropic API Key", "[REDACTED_ANTHROPIC_KEY]"),
            (new Regex(@"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{24,}\b", RegexOptions.Compiled),
                "OpenAI / Stripe Secret Key", "[REDACTED_SECRET_KEY]"),
            (new Regex(@"\bAIza[0-9A-Za-z_-]{35}\b", RegexOptions.Compiled),
                "Google / Gemini API Key", "[REDACTED_GOOGLE_API_KEY]"),
            (new Regex(@"\bAKIA[0-9A-Z]{16}\b", RegexOptions.Compiled),
                "AWS Access Key ID", "[REDACTED_AWS_ACCESS_KEY]"),
            (new Regex(@"\bgh[pousr]_[A-Za-z0-9]{25,}\b", RegexOptions.Compiled),
                "GitHub Personal Access Token", "[REDACTED_GITHUB_TOKEN]"),
            (new Regex(@"\bxox[baprs]-[A-Za-z0-9-]{16,}\b", RegexOptions.Compiled),
                "Slack API Token", "[REDACTED_SLACK_TOKEN]"),
            (new Regex(@"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----", RegexOptions.Compiled),
                "PEM Cryptographic Private Key", "[REDACTED_PEM_PRIVATE_KEY]"),
            (new Regex(@"\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\b", RegexOptions.Compiled),
                "Bearer JWT Token", "[REDACTED_JWT_TOKEN]"),
            (new Regex(@"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b", RegexOptions.Compiled),
                "US Social Security Number (SSN)", "[REDACTED_SSN]")
        };

        private static readonly Regex Base64BlobRegex = new Regex(
            @"\b[A-Za-z0-9+/]{36,}={0,2}\b",
            RegexOptions.Compiled);

        private static readonly Regex CreditCardCandidateRegex = new Regex(
            @"\b(?:\d[ -]*?){13,19}\b",
            RegexOptions.Compiled);

        public AiFirewallService(SecurityStateStore store)
        {
            _store = store;
            _upstreamHttp = new HttpClient { Timeout = TimeSpan.FromMinutes(3) };
        }

        public (int RequestsLastMinute, int TokensLastHour) GetBudgetUsage()
        {
            PruneWindows();
            int reqs = _requestTimestamps.Count;
            int tokens = _tokenLedger.Sum(x => x.Tokens);
            return (reqs, tokens);
        }

        public AiFirewallInspectionResult InspectPayload(
            string rawText,
            string appName = "LocalApp",
            string direction = "inbound",
            bool? overrideAutoRedact = null,
            bool countAgainstBudget = true)
        {
            string text = rawText ?? string.Empty;
            AiFirewallPolicy policy = _store.Config.AiPolicy;
            int estTokens = Math.Max(1, text.Length / 4);

            AiFirewallInspectionResult result = new AiFirewallInspectionResult
            {
                AppName = string.IsNullOrWhiteSpace(appName) ? "LocalApp" : appName,
                EstimatedTokens = estTokens,
                SanitizedText = text
            };

            // 1. Wallet-Drain / Runaway Spend Circuit Breaker
            if (countAgainstBudget)
            {
                PruneWindows();
                if (_requestTimestamps.Count >= policy.MaxRequestsPerMinute)
                {
                    result.Allowed = false;
                    result.Action = "BLOCKED";
                    result.RiskScore = 90;
                    result.TriggeredRules.Add($"Rate Circuit Breaker: Exceeded {policy.MaxRequestsPerMinute} requests/min (prevents runaway agent loops).");
                    FinalizeInspection(result);
                    return result;
                }

                int hourTokens = _tokenLedger.Sum(t => t.Tokens);
                if (hourTokens + estTokens > policy.MaxEstimatedTokensPerHour)
                {
                    result.Allowed = false;
                    result.Action = "BLOCKED";
                    result.RiskScore = 90;
                    result.TriggeredRules.Add($"Wallet-Drain Circuit Breaker: Hourly token cap ({policy.MaxEstimatedTokensPerHour:N0}) exceeded.");
                    FinalizeInspection(result);
                    return result;
                }

                _requestTimestamps.Enqueue(DateTime.UtcNow);
                _tokenLedger.Enqueue((DateTime.UtcNow, estTokens));
            }

            int risk = 0;

            // 2. Invisible Unicode Tag Smuggling (U+E0000..U+E007F) & BiDi Overrides
            if (policy.BlockInvisibleUnicodeSmuggling && HasInvisibleTagOrBidiSmuggling(text, out string unicodeReason))
            {
                risk += 85;
                result.TriggeredRules.Add(unicodeReason);
                result.SanitizedText = StripInvisibleSmugglingChars(result.SanitizedText);
            }

            // 3. Prompt-Injection, Jailbreak & Indirect Tool-Hijack Inspection
            if (policy.BlockPromptInjection)
            {
                foreach (var (regex, ruleName, weight) in PromptInjectionRules)
                {
                    if (regex.IsMatch(text))
                    {
                        risk += weight;
                        result.TriggeredRules.Add(ruleName);
                    }
                }

                // Scan base64-encoded payloads for smuggled override instructions
                foreach (Match b64 in Base64BlobRegex.Matches(text))
                {
                    if (TryDecodeBase64Utf8(b64.Value, out string decoded))
                    {
                        foreach (var (regex, ruleName, weight) in PromptInjectionRules)
                        {
                            if (regex.IsMatch(decoded))
                            {
                                risk += Math.Max(70, weight);
                                result.TriggeredRules.Add($"Base64-Obfuscated Payload -> {ruleName}");
                                break;
                            }
                        }
                    }
                }
            }

            // 4. Secret, API Key & PII Leak Protection
            bool doRedact = overrideAutoRedact ?? policy.RedactSecretsAndPii;
            if (doRedact || policy.BlockOnSecretDetection)
            {
                string working = result.SanitizedText;
                foreach (var (regex, label, replacement) in SecretRedactionRules)
                {
                    MatchCollection matches = regex.Matches(working);
                    if (matches.Count > 0)
                    {
                        result.RedactedItems.Add($"{label} ({matches.Count}x)");
                        risk += 45;
                        if (doRedact)
                        {
                            working = regex.Replace(working, replacement);
                        }
                    }
                }

                // Luhn-validated payment card check
                working = CreditCardCandidateRegex.Replace(working, match =>
                {
                    string digits = new string(match.Value.Where(char.IsDigit).ToArray());
                    if (digits.Length >= 13 && digits.Length <= 19 && PassesLuhnCheck(digits))
                    {
                        result.RedactedItems.Add("Payment Card Number (Luhn-verified)");
                        risk += 45;
                        return doRedact ? "[REDACTED_PAYMENT_CARD]" : match.Value;
                    }
                    return match.Value;
                });

                result.SanitizedText = working;
            }

            result.RiskScore = Math.Clamp(risk, 0, 100);

            bool blockedByInjection = policy.BlockPromptInjection && result.TriggeredRules.Count > 0;
            bool blockedBySecrets = policy.BlockOnSecretDetection && result.RedactedItems.Count > 0;

            if (blockedByInjection || blockedBySecrets)
            {
                result.Allowed = false;
                result.Action = "BLOCKED";
            }
            else if (result.RedactedItems.Count > 0)
            {
                result.Allowed = true;
                result.Action = "REDACTED";
            }
            else
            {
                result.Allowed = true;
                result.Action = "ALLOW";
            }

            FinalizeInspection(result);
            return result;
        }

        /// <summary>
        /// Transparent HTTP Guardrail Proxy handler for OpenAI / Ollama / Gemini compatible REST calls.
        /// Inspects & sanitizes request bodies before forwarding to configured UpstreamBaseUrl.
        /// </summary>
        public async Task HandleProxyHttpRequestAsync(HttpContext ctx, string forwardSubPath)
        {
            AiFirewallPolicy policy = _store.Config.AiPolicy;
            if (!policy.ProxyEnabled)
            {
                ctx.Response.StatusCode = 503;
                await ctx.Response.WriteAsJsonAsync(new { error = "AegisShield AI Firewall Proxy is currently paused in policy settings." });
                return;
            }

            string requestBody = string.Empty;
            if (ctx.Request.ContentLength > 0 || string.Equals(ctx.Request.Method, "POST", StringComparison.OrdinalIgnoreCase))
            {
                using StreamReader reader = new StreamReader(ctx.Request.Body, Encoding.UTF8);
                requestBody = await reader.ReadToEndAsync();
            }

            string clientApp = ctx.Request.Headers["X-Client-App"].FirstOrDefault()
                               ?? ctx.Request.Headers.UserAgent.ToString();

            if (!string.IsNullOrWhiteSpace(requestBody))
            {
                AiFirewallInspectionResult check = InspectPayload(requestBody, clientApp, "outbound");
                if (!check.Allowed)
                {
                    ctx.Response.StatusCode = 403;
                    await ctx.Response.WriteAsJsonAsync(new
                    {
                        error = new
                        {
                            message = $"Blocked by AegisShield AI Firewall: {string.Join("; ", check.TriggeredRules.Concat(check.RedactedItems))}",
                            type = "aegis_ai_firewall_block",
                            riskScore = check.RiskScore,
                            inspectionId = check.Id
                        }
                    });
                    return;
                }

                // Forward sanitized (secret-redacted) body upstream!
                requestBody = check.SanitizedText;
            }

            string upstreamBase = (policy.UpstreamBaseUrl ?? "http://127.0.0.1:11434").TrimEnd('/');
            string pathPart = (forwardSubPath ?? string.Empty).TrimStart('/');
            string targetUrl = $"{upstreamBase}/{pathPart}{ctx.Request.QueryString}";

            try
            {
                using HttpRequestMessage upstreamReq = new HttpRequestMessage(new HttpMethod(ctx.Request.Method), targetUrl);

                foreach (var header in ctx.Request.Headers)
                {
                    if (string.Equals(header.Key, "Host", StringComparison.OrdinalIgnoreCase) ||
                        string.Equals(header.Key, "Content-Length", StringComparison.OrdinalIgnoreCase))
                        continue;

                    upstreamReq.Headers.TryAddWithoutValidation(header.Key, header.Value.ToArray());
                }

                if (!string.IsNullOrEmpty(requestBody))
                {
                    string mediaType = ctx.Request.ContentType?.Split(';')[0] ?? "application/json";
                    upstreamReq.Content = new StringContent(requestBody, Encoding.UTF8, mediaType);
                }

                using HttpResponseMessage upstreamResp = await _upstreamHttp.SendAsync(
                    upstreamReq, HttpCompletionOption.ResponseHeadersRead, ctx.RequestAborted);

                ctx.Response.StatusCode = (int)upstreamResp.StatusCode;
                foreach (var h in upstreamResp.Headers)
                {
                    if (!string.Equals(h.Key, "Transfer-Encoding", StringComparison.OrdinalIgnoreCase))
                        ctx.Response.Headers[h.Key] = h.Value.ToArray();
                }
                foreach (var h in upstreamResp.Content.Headers)
                {
                    if (!string.Equals(h.Key, "Transfer-Encoding", StringComparison.OrdinalIgnoreCase))
                        ctx.Response.Headers[h.Key] = h.Value.ToArray();
                }

                ctx.Response.Headers["X-AegisShield-Protected"] = "true";
                await upstreamResp.Content.CopyToAsync(ctx.Response.Body, ctx.RequestAborted);
            }
            catch (Exception ex)
            {
                ctx.Response.StatusCode = 502;
                await ctx.Response.WriteAsJsonAsync(new
                {
                    error = new
                    {
                        message = $"AegisShield passed inspection, but upstream LLM target '{targetUrl}' was unreachable: {ex.Message}",
                        type = "upstream_unreachable"
                    }
                });
            }
        }

        private void FinalizeInspection(AiFirewallInspectionResult result)
        {
            _store.RecordAiInspection(result);

            if (!result.Allowed || result.RedactedItems.Count > 0)
            {
                _store.AddAlert(new SecurityAlert
                {
                    Severity = !result.Allowed ? AlertSeverity.High : AlertSeverity.Medium,
                    Module = DefenseModule.AiFirewall,
                    Title = !result.Allowed
                        ? $"AI Firewall BLOCKED Prompt ({result.AppName})"
                        : $"AI Firewall Auto-Redacted Secrets ({result.AppName})",
                    Summary = string.Join(" | ", result.TriggeredRules.Concat(result.RedactedItems)),
                    Details = $"App: {result.AppName}\nAction: {result.Action}\nRisk Score: {result.RiskScore}/100\nEstimated Tokens: {result.EstimatedTokens}",
                    RecommendedAction = !result.Allowed
                        ? "Inspect the prompt or retrieved RAG document that triggered the injection/budget block."
                        : "Sensitive credentials were automatically stripped before leaving your machine."
                }, notifyDesktop: !result.Allowed);
            }
        }

        private void PruneWindows()
        {
            DateTime now = DateTime.UtcNow;
            while (_requestTimestamps.TryPeek(out DateTime ts) && (now - ts).TotalSeconds > 60)
            {
                _requestTimestamps.TryDequeue(out _);
            }
            while (_tokenLedger.TryPeek(out var item) && (now - item.Time).TotalHours >= 1)
            {
                _tokenLedger.TryDequeue(out _);
            }
        }

        private static bool HasInvisibleTagOrBidiSmuggling(string s, out string reason)
        {
            for (int i = 0; i < s.Length; i++)
            {
                int cp = char.IsSurrogatePair(s, i) ? char.ConvertToUtf32(s, i++) : s[i];
                // Unicode Plane 14 Tags U+E0000..U+E007F used for invisible LLM instruction smuggling
                if (cp >= 0xE0000 && cp <= 0xE007F)
                {
                    reason = "Invisible Unicode Tag Smuggling (Plane-14 U+E0000 hidden prompt payload)";
                    return true;
                }
                if ((cp >= 0x202A && cp <= 0x202E) || (cp >= 0x2066 && cp <= 0x2069))
                {
                    reason = "Unicode Bidirectional Override Prompt Obfuscation";
                    return true;
                }
            }
            reason = string.Empty;
            return false;
        }

        private static string StripInvisibleSmugglingChars(string s)
        {
            StringBuilder sb = new StringBuilder(s.Length);
            for (int i = 0; i < s.Length; i++)
            {
                if (char.IsSurrogatePair(s, i))
                {
                    int cp = char.ConvertToUtf32(s, i);
                    if (cp >= 0xE0000 && cp <= 0xE007F)
                    {
                        i++;
                        continue;
                    }
                    sb.Append(s[i]);
                    sb.Append(s[i + 1]);
                    i++;
                }
                else
                {
                    char c = s[i];
                    if ((c >= '\u202A' && c <= '\u202E') || (c >= '\u2066' && c <= '\u2069'))
                        continue;
                    sb.Append(c);
                }
            }
            return sb.ToString();
        }

        private static bool TryDecodeBase64Utf8(string candidate, out string decoded)
        {
            decoded = string.Empty;
            if (candidate.Length % 4 != 0)
                return false;

            try
            {
                byte[] bytes = Convert.FromBase64String(candidate);
                if (bytes.Length < 16)
                    return false;

                int printable = bytes.Count(b => (b >= 32 && b <= 126) || b == 9 || b == 10 || b == 13);
                if (printable < bytes.Length * 0.85)
                    return false;

                decoded = Encoding.UTF8.GetString(bytes);
                return true;
            }
            catch
            {
                return false;
            }
        }

        private static bool PassesLuhnCheck(string digits)
        {
            int sum = 0;
            bool alternate = false;
            for (int i = digits.Length - 1; i >= 0; i--)
            {
                int n = digits[i] - '0';
                if (alternate)
                {
                    n *= 2;
                    if (n > 9) n -= 9;
                }
                sum += n;
                alternate = !alternate;
            }
            return sum % 10 == 0;
        }
    }
}
