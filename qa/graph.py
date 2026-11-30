from typing import TypedDict
from qa.retriever import get_retrievers
from qa.llm import complete
from langgraph.types import interrupt, Command
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from qa.gates import scan_injection, should_abstain, ensure_disclaimer, verify_quotes



class State(TypedDict):
    question: str
    chunks: list[dict]
    draft: str
    citations: list[str]
    status: str
    answer: str
    gates: list[dict]

def build_my_prompt(question: str, chunks : list[dict]) -> str:
    lines = sorted(chunks, key = lambda c: (c["patient_id"], c["week"] or 0))
    contx = "\n".join(
        f"[{c['patient_id']}/week={c['week']}/{c['kind']}] [{c['text']}]" for c in lines
    )
    prompt =(
            "Answer only from this chart, Cite as [patient_id/week/kind] if not in the sources say you don't know "
            f"\n Sources : \n{contx}\n\n Question: {question}"
            )
    return prompt

def make_graph(retriever = None):
    retriever = retriever or get_retrievers()

    # async def retrieve(state : State):
    #     return {"chunks" : await retriever(state["question"], k=3)}
    async def retrieve(state: State):
        chunks = await retriever(state["question"], k=3)
        gates, scanned_chunks = [] , []
        for c in chunks:
            verdictv = scan_injection(c.get("text", ""))
            gates.append({"gate": "injection", **verdictv})
            if verdictv["passed"]:
                scanned_chunks.append(c)
        s = scanned_chunks[0].get("similarity") if scanned_chunks else None
        abstained = should_abstain(s)
        gates.append({"gate": "abstain", "passed": not abstained,
                      "reason": f"top_similarity={s}"})
        if abstained: 
                return {"chunks": scanned_chunks, "gates": gates, "status": "abstained", "answer": ensure_disclaimer("I don't know , sufficient data was not retriveved for a conclusion.")}
        return {"chunks": scanned_chunks, "gates": gates}



    # async def draft(state: State):
    #     return {
    #         "draft": complete(build_my_prompt(state["question"], state["chunks"])),
    #         "citations": [f"{c['patient_id']}/w{c['week']}/{c['kind']}" for c in state["chunks"]],}

    async def draft(state: State):
        text = complete(build_my_prompt(state["question"], state["chunks"]))
        citations = [f"{c['patient_id']}/w{c['week']}/{c['kind']}"
                     for c in state["chunks"]]
        v = verify_quotes(text, state["chunks"])
        gates = state.get("gates", []) + [{"gate": "quote", **v}]
        if not v["passed"]:
            return {"draft": text, "citations": citations, "gates": gates,
                    "status": "failed_verification",
                    "answer": ensure_disclaimer(f"Blocked by verifier: {v['reason']}")}
        return {"draft": text, "citations": citations, "gates": gates,
                "status": "verified"}


    # async def approve(state: State):
    #     decision = interrupt({"draft": state["draft"], "citations": state["citations"]})
    #     if not decision.get("approved"):
    #         return {"status" : "rejected", "answer" :"Rejected by a human"}
    #     return {"status": "approved", "answer": decision.get("edits") or state["draft"]}

    async def approve(state: State):
        decision = interrupt({"draft": state["draft"], "citations": state["citations"]})
        if not decision.get("approved"):
            return {"status": "rejected",
                    "answer": ensure_disclaimer("Rejected by a human")}
        answer = decision.get("edits") or state["draft"]
        return {"status": "approved", "answer": ensure_disclaimer(answer)}

    def route_after_retrieve(state: State):
        return "END" if state.get("status") == "abstained" else "draft"

    def route_after_draft(state: State):
        return "END" if state.get("status") == "failed_verification" else "approve"

    sg = StateGraph(State)
    sg.add_node("retrieve", retrieve)
    sg.add_node("draft", draft)
    sg.add_node("approve", approve)
    sg.set_entry_point("retrieve")
    sg.add_conditional_edges("retrieve", route_after_retrieve,{"END": END, "draft":"draft"}) #ending it if abstained
    sg.add_conditional_edges("draft", route_after_draft,{"END": END, "approve":"approve"}) # ending it if failed verification
    sg.add_edge("approve", END)
    return sg.compile(checkpointer=MemorySaver())




