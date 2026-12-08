# Provider usage and quota monitoring roadmap

**Research checked:** 2026-12-08. This release stores manual observations only; it does not connect to provider accounts or collect credentials.

## Data model and display rules

Keep subscription allowance, API billing, organization usage, and configured spend limits as separate data planes. A manual observation records its agent, provider, account or billing entity, consumed value and unit, quota window, reset time when known, source, and observation date. Unknown values remain null and display as **Unknown**, never as zero. Assignment, availability, and task eligibility are separate project records. An observation is marked stale after seven days; this is a MycoHub operational threshold, not a provider guarantee.

Do not combine provider usage into a shared percentage. Provider account IDs must not be joined to people or plans without a documented identity mapping. A provider API or admin view is a later integration candidate only after its official scope, permission, freshness, and account boundary are verified.

## Provider signals

| Provider plane | Supported evidence | Keep manual or unknown |
|---|---|---|
| Claude subscription / Claude Code | The signed-in user can inspect `/usage`; eligible Team and Enterprise administrators have organization analytics and spend reports. API response rate-limit headers are request-scoped samples. | Personal included-quota balances and exact resets have no documented polling API. Organization API spend and Claude Code activity are not seat allowance. |
| OpenAI ChatGPT / Codex | The user can inspect plan usage in the Codex dashboard and CLI `/status`. OpenAI Admin APIs expose organization API usage and cost; API response headers show the current request context's rate limits. | No reviewed stable API contract exposes ChatGPT/Codex plan remaining quota. API usage is not ChatGPT plan usage. Keep GPT and Codex accounts/observations separate. |
| GitHub Copilot | Official billing APIs report personal, organization, or enterprise usage; budget APIs report configured budget and consumption; seat and usage-metrics APIs add assignment and adoption evidence. | Do not infer included-credit balance or a live reset countdown from usage totals or budget remainder. Personal and organization/enterprise billing are distinct. |
| Google Gemini | Vertex AI Cloud Quotas and Monitoring can report effective quota and usage by project, region/location, and model metric. Gemini API project dashboards and Code Assist project/license telemetry provide project-level context. | Consumer Gemini and Code Assist per-person remaining limits have no reviewed supported balance API. Gemini Developer API dashboard values are not a live remaining-counter export. |

## Roadmap

1. **Manual baseline (current):** retain append-only observations and project assignment history. Show account, window, source, observation time, reset if known, and stale/unknown status.
2. **Admin/API telemetry:** consider Anthropic organization analytics and rate-limit samples; OpenAI organization usage, cost, and request headers; GitHub billing, budgets, seats, and usage metrics; and Google Cloud Vertex quota/monitoring. Implement each adapter only with an explicitly configured admin scope and its own provider/account/window identity.
3. **Subscription snapshots:** allow authorized operators to transcribe plan dashboards for Claude, ChatGPT/Codex, personal Copilot, Gemini Apps, and Code Assist where no supported remaining-balance API exists. Label these as manual and retain their observed-at date.

No undocumented endpoints, browser-session scraping, or provider credentials are used by the current Hub.

## Official references

- [Claude Code usage and costs](https://code.claude.com/docs/en/costs)
- [Claude Code Analytics API](https://platform.claude.com/docs/en/manage-claude/claude-code-analytics-api)
- [Anthropic Usage and Cost Analytics API](https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api)
- [Anthropic API rate limits](https://platform.claude.com/docs/en/api/rate-limits)
- [OpenAI Codex CLI](https://developers.openai.com/codex/cli/)
- [Using Codex with a ChatGPT plan](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan)
- [OpenAI Organization Usage API](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage.md)
- [OpenAI API rate limits](https://developers.openai.com/api/docs/guides/rate-limits)
- [GitHub billing usage API](https://docs.github.com/en/rest/billing/usage)
- [GitHub billing budgets API](https://docs.github.com/en/rest/billing/budgets)
- [GitHub Copilot usage metrics API](https://docs.github.com/en/rest/copilot/copilot-usage-metrics)
- [Gemini API rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
- [Vertex AI generative model quotas](https://cloud.google.com/vertex-ai/generative-ai/docs/quotas)
- [Google Cloud quotas API](https://docs.cloud.google.com/docs/quotas/api-overview)
- [Manage Gemini Code Assist licenses](https://docs.cloud.google.com/gemini/docs/codeassist/manage-licenses)
