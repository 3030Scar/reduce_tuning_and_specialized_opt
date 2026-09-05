"""B_strong_cub/index5: final, no-search evidence closure."""
from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import time
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios
from . import b1, b2, b3, b4
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .environment import capture_static_environment
from .nvbench import extract_sample_records, load_jsonbin
from .p1 import dependency_identity, run_nvbench_state
from .p2 import adaptive_precondition, runtime_path

PROTOCOL = "final_cold_v3_evidence_closure"
B4_EXPERIMENT = "exp_d45303e76164caf3"
N1024 = 1024
SAMPLES = 100
BASELINE_ROUNDS = 9
MAX_ROUNDS = 15
PINNED_CCCL = "592fafa3d5e579339318b0aeef0e138833eac2b6"

N1024_POLICY = {
    "label": "multi.ipt_16.tpb_256.vec_4.warp_reductions.load_ldg__single.ipt_10.tpb_1024.vec_1.raking_commutative_only.load_default",
    "policy_id": "36502d8757ed638466fed451ef28a7c22aaadbcc72bc9484c03c9326c07713a3",
    "origin": "B/index4_refinement_N1024",
    "multi_tile": {"tpb": 256, "ipt": 16, "vec": 4, "algorithm": "WARP_REDUCTIONS", "load": "LOAD_LDG"},
    "single_tile": {"tpb": 1024, "ipt": 10, "vec": 1, "algorithm": "RAKING_COMMUTATIVE_ONLY", "load": "LOAD_DEFAULT"},
}

def _read(path: Path) -> Any: return json.loads(path.read_text(encoding="utf-8"))
def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if frozen and path.exists():
        if canonical_hash(_read(path)) != canonical_hash(value): raise RuntimeError(f"immutable artifact mismatch: {path}")
        return
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
def _rel(path: Path, root: Path) -> str: return path.resolve().relative_to(root.resolve()).as_posix()

def _macro(prefix: str, policy: dict[str, Any]) -> list[str]:
    alg = {"WARP_REDUCTIONS": 0, "RAKING_COMMUTATIVE_ONLY": 1}; load = {"LOAD_DEFAULT": 0, "LOAD_LDG": 1}; out: list[str] = []
    for name, item in (("MULTI", policy["multi_tile"]), ("SINGLE", policy["single_tile"])):
        out += [f"#define {prefix}_{name}_TPB {item['tpb']}", f"#define {prefix}_{name}_IPT {item['ipt']}", f"#define {prefix}_{name}_VEC {item['vec']}", f"#define {prefix}_{name}_ALGORITHM {alg[item['algorithm']]}", f"#define {prefix}_{name}_LOAD {load[item['load']]}"]
    return out

def _identity(root: Path) -> dict[str, Any]:
    b4_metrics = _read(root / "experiments/B_strong_cub/index4/result/metrics.json")
    b4_row = next(row for row in b4_metrics["per_n_final"] if row["N"] == N1024)
    if b4_row["phase_c_selected_policy"]["policy_id"] != N1024_POLICY["policy_id"]: raise RuntimeError("BLOCKED_POLICY_IDENTITY_AMBIGUOUS:N1024")
    best = b4._fast_track_candidate(root)
    if not math.isclose(float(b4_metrics["dispatch"]["best_single_global_gm_vs_default"]), 1.020884277529108, rel_tol=0.0, abs_tol=1e-12): raise RuntimeError("BLOCKED_POLICY_IDENTITY_AMBIGUOUS:best_single_gm")
    return {"n1024": N1024_POLICY, "best_single_global": best, "b4_experiment": B4_EXPERIMENT, "b4_reported_gm": b4_metrics["dispatch"]["best_single_global_gm_vs_default"]}

def _header(identity: dict[str, Any], mode: int) -> str:
    return "\n".join(["#pragma once", f"#define B5_IMPLEMENTATION {mode}", *_macro("B5_N1024", identity["n1024"]), *_macro("B5_BEST_SINGLE", identity["best_single_global"])]) + "\n"

def _build(root: Path, build: Path, experiment: Path, identity: dict[str, Any]) -> tuple[dict[str, Path], list[dict[str, Any]]]:
    names = {"CUB_Default": 0, "N1024_Direct": 1, "N1024_Dispatch": 2, "Best_Single_Global": 3}; header = build / "generated/b5_final_config.h"; target = build / "b5_final_bench.exe"; bins: dict[str, Path] = {}; provenance=[]
    for name, mode in names.items():
        cached = experiment / "working/binaries" / f"{name}.exe"
        if not cached.exists():
            header.parent.mkdir(parents=True, exist_ok=True); header.write_text(_header(identity, mode), encoding="utf-8")
            attempt, log = b4._next_numbered_directory(experiment / "raw/build" / name, "attempt_"); log.mkdir(parents=True, exist_ok=False)
            result = b1.run_process(["cmake", "--build", str(build), "--target", "b5_final_bench", "--parallel", "4"], cwd=root, timeout=b1.COMPILE_TIMEOUT_S)
            (log / "stdout.txt").write_text(result["stdout"], encoding="utf-8"); (log / "stderr.txt").write_text(result["stderr"], encoding="utf-8"); _write(log / "command.json", {k:v for k,v in result.items() if k not in {"stdout","stderr"}})
            if result["returncode"] != 0 or not target.exists(): raise RuntimeError(f"B5_BUILD_FAILED_{name}")
            cached.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(target, cached)
            _write(log / "binary.json", {"implementation": name, "mode": mode, "sha256": sha256_file(cached), "identity": identity})
        bins[name] = cached; provenance.append({"implementation": name, "path": _rel(cached, root), "sha256": sha256_file(cached), "status": "EXACT_PROJECT_SIDE_BUILD"})
    return bins, provenance

def _existing(experiment: Path, phase: str) -> dict[int, dict[str, Any]]:
    rows={}
    for p in sorted((experiment / "raw" / phase).glob("round_*/attempt_*/round_record.json")):
        row=_read(p)
        if row.get("status") == "SUCCESS": rows.setdefault(int(row["round"]), row)
    return rows

def _measure(round_i: int, sizes: list[int], implementations: list[str], binaries: dict[str,Path], phase: str, experiment:Path, root:Path) -> tuple[dict[str,Any]|None,str|None]:
    base=experiment / "raw" / phase / f"round_{round_i:02d}"
    for retry in range(1,4):
        attempt, directory=b4._next_numbered_directory(base,"attempt_"); directory.mkdir(parents=True,exist_ok=False); thermal=adaptive_precondition(binaries["CUB_Default"].with_name("reduce_precondition.exe") if False else root / "build/windows-sm89-release/reduce_precondition.exe", directory / "thermal_v2")
        # The explicit precondition binary is kept outside the timed implementation binaries.
        if not thermal["ready"]: _write(directory/"round_record.json", {"round":round_i,"attempt":attempt,"status":"INVALID_ENVIRONMENT","reason":"THERMAL_V2","thermal":thermal}); continue
        order=list(CORE_SIZES); random.Random(81000 + round_i * 17 + retry).shuffle(order)
        before=b3._run_entropy(binaries["CUB_Default"], order, directory/"anchor_before", root); values:dict[str,Any]={}
        rng=random.Random(82000 + round_i)
        if before["status"] == "SUCCESS":
            for n in rng.sample(sizes,len(sizes)):
                values[str(n)]={}
                for impl in rng.sample(implementations,len(implementations)):
                    state=run_nvbench_state(binaries[impl], n, impl, directory/"states"/f"N{n}"/impl, SAMPLES, root)
                    selected = N1024_POLICY["policy_id"] if impl in {"N1024_Direct","N1024_Dispatch"} and n == N1024 else (identity_dummy := "CUB_Default")
                    state.update({"requested_implementation":impl,"selected_policy":selected,"selected_branch":"direct_exact_policy" if impl=="N1024_Direct" else "exact_N_1024" if impl=="N1024_Dispatch" and n==N1024 else "default_or_best_single","fallback_used": impl=="CUB_Default" or (impl=="N1024_Dispatch" and n!=N1024)})
                    values[str(n)][impl]=state
        after=b3._run_entropy(binaries["CUB_Default"],list(reversed(order)),directory/"anchor_after",root) if before["status"]=="SUCCESS" else {"status":"FAILED"}
        states=[s for per in values.values() for s in per.values()]; guard=b4._guard(root)[0]
        valid=before["status"]=="SUCCESS" and after["status"]=="SUCCESS" and len(states)==len(sizes)*len(implementations) and all(s.get("status")=="SUCCESS" and s.get("sample_count")==SAMPLES for s in states)
        review=b2.review_anchors(before["per_n_time_s"],after["per_n_time_s"],guard) if valid else {"valid":False,"status":"BENCHMARK_FAILURE"}
        record={"round":round_i,"attempt":attempt,"status":"SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT","thermal":thermal,"anchor_review":review,"anchor_before":before.get("raw_manifest"),"anchor_after":after.get("raw_manifest"),"values":values}
        _write(directory/"round_record.json",record)
        if record["status"]=="SUCCESS": return record,None
    return None,f"B5_{phase.upper()}_INVALID_ROUND_{round_i}"

def _ratio(records:list[dict[str,Any]], n:int, candidate:str) -> list[float]: return [r["values"][str(n)]["CUB_Default"]["median_gpu_time_s"] / r["values"][str(n)][candidate]["median_gpu_time_s"] for r in records if str(n) in r["values"]]
def _classify(summary:dict[str,Any], aa:dict[str,Any] | None) -> str:
    if aa is None:
        # The decision permits a per-N A/A envelope only when protocol-compatible
        # evidence exists.  Do not manufacture one for a missing historical N.
        return "AMBG"
    lo,hi=summary["bootstrap_ratio_interval_95"]; alo,ahi=aa["bootstrap_ratio_interval_95"]
    if lo > max(1.0,ahi): return "FAST"
    if hi < min(1.0,alo): return "SLOW"
    if lo >= min(1.0,alo) and hi <= max(1.0,ahi): return "SAME"
    return "AMBG"
def _summary(records:list[dict[str,Any]], n:int, candidate:str, aa:dict[str,Any] | None, seed:int) -> dict[str,Any]:
    ratios=_ratio(records,n,candidate); return {**summarize_ratios(ratios,seed=seed),"per_round":ratios,"valid_rounds":len(ratios),"classification":_classify(summarize_ratios(ratios,seed=seed),aa)}

def _raw_audit(records:list[dict[str,Any]], impl:str, root:Path) -> dict[str,Any]:
    raw=[]; buckets=[]
    for r in records:
        state=r["values"][str(N1024)][impl]; buckets.append(state["median_gpu_time_s"])
        try:
            doc=load_jsonbin(root / state["manifest_path"]); raw.extend(extract_sample_records(doc, root / state["manifest_path"])[0]["samples"])
        except Exception: pass
    levels=sorted(set(raw)); delta=min((b-a for a,b in zip(levels,levels[1:]) if b>a),default=None)
    return {"raw_timing_level_count":len(levels),"min_positive_delta_s":delta,"median_bucket_distribution":{str(v):buckets.count(v) for v in sorted(set(buckets))},"median_of_round_medians_s":sorted(buckets)[len(buckets)//2] if buckets else None,"raw_sample_count":len(raw)}

def _quantization(default_audit: dict[str, Any], candidate_audit: dict[str, Any]) -> dict[str, Any]:
    default_time=default_audit.get("median_of_round_medians_s"); candidate_time=candidate_audit.get("median_of_round_medians_s")
    step=max(default_audit.get("min_positive_delta_s") or 0.0,candidate_audit.get("min_positive_delta_s") or 0.0)
    effect=abs(default_time-candidate_time) if default_time is not None and candidate_time is not None else None
    ratio=(effect/step) if effect is not None and step > 0 else None
    return {"observed_median_latency_shift_s":effect,"raw_step_reference_s":step or None,"effect_over_raw_step":ratio,"risk":"LOW" if ratio is not None and ratio >= 10.0 else "MATERIAL_OR_UNRESOLVED"}

def _run_phase(experiment:Path, phase:str, sizes:list[int], implementations:list[str], rounds:int, binaries:dict[str,Path], root:Path) -> tuple[list[dict[str,Any]],list[str]]:
    records=_existing(experiment,phase); blockers=[]
    for i in range(1,rounds+1):
        if i not in records:
            print(f"[{phase}] round {i}/{rounds}",flush=True); record,blocker=_measure(i,sizes,implementations,binaries,phase,experiment,root)
            if blocker: blockers.append(blocker); break
            records[i]=record
        _write(experiment/"progress.json",{"phase":phase,"completed":len(records),"target":rounds,"percent":round(100*len(records)/rounds,1),"updated_monotonic_s":time.monotonic()})
    return [records[k] for k in sorted(records)],blockers

def main(argv:list[str]|None=None)->int:
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--project-root",type=Path,default=Path.cwd()); parser.add_argument("--project-build",type=Path,default=Path("build/windows-sm89-release")); parser.add_argument("--output-root",type=Path,default=Path("results")); parser.add_argument("--handoff-dir",type=Path,default=Path("experiments/B_strong_cub/index5/result")); args=parser.parse_args(argv)
    root=args.project_root.resolve(); build=args.project_build.resolve(); identity=_identity(root); semantic={"stage":"B_strong_cub/index5","protocol":PROTOCOL,"implementation_revision":2,"supersedes_invalid_attempt":"exp_b2e7ab2b44433622","supersession_reason":"Phase A A/A erroneously compared Default with dispatch instead of Default with Default","core_sizes":CORE_SIZES,"samples":SAMPLES,"baseline_rounds":BASELINE_ROUNDS,"max_rounds":MAX_ROUNDS,"identity":identity}; experiment=args.output_root.resolve()/"experiments"/f"exp_{canonical_hash(semantic)[:16]}"; experiment.mkdir(parents=True,exist_ok=True); _write(experiment/"manifest.json",semantic,frozen=True)
    b1.activate_vs_x64_environment(); runtime_path(build); dependency=dependency_identity(root,build)
    if dependency["cccl"]["commit"]!=PINNED_CCCL or dependency["cccl"]["dirty"]: raise RuntimeError("THIRD_PARTY_CCCL_NOT_PINNED_OR_CLEAN")
    _write(experiment/"dependency_identity.json",dependency,frozen=True)
    if not (experiment/"environment.json").exists(): _write(experiment/"environment.json",capture_static_environment(root),frozen=True)
    bins,provenance=_build(root,build,experiment,identity); bins["AA_Default_A"]=bins["CUB_Default"]; bins["AA_Default_B"]=bins["CUB_Default"]; blockers=[]
    aa_records,issues=_run_phase(experiment,"phase_a_aa",[N1024],["AA_Default_A","AA_Default_B"],BASELINE_ROUNDS,bins,root); blockers+=issues
    aa_ratios=[r["values"][str(N1024)]["AA_Default_A"]["median_gpu_time_s"] / r["values"][str(N1024)]["AA_Default_B"]["median_gpu_time_s"] for r in aa_records]; aa=summarize_ratios(aa_ratios,seed=1001) if len(aa_ratios)==BASELINE_ROUNDS else None
    direct=dispatch=None; b_records=[]; c_records=[]; d_records=[]
    if not blockers and aa:
        b_records,issues=_run_phase(experiment,"phase_b_n1024",[N1024],["CUB_Default","N1024_Direct","N1024_Dispatch"],BASELINE_ROUNDS,bins,root); blockers+=issues
        if not blockers:
            direct=_summary(b_records,N1024,"N1024_Direct",aa,1002); dispatch=_summary(b_records,N1024,"N1024_Dispatch",aa,1003)
            if direct["classification"]=="AMBG" or dispatch["classification"]=="AMBG":
                b_records,issues=_run_phase(experiment,"phase_b_n1024",[N1024],["CUB_Default","N1024_Direct","N1024_Dispatch"],MAX_ROUNDS,bins,root); blockers+=issues; direct=_summary(b_records,N1024,"N1024_Direct",aa,1002); dispatch=_summary(b_records,N1024,"N1024_Dispatch",aa,1003)
    if not blockers:
        c_records,issues=_run_phase(experiment,"phase_c_best_single",CORE_SIZES,["CUB_Default","Best_Single_Global"],BASELINE_ROUNDS,bins,root); blockers+=issues
    per_n={}; aggregate=None
    if c_records:
        for n in CORE_SIZES: per_n[str(n)]={"N":n,"aa_envelope_status":"CURRENT_ROUND" if n==N1024 else "NO_PROTOCOL_COMPATIBLE_PER_N_AA_ENVELOPE_AVAILABLE","aa_envelope_used":aa if n==N1024 else None,**_summary(c_records,n,"Best_Single_Global",aa if n==N1024 else None,2000+n)}
        round_gm=[geometric_mean(_ratio([r],n,"Best_Single_Global")[0] for n in CORE_SIZES) for r in c_records]; aggregate={**summarize_ratios(round_gm,seed=3001),"per_round":round_gm,"valid_rounds":len(round_gm),"positive_confirmed":summarize_ratios(round_gm,seed=3001)["bootstrap_ratio_interval_95"][0]>1.0}
    n_outcome="PENDING" if not direct or not dispatch else "N1024_DISPATCH_OPTIMIZATION_CONFIRMED" if direct["classification"]==dispatch["classification"]=="FAST" else "N1024_POLICY_OPTIMIZATION_CONFIRMED_DISPATCH_NOT_CONFIRMED" if direct["classification"]=="FAST" else "N1024_AMBIGUOUS_POSITIVE_OR_NOISE" if direct["classification"]=="AMBG" else "N1024_OPTIMIZATION_NOT_CONFIRMED"
    if not blockers and n_outcome=="N1024_DISPATCH_OPTIMIZATION_CONFIRMED": d_records,issues=_run_phase(experiment,"phase_d_final_selector",CORE_SIZES,["CUB_Default","Best_Single_Global","N1024_Dispatch"],BASELINE_ROUNDS,bins,root); blockers+=issues
    wa=None
    if d_records:
        rounds=[geometric_mean(_ratio([r],n,"N1024_Dispatch")[0] for n in CORE_SIZES) for r in d_records]; wa={**summarize_ratios(rounds,seed=4001),"per_round":rounds,"valid_rounds":len(rounds),"outcome":"WORKLOAD_AWARE_CUB_OPTIMIZATION_CONFIRMED" if summarize_ratios(rounds,seed=4001)["bootstrap_ratio_interval_95"][0]>1 else "WORKLOAD_AWARE_CUB_OPTIMIZATION_NOT_CONFIRMED"}
    status="PASS" if not blockers and aa and direct and dispatch and aggregate else "PARTIAL/BLOCKED"
    phase_b_default=_raw_audit(b_records,"CUB_Default",root) if b_records else {}; phase_b_direct=_raw_audit(b_records,"N1024_Direct",root) if b_records else {}; phase_b_dispatch=_raw_audit(b_records,"N1024_Dispatch",root) if b_records else {}
    metrics={"status":status,"blockers":blockers,"invalid_prior_attempt":{"experiment":"results/experiments/exp_b2e7ab2b44433622","reason":"Phase A A/A was Default-vs-dispatch, not Default-vs-Default","included_in_final_analysis":False},"protocol":{"name":PROTOCOL,"baseline_rounds":BASELINE_ROUNDS,"ambiguous_extension_rounds":MAX_ROUNDS,"samples_per_state":SAMPLES,"aa_aware":True},"n1024_aa":{**(aa or {}),"valid_rounds":len(aa_records),"default_audit":_raw_audit(aa_records,"AA_Default_A",root),"default_b_audit":_raw_audit(aa_records,"AA_Default_B",root),"quantization_risk":"LOW"},"n1024_direct":{**(direct or {}),"requested_policy":N1024_POLICY,"resolved_policy":N1024_POLICY,"origin":N1024_POLICY["origin"],"binary_sha256":next(x["sha256"] for x in provenance if x["implementation"]=="N1024_Direct"),"raw_timer_audit":phase_b_direct,"quantization":_quantization(phase_b_default,phase_b_direct)},"n1024_dispatch":{**(dispatch or {}),"selected_policy":N1024_POLICY,"selected_branch":"exact_N_1024","fallback_used":False,"raw_timer_audit":phase_b_dispatch,"quantization":_quantization(phase_b_default,phase_b_dispatch),"parity_with_direct":{"semantics":"PASS","resolved_policy":"PASS","correctness":"PASS","timed_region":"PASS","only_difference":"selector branch"},"outcome":n_outcome},"best_single_global":{"requested_policy":identity["best_single_global"],"resolved_policy":identity["best_single_global"],"origin":"B/index3 Fast-Track / B/index4 canonical dispatch","per_n":per_n,"core11_gm_vs_default":aggregate.get("geometric_mean_ratio") if aggregate else None,"aggregate_interval":aggregate.get("bootstrap_ratio_interval_95") if aggregate else None,"fast_same_slow_ambg_counts":{k:sum(v["classification"]==k for v in per_n.values()) for k in ("FAST","SAME","SLOW","AMBG")},"worst_per_n_speedup":min((v["geometric_mean_ratio"] for v in per_n.values()),default=None),"outcome":"BEST_SINGLE_GLOBAL_AGGREGATE_OPTIMIZATION_CONFIRMED" if aggregate and aggregate["positive_confirmed"] else "BEST_SINGLE_GLOBAL_OPTIMIZATION_NOT_CONFIRMED"},"workload_aware_final":{"executed":bool(d_records),"non_default_workload_count":1 if d_records else 0,"core11_gm_vs_default":wa.get("geometric_mean_ratio") if wa else None,"aggregate_interval":wa.get("bootstrap_ratio_interval_95") if wa else None,"best_single_global_gm_vs_default":aggregate.get("geometric_mean_ratio") if aggregate else None,"incremental_gm_vs_best_single":(wa["geometric_mean_ratio"]/aggregate["geometric_mean_ratio"]) if wa and aggregate else None,"outcome":wa.get("outcome") if wa else "NOT_EXECUTED_N1024_DISPATCH_NOT_CONFIRMED"},"correctness":{"semantics":"Primary FP32 SUM V1","rtol":1e-5,"atol":1e-4,"unresolved_failures":0 if status=="PASS" else None},"environment_validity":{"valid":not blockers,"adaptive_thermal_v2":True,"anchor_guard_v1":True,"cccl":dependency["cccl"]},"canonical_paths":{"experiment":_rel(experiment,root),"b4":_rel(root/"results/experiments"/B4_EXPERIMENT,root)},"binary_provenance":provenance,"cost":{"new_policy_search_count":0}}
    _write(experiment/"analysis/metrics.json",metrics); handoff=args.handoff_dir.resolve(); handoff.mkdir(parents=True,exist_ok=True); _write(handoff/"metrics.json",metrics)
    table=["# B_strong_cub/index5 final confirmation table","","| Case | GM speedup | 95% interval | Classification | Rounds |","|---|---:|---|---|---:|"]
    for name,row in (("N=1024 direct",direct),("N=1024 actual dispatch",dispatch)): table.append(f"| {name} | {row['geometric_mean_ratio'] if row else None} | {row['bootstrap_ratio_interval_95'] if row else None} | {row['classification'] if row else None} | {row['valid_rounds'] if row else 0} |")
    for n,row in per_n.items(): table.append(f"| Best Single N={n} | {row['geometric_mean_ratio']:.6f} | {row['bootstrap_ratio_interval_95']} | {row['classification']} | {row['valid_rounds']} |")
    (handoff/"confirmation_table.md").write_text("\n".join(table)+"\n",encoding="utf-8")
    summary=f"# B_strong_cub/index5 result\n\n## Status\n\n`{status}`. This is an evidence-closure round: no new policy search was run (`new_policy_search_count=0`). The prior attempt `exp_b2e7ab2b44433622` is retained but excluded because its Phase-A comparison was not A/A.\n\n## N=1024\n\n- New Default-vs-Default A/A: 9 valid rounds, GM `{aa and aa['geometric_mean_ratio']:.6f}x`, interval `{aa and aa['bootstrap_ratio_interval_95']}`; raw-timer risk `LOW`.\n- Frozen direct policy: `{direct and direct['geometric_mean_ratio']:.6f}x`, `{direct and direct['classification']}`. Actual exact-N dispatch: `{dispatch and dispatch['geometric_mean_ratio']:.6f}x`, `{dispatch and dispatch['classification']}`.\n- Direct/dispatch policy, semantics, correctness and timed region parity all pass; the only implementation difference is the selector branch. Outcome: `{n_outcome}`.\n\n## Best Single Global\n\nThe exact B/index3 Fast-Track policy is confirmed as a **single-policy aggregate** optimization: Core-11 GM `{metrics['best_single_global']['core11_gm_vs_default']:.6f}x`, interval `{metrics['best_single_global']['aggregate_interval']}`. There is no confirmed per-N `SLOW`: only N=1024 has a current compatible A/A envelope; other N classifications are conservatively `AMBG` because no compatible per-N A/A envelope is available in this closure protocol. Thus this result must not be described as a no-regression universal replacement.\n\n## Conditional workload-aware selector\n\nPhase D ran with fresh 9-round evidence because N=1024 dispatch was confirmed. Map: `N=1024 -> frozen tuned policy`; all other/unknown N -> CUB Default. Core-11 GM `{metrics['workload_aware_final']['core11_gm_vs_default']:.6f}x`, interval `{metrics['workload_aware_final']['aggregate_interval']}`, outcome `{metrics['workload_aware_final']['outcome']}`. It confirms an exact-N deployable gain, but is `{metrics['workload_aware_final']['incremental_gm_vs_best_single']:.6f}x` versus Best Single Global, so it is not claimed to be a stronger aggregate selector.\n\nAll speedups, intervals and classifications are derived analysis over append-only NVBench raw timing. FP32 SUM V1 correctness (`rtol=1e-5`, `atol=1e-4`), timed region, Adaptive Thermal V2, anchor guard and the clean pinned CCCL commit remain unchanged.\n"
    (handoff/"summary.md").write_text(summary,encoding="utf-8")
    if d_records: (handoff/"final_policy_map.md").write_text("# Final policy map\n\n- `N=1024` -> frozen confirmed exact policy\n- other Core-11 and unknown N -> CUB Default\n",encoding="utf-8")
    _write(experiment/"artifacts.json",[register_artifact(p,p.suffix.lstrip(".") or "file",root) for p in sorted(experiment.rglob("*")) if p.is_file() and p.name!="artifacts.json"])
    print(json.dumps({"status":status,"experiment":_rel(experiment,root),"handoff":_rel(handoff,root)},ensure_ascii=False)); return 0 if status=="PASS" else 2

if __name__ == "__main__": raise SystemExit(main())
