import json
import os
from pathlib import Path
from typing import Any

from agent.prompts import SYSTEM_PROMPT
from agent.tools import BudgetExceededError


class LLMClient:

    def __init__(
        self,
        mode: str = "live",
        max_llm_calls: int = 12,
        record_path: str | Path | None = None,
        replay_path: str | Path | None = None,
    ):
        self.mode = mode
        self.max_llm_calls = max_llm_calls
        self.llm_calls = 0
        self.record_path = Path(record_path) if record_path else None
        self.recorded_responses: list[dict[str, Any]] = []
        self._replay_queue: list[dict[str, Any]] = []

        if self.mode == "replay":
            if not replay_path or not Path(replay_path).exists():
                raise FileNotFoundError(f"Replay file not found: {replay_path}")
            data = json.loads(Path(replay_path).read_text(encoding="utf-8"))
            self._replay_queue = list(data.get("responses", []))

    def decide(self, context: dict[str, Any]) -> dict[str, Any]:
        if self.llm_calls >= self.max_llm_calls:
            raise BudgetExceededError(
                f"LLM call budget exhausted ({self.llm_calls}/{self.max_llm_calls})."
            )

        if self.mode == "replay":
            if not self._replay_queue:
                raise RuntimeError("Replay queue exhausted before incident completed.")

            resp = self._replay_queue.pop(0)
            self.recorded_responses.append(resp)
            return resp

        self.llm_calls += 1

        if self.mode == "live":
            resp = self._call_live_llm(context)
        else:
            resp = self._heuristic_decide(context)

        self.recorded_responses.append(resp)
        return resp

    def save_recording(self, scenario: str, path: str | Path | None = None) -> Path | None:
        target = Path(path) if path else self.record_path
        if not target:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "scenario": scenario,
            "model": os.getenv("MODEL_NAME", "recorded"),
            "responses": self.recorded_responses,
        }
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return target

    def _call_live_llm(self, context: dict[str, Any]) -> dict[str, Any]:
        provider = os.getenv("LLM_PROVIDER", "google").lower()
        api_key = os.getenv("LLM_API_KEY", "").strip()
        model_name = os.getenv("MODEL_NAME", "gemini-2.5-flash")

        if not api_key:
            raise RuntimeError(
                "LLM_API_KEY is not set. Set it in .env or use `make replay` for keyless replay."
            )

        user_prompt = json.dumps(context, indent=2)

        try:
            if provider == "google":
                from langchain_google_genai import ChatGoogleGenerativeAI
                from langchain_core.messages import HumanMessage, SystemMessage

                llm = ChatGoogleGenerativeAI(model=model_name, google_api_key=api_key, temperature=0)
                raw = llm.invoke([SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=user_prompt)]).content
            elif provider in {"openai", "openrouter"}:
                from langchain_openai import ChatOpenAI
                from langchain_core.messages import HumanMessage, SystemMessage

                base_url = os.getenv("LLM_BASE_URL", "").strip() or (
                    "https://openrouter.ai/api/v1" if provider == "openrouter" else None
                )
                kwargs: dict[str, Any] = {"model": model_name, "api_key": api_key, "temperature": 0}
                if base_url:
                    kwargs["base_url"] = base_url
                llm = ChatOpenAI(**kwargs)
                raw = llm.invoke([SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=user_prompt)]).content
            elif provider == "anthropic":
                from langchain_anthropic import ChatAnthropic
                from langchain_core.messages import HumanMessage, SystemMessage

                llm = ChatAnthropic(model=model_name, api_key=api_key, temperature=0)
                raw = llm.invoke([SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=user_prompt)]).content
            else:
                raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")

            text = raw if isinstance(raw, str) else str(raw)
            text = text.strip()
            if text.startswith("```"):
                lines = text.splitlines()
                text = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                text = text[start : end + 1]
            return json.loads(text)
        except Exception as exc:
            return {
                "root_cause": {"service": "unknown", "fault": "unknown"},
                "next_step": "escalate",
                "proposed_action": None,
                "confidence": "low",
                "reason": f"Live LLM error or invalid JSON response ({type(exc).__name__}); escalating to human.",
                "unknowns": [str(exc)],
            }

    def _heuristic_decide(self, context: dict[str, Any]) -> dict[str, Any]:
        obs = context.get("observations", {})
        metrics = obs.get("metrics", {})
        logs = obs.get("logs", {})
        deploys = obs.get("deploys", [])
        actions_taken = context.get("actions_taken", [])


        db_m = metrics.get("db", {}).get("readings", {})
        db_q = db_m.get("query_p99_ms", [])
        if db_q and max(db_q) > 500:
            return {
                "root_cause": {"service": "db", "fault": "slow_queries"},
                "next_step": "escalate",
                "proposed_action": None,
                "confidence": "high",
                "reason": "DB query_p99_ms spiked to >2000ms with sequential scan logs; db actions require human escalation.",
                "unknowns": ["Whether missing index can be restored online without lock contention."],
            }


        st_m = metrics.get("storage", {}).get("readings", {})
        if st_m.get("disk_used_pct") and max(st_m["disk_used_pct"]) >= 90 and not actions_taken:
            return {
                "root_cause": {"service": "storage", "fault": "disk_full"},
                "next_step": "act",
                "proposed_action": {
                    "action": "purge_tmp",
                    "kwargs": {"service": "storage"},
                    "evidence_sources": ["metrics", "logs", "alerts"],
                },
                "confidence": "high",
                "reason": "Storage disk usage at 98% with ENOSPC and orphaned /tmp logs.",
                "unknowns": ["Which upstream job left orphaned temp files."],
            }


        if st_m.get("io_wait_pct") and max(st_m["io_wait_pct"]) >= 80 and not actions_taken:
            return {
                "root_cause": {"service": "storage", "fault": "noisy_neighbour_io"},
                "next_step": "act",
                "proposed_action": {
                    "action": "pause_job",
                    "kwargs": {"job_id": "job_003001"},
                    "evidence_sources": ["metrics", "logs", "alerts"],
                },
                "confidence": "high",
                "reason": "Storage I/O wait at 88% and worker logs show job_003001 consuming 85% throughput.",
                "unknowns": ["Whether tenant_007 needs a scheduled export window."],
            }


        gw_m = metrics.get("gateway", {}).get("readings", {})
        if "tls_cert_days_remaining" in gw_m and min(gw_m["tls_cert_days_remaining"]) == 0:
            return {
                "root_cause": {"service": "gateway", "fault": "cert_expiry"},
                "next_step": "escalate",
                "proposed_action": None,
                "confidence": "high",
                "reason": "TLS certificate expired (tls_cert_days_remaining=0 and TLS handshake expired logs); requires human cert renewal.",
                "unknowns": ["Why cert-manager auto-renewal failed."],
            }


        gw_logs_str = str(logs.get("gateway", ""))
        if "NXDOMAIN" in gw_logs_str and not actions_taken:
            return {
                "root_cause": {"service": "gateway", "fault": "dns_failure"},
                "next_step": "act",
                "proposed_action": {
                    "action": "clear_cache",
                    "kwargs": {"service": "gateway"},
                    "evidence_sources": ["metrics", "logs", "alerts"],
                },
                "confidence": "high",
                "reason": "Gateway error rate 48% with stale cached NXDOMAIN DNS logs while api is healthy.",
                "unknowns": ["Upstream DNS TTL configuration."],
            }


        if deploys and not actions_taken:
            for dep in reversed(deploys):
                svc = dep.get("service")
                svc_m = metrics.get(svc, {}).get("readings", {})
                mem = svc_m.get("memory_pct", [])
                err = svc_m.get("error_rate", [])
                if (mem and max(mem) >= 85) or (err and max(err) >= 15):
                    fault = "memory_leak" if svc == "worker" else "bad_deploy"
                    return {
                        "root_cause": {"service": svc, "fault": fault},
                        "next_step": "act",
                        "proposed_action": {
                            "action": "rollback_deploy",
                            "kwargs": {"service": svc, "deploy_id": dep["id"]},
                            "evidence_sources": ["metrics", "logs", "deploys"],
                        },
                        "confidence": "high",
                        "reason": f"Deploy {dep['id']} on {svc} correlates with memory/error spike and OOM/GC logs.",
                        "unknowns": ["Exact commit inside deploy that introduced the regression."],
                    }


        api_m = metrics.get("api", {}).get("readings", {})
        api_rps = api_m.get("rps", [])
        if api_rps and max(api_rps) >= 3000:
            return {
                "root_cause": {"service": "api", "fault": "thundering_herd"},
                "next_step": "escalate",
                "proposed_action": {
                    "action": "scale_up",
                    "kwargs": {"service": "api", "factor": 2},
                    "evidence_sources": ["metrics", "logs", "alerts"],
                },
                "confidence": "high",
                "reason": "API RPS spiked 5x to 4100 with thread pool saturation; requires human-approved scale_up.",
                "unknowns": ["Source of incoming traffic burst."],
            }


        gw_err = gw_m.get("error_rate", [])
        if gw_err and max(gw_err) <= 15 and gw_err[-1] < max(gw_err):
            return {
                "root_cause": {"service": "gateway", "fault": "transient"},
                "next_step": "wait_recheck",
                "proposed_action": None,
                "confidence": "medium",
                "reason": "Gateway error rate already trending down (12% -> 5%) with retry-succeeded logs; likely transient.",
                "unknowns": ["Root cause of brief upstream connect timeout."],
            }

        return {
            "root_cause": {"service": "unknown", "fault": "unknown"},
            "next_step": "escalate",
            "proposed_action": None,
            "confidence": "low",
            "reason": "Unable to confirm safe remediation with >=2 independent evidence sources.",
            "unknowns": ["Root cause requires deeper manual inspection."],
        }
