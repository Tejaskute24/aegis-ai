"""Planner agent with hard RAG citation subset and inventory clamp guardrails."""

from __future__ import annotations

import json
from typing import Any

from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.db.repo import Repository
from app.prompts import load_prompt
from app.schemas.models import PlanOut, PlanStep, PlanStepResource
from app.security.sanitize import wrap
from app.services.llm import LLMService
from app.services.rag import RagService


def apply_plan_guardrails(
    plan_out: PlanOut,
    retrieved_chunks: dict[str, dict[str, Any]],
    inventory_by_type: dict[str, int],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Post-validate LLM plan:

    1. Drop any step whose citation_ids are empty or not in retrieved_chunks.
    2. Clamp requested resource quantities to available inventory; record surplus in shortages[].
    3. Build plan_citations rows strictly from DB chunk data (never raw LLM text).
    """
    remaining = dict(inventory_by_type)
    clean_steps: list[dict[str, Any]] = []
    shortages: list[dict[str, Any]] = []
    cited_ids: list[str] = []

    for step in plan_out.steps:
        valid_cits = [cid for cid in step.citation_ids if cid in retrieved_chunks]
        if not valid_cits:
            continue

        clamped_resources: list[dict[str, Any]] = []
        for req in step.resources:
            avail = max(0, remaining.get(req.type, 0))
            allocated = min(req.quantity, avail)
            if allocated > 0:
                clamped_resources.append({"type": req.type, "quantity": allocated})
                remaining[req.type] = avail - allocated
            if req.quantity > allocated:
                shortages.append(
                    {
                        "step": step.step,
                        "type": req.type,
                        "requested": req.quantity,
                        "allocated": allocated,
                        "shortage": req.quantity - allocated,
                    }
                )

        cited_ids.extend(valid_cits)
        clean_steps.append(
            {
                "step": len(clean_steps) + 1,
                "action": step.action,
                "citation_ids": list(dict.fromkeys(valid_cits)),
                "resources": clamped_resources,
            }
        )

    plan_citations = [
        {
            "chunk_id": cid,
            "doc_name": str(retrieved_chunks[cid]["doc_name"]),
            "page": int(retrieved_chunks[cid]["page"]),
            "snippet": str(retrieved_chunks[cid]["text"])[:300],
        }
        for cid in dict.fromkeys(cited_ids)
    ]

    plan_json = {
        "summary": plan_out.summary,
        "steps": clean_steps,
    }
    return plan_json, shortages, plan_citations


class PlannerAgent:
    """Drafts citation-grounded, inventory-aware plans (always saved pending)."""

    def __init__(
        self,
        settings: Settings,
        repo: Repository,
        rag: RagService,
        llm: LLMService,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.rag = rag
        self.llm = llm

    async def draft_plan(
        self,
        incident: dict[str, Any],
        created_by: str | None = None,
    ) -> dict[str, Any]:
        hazard = str(incident.get("hazard_type", "other"))
        location = str(incident.get("location_name") or "reported area")
        query = f"{hazard} emergency response protocol evacuation rescue resources"

        chunks, best_sim = await self.rag.aretrieve(query, k=6)
        unverified_flag = incident.get("verification") != "verified"

        if not chunks or best_sim < self.settings.rag_min_similarity:
            await run_in_threadpool(
                self.repo.insert_protocol_gap,
                query=query,
                best_similarity=best_sim,
                incident_id=str(incident["id"]),
            )
            return await run_in_threadpool(
                self.repo.insert_plan,
                payload={
                    "incident_id": str(incident["id"]),
                    "status": "no_protocol_found",
                    "approved": False,
                    "plan": {"summary": "No matching protocol found.", "steps": []},
                    "shortages": [],
                    "unverified_flag": unverified_flag,
                    "created_by": created_by,
                },
                citations=[],
            )

        chunk_map = {str(c["id"]): c for c in chunks}
        resources = await run_in_threadpool(self.repo.list_resources)
        inventory_by_type: dict[str, int] = {}
        for r in resources:
            rtype = str(r["type"])
            inventory_by_type[rtype] = inventory_by_type.get(rtype, 0) + int(r.get("quantity", 0))

        # Fix 13: subtract quantities reserved by already-approved plans
        for approved_plan in await run_in_threadpool(self.repo.list_approved_plans):
            for step in (approved_plan.get("plan") or {}).get("steps", []):
                for res in step.get("resources", []):
                    rtype = str(res.get("type", ""))
                    if rtype in inventory_by_type:
                        inventory_by_type[rtype] = max(
                            0, inventory_by_type[rtype] - int(res.get("quantity", 0))
                        )

        chunk_xml = "\n".join(
            f'<protocol_chunk id="{c["id"]}" doc="{c["doc_name"]}" page="{c["page"]}">\n'
            f"{c['text'][:600]}\n</protocol_chunk>"
            for c in chunks
        )
        inv_xml = wrap("inventory", json.dumps(inventory_by_type))
        inc_xml = wrap(
            "incident",
            json.dumps(
                {
                    "hazard_type": hazard,
                    "location_name": location,
                    "severity": incident.get("severity"),
                    "verification": incident.get("verification"),
                    "people_at_risk": incident.get("people_at_risk", 0),
                }
            ),
        )

        # Deterministic safe fallback grounded directly in the top retrieved chunk
        first_chunk_id = str(chunks[0]["id"])
        fallback_resources: list[PlanStepResource] = []
        if hazard == "flood" and "boat" in inventory_by_type:
            fallback_resources.append(
                PlanStepResource(type="boat", quantity=min(2, max(1, inventory_by_type["boat"])))
            )
        fallback = PlanOut(
            summary=f"Draft response plan for {hazard} at {location} pending commander approval.",
            steps=[
                PlanStep(
                    step=1,
                    action=f"Follow retrieved protocol guidance: {str(chunks[0]['text'])[:220]}",
                    citation_ids=[first_chunk_id],
                    resources=fallback_resources,
                )
            ],
        )

        plan_out, _ = await self.llm.call_json(
            system=load_prompt(
                "planner.txt",
                "Draft a response plan using ONLY <protocol_chunk> and <inventory>.",
            ),
            user=f"{inc_xml}\n\n{inv_xml}\n\n{chunk_xml}",
            schema=PlanOut,
            fallback=fallback,
        )

        plan_json, shortages, citations = apply_plan_guardrails(
            plan_out=plan_out,
            retrieved_chunks=chunk_map,
            inventory_by_type=inventory_by_type,
        )

        status = "pending" if plan_json["steps"] else "no_protocol_found"
        return await run_in_threadpool(
            self.repo.insert_plan,
            payload={
                "incident_id": str(incident["id"]),
                "status": status,
                "approved": False,
                "plan": plan_json,
                "shortages": shortages,
                "unverified_flag": unverified_flag,
                "created_by": created_by,
            },
            citations=citations,
        )
