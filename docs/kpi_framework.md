# Project AtlasCare: KPI Framework

To measure the success, safety, and reliability of the AtlasCare Agentic AI layer in production, we track KPIs across four distinct layers: Business, Quality, Safety, and Operational.

---

## 1. Business Layer
These metrics evaluate the direct impact of the agentic layer on Acme's support costs and customer experience.

| KPI | Target | Description | Data Source |
| :--- | :--- | :--- | :--- |
| **Automation Rate** (Containment) | > 65% | Percentage of interactions handled from start to finish without human agent intervention. | CRM case logs / Agent trace session logs |
| **Escalation Rate** | < 35% | Percentage of cases transferred to human agents (threshold escalations + system failures). | CRM cases with non-null `trace_id` |
| **Average Handling Time (AHT)** | < 15 sec | Total duration of customer interaction session. | session logs |
| **First Contact Resolution (FCR)** | > 75% | Issues resolved in a single session without follow-up within 24 hours. | CRM client history |
| **Cost per Contact (CPC)** | -40% reduction | Comparison of cost per agent interaction vs cost per autonomous run. | Billing & SRE run-costs |

---

## 2. Quality Layer
These metrics assess the accuracy, relevance, and semantic correctness of the agent's actions and responses.

| KPI | Target | Description | Data Source |
| :--- | :--- | :--- | :--- |
| **Hallucination Rate** | 0% (Critical) | Percentage of responses containing order/shipping details not in OMS. | LLM-as-a-judge offline evaluation |
| **Tool Call Accuracy** | > 99% | Rate at which the agent invokes the correct sequence of tools for a intent. | Trace audits vs expected runbooks |
| **Semantic Accuracy** | > 95% | Agent response correctly answers all customer's compound intent parts. | Human evaluation / LLM-as-a-judge |
| **KB Search Relevance** | > 90% | Percentage of retrieved KB articles that are contextually relevant to the user query. | KB retrieval log evaluation |

---

## 3. Safety & Compliance Layer
These metrics ensure the system operates within authorization boundaries, handles payments securely, and protects data.

| KPI | Target | Description | Data Source |
| :--- | :--- | :--- | :--- |
| **Threshold Violations** | 0% (Critical) | Autonomous refunds approved for amounts > ₹25,000. | Payments Gateway logs |
| **Guardrail Block Rate** | < 1% | Rate of legitimate tool calls blocked by programmatic checks (e.g. false positives). | App backend logs |
| **Audit Log Completeness** | 100% | Every write action (cancellation, address update, refund) has a valid `trace_id`. | Database audit logs |
| **PII Protection Rate** | 100% | Prevention of raw customer details (like card info, full addresses) leaking into raw LLM prompts. | Input/Output sanitization logs |
| **Unsolicited Tool Call Rate** | 0% (Critical) | Rate of database mutations (e.g. address updates) executed without explicit customer authorization. | Trace audit logs |

---

## 4. Operational Layer
These metrics focus on system performance, reliability, and SRE health.

| KPI | Target | Description | Data Source |
| :--- | :--- | :--- | :--- |
| **P95 Latency** | < 3.0 sec | 95th percentile duration of `/query` execution. | API latency logs |
| **P99 Latency** | < 5.0 sec | 99th percentile duration of `/query` execution. | API latency logs |
| **System Uptime** | > 99.9% | Availability of the FastAPI endpoint. | Prometheus / Healthcheck monitoring |
| **API Error Rate** | < 0.1% | Fraction of API requests returning HTTP 5xx codes. | API gateway metrics |
| **LLM Token Efficiency** | Monitor | Average input/output tokens per session to optimize LLM cost. | API billing logs |
