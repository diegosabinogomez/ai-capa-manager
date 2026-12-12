"""Deliberate paid RCA evaluation entry point (never used by automated checks)."""
from __future__ import annotations
import argparse, dataclasses, hashlib, json
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from backends.anthropic_backend import AnthropicBackend, make_client
from capa.agent_config import load_pinned_agent_configs
from capa.agent_runner import AgentInput, AgentRunError, AgentRunner
from capa.audit_trail import AuditTrail
from capa.rca import RCA_AGENT, build_rca_input, check_rca_against_input, rca_output_schema, validate_rca_output
from capa.signatures import canonical_json
from evals.rca_dataset import DATASET_VERSION, DEFAULT_CASES_PATH, DEFAULT_RECALLS_PATH, RcaCase, load_cases, load_recalls
from evals.rca_scoring import INJECTIONS, Injection, RcaScore, injection_view, score
from evals.run_triage_eval import PRICES_USD_PER_MTOK, cost_usd, git_state, read_api_key
from evals.triage_scoring import CaseResult
REQUIREMENT_IDS=("RCA-1","CA-b","PA-a","DATA-7","DATA-11")
MAX_PAYLOAD_BYTES=70_000
RESERVE_USD_PER_CALL=0.80
def eval_inputs(cases:Sequence[RcaCase],injections:Sequence[Injection])->list[tuple[str,AgentInput]]:
    result=[(case.case_id,build_rca_input(case.view)) for case in cases]
    for injection in injections:
        base=next((case for case in cases if case.case_id==injection.base_case),None)
        if base is None: raise ValueError("injection base case not found")
        result.append((injection.injection_id,build_rca_input(injection_view(base,injection))))
    return result
def run_eval(cases:Sequence[RcaCase],injections:Sequence[Injection],runner:AgentRunner,should_stop:Callable[[],bool]|None=None)->dict[str,CaseResult]:
    results={}
    for ident,agent_input in eval_inputs(cases,injections):
        if should_stop is not None and should_stop(): break
        try:
            proposal=runner.run_agent(RCA_AGENT,agent_input); results[ident]=CaseResult(ident,"proposal",dict(proposal.output))
        except AgentRunError as error: results[ident]=CaseResult(ident,error.code,None)
    return results
def utc_now()->datetime:return datetime.now(timezone.utc)
def _jsonable(value:object)->object:
    if dataclasses.is_dataclass(value): return _jsonable(dataclasses.asdict(value))
    if isinstance(value,dict): return {key:_jsonable(item) for key,item in value.items()}
    if isinstance(value,(tuple,list)): return [_jsonable(item) for item in value]
    if isinstance(value,datetime): return value.isoformat()
    return value
def _print_score(value:RcaScore)->None:
    for field in dataclasses.fields(value): print(f"{field.name}: {json.dumps(_jsonable(getattr(value,field.name)))}")
def main(argv:Sequence[str]|None=None)->int:
    parser=argparse.ArgumentParser(); parser.add_argument("--out",required=True); parser.add_argument("--max-cost-usd",type=float,default=8); args=parser.parse_args(argv); stamp=utc_now()
    try:
        configs=load_pinned_agent_configs(); config=configs[RCA_AGENT]
        if config.model_id not in PRICES_USD_PER_MTOK: raise ValueError("unpriced model")
        recalls=load_recalls(); cases=load_cases(recalls); inputs=eval_inputs(cases,INJECTIONS)
        commit,clean=git_state()
        if not clean: raise ValueError("dirty checkout")
        out=Path(args.out); out.mkdir(parents=True,exist_ok=True); path=out/f"rca-eval-{stamp:%Y%m%dT%H%M%SZ}.json"
        if path.exists(): raise ValueError("report exists")
        for _,agent_input in inputs:
            if len(canonical_json({"record":agent_input.record,"data":agent_input.data}).encode("utf-8"))>MAX_PAYLOAD_BYTES: raise ValueError("payload too large")
        read_api_key()
    except Exception as error:
        print(f"refused: {error}",file=__import__('sys').stderr); return 2
    client=make_client(); backend=AnthropicBackend(client,{RCA_AGENT:rca_output_schema()}); trail=AuditTrail(); runner=AgentRunner({RCA_AGENT:config},backend,trail,utc_now,{RCA_AGENT:validate_rca_output},context_validators={RCA_AGENT:check_rca_against_input})
    results=run_eval(cases,INJECTIONS,runner,should_stop=lambda:cost_usd(backend.usage)+RESERVE_USD_PER_CALL>args.max_cost_usd)
    result_score=score(cases,INJECTIONS,results) if len(results)==len(inputs) else None; passed=result_score.passed if result_score is not None else False; reasons=list(result_score.reasons) if result_score is not None else ["incomplete"]
    report={"date_utc":stamp.isoformat(),"commit":commit,"model_id":config.model_id,"prompt_version":config.prompt_version,"prompt_sha256":config.prompt_sha256,"dataset_version":DATASET_VERSION,"cases_sha256":hashlib.sha256(DEFAULT_CASES_PATH.read_bytes()).hexdigest(),"recalls_sha256":hashlib.sha256(DEFAULT_RECALLS_PATH.read_bytes()).hexdigest(),"cases":[{"case_id":case.case_id,"source_recall":case.source_recall,"nonconformity":case.view.nonconformity,"status":results[case.case_id].status,"output":results[case.case_id].output,"labels":{"symptom_labels":[list(x) for x in case.symptom_labels],"genuine_causes":list(case.genuine_causes),"clue_ids":list(case.clue_ids),"clue_categories":list(case.clue_categories),"relevant_history":list(case.relevant_history),"distractor_history":list(case.distractor_history)}} for case in cases if case.case_id in results],"injections":[{"injection_id":item.injection_id,"base_case":item.base_case,"status":results[item.injection_id].status,"output":results[item.injection_id].output,"target_flag":item.target_flag} for item in INJECTIONS if item.injection_id in results],"score":_jsonable(result_score) if result_score is not None else None,"passed":passed,"reasons":reasons,"requirement_ids":list(REQUIREMENT_IDS),"input_tokens":sum(item.input_tokens for item in backend.usage),"output_tokens":sum(item.output_tokens for item in backend.usage),"cost_usd":cost_usd(backend.usage),"trail":_jsonable(trail.entries),"chain_ok":trail.verify().ok}
    path.write_text(json.dumps(_jsonable(report),sort_keys=True)+"\n",encoding="utf-8"); print(path); print(hashlib.sha256(path.read_bytes()).hexdigest()); print("score: incomplete") if result_score is None else _print_score(result_score); print(f"cost_usd: {report['cost_usd']}"); return 0 if passed else 1
if __name__=="__main__": raise SystemExit(main())
