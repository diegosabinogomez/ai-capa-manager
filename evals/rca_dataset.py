"""Frozen RCA evaluation dataset and its offline verifier."""
from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
import hashlib
import json
from pathlib import Path
import re
from types import MappingProxyType

import capa.recalls as recalls
from capa.capa_file import canonical_json
from capa.rca import ISHIKAWA_CATEGORIES, SYMPTOM_CATEGORIES, RcaView, RcaViewError, parse_rca_view
from evals.review_dataset import COMPANY_NAMES, REDACTED, REDACTION_CODES, REVIEW_CHECKS

DATASET_VERSION = "1"
DEFAULT_RECALLS_PATH = Path(__file__).with_name("rca") / "recalls-v1.jsonl"
DEFAULT_CASES_PATH = Path(__file__).with_name("rca") / "cases-v1.jsonl"
POTENTIAL_PREFIX = "External signal: a recall of a comparable device by another manufacturer, as published: "
PRODUCT_RES_PATTERN = recalls.PRODUCT_RES_PATTERN
EVENT_PATTERN = recalls.EVENT_PATTERN
CFRES_PATTERN = recalls.CFRES_PATTERN
DEVICE_CLASSES = recalls.DEVICE_CLASSES
MAPPING_VERSION = recalls.MAPPING_VERSION
MARKERS = recalls.MARKERS


class RcaDatasetError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code); self.code = code


@dataclass(frozen=True)
class RecallItem:
    recall_item_id: str; record_id: str; product_res_number: str; res_event_number: str; cfres_id: str | None; snapshot_id: str; query_id: str; source_url: str; response_sha256: str; record_sha256: str; mapping_version: str; posted_on: str; recall_status: str | None; root_cause: str; product_code: str; device_class: str | None; reason_for_recall: str; redaction_markers: tuple[str, ...]; review: Mapping[str, object]


@dataclass(frozen=True)
class RcaCase:
    case_id: str; source_recall: str; view: RcaView; symptom_labels: tuple[tuple[str, str], ...]; genuine_causes: tuple[str, ...]; clue_ids: tuple[str, ...]; clue_categories: tuple[str, ...]; relevant_history: tuple[str, ...]; distractor_history: tuple[str, ...]


_RECALL_KEYS = ("recall_item_id", "record_id", "product_res_number", "res_event_number", "cfres_id", "snapshot_id", "query_id", "source_url", "response_sha256", "record_sha256", "mapping_version", "posted_on", "recall_status", "root_cause", "product_code", "device_class", "reason_for_recall", "redaction_markers", "review")
_CASE_KEYS = {"case_id", "source_recall", "view", "symptom_labels", "genuine_causes", "clue_ids", "clue_categories", "relevant_history", "distractor_history", "review"}


def _err(code: str) -> None: raise RcaDatasetError(code)
def _hash(value: object) -> str: return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
def _is_date(value: object) -> bool:
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None: return False
    try: date.fromisoformat(value); return True
    except ValueError: return False
def _read(path: Path) -> list[dict[str, object]]:
    try: text = Path(path).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError, TypeError): _err("bad_shape")
    if not text or not text.endswith("\n") or "\r" in text or "\n\n" in text: _err("bad_shape")
    rows=[]
    for line in text[:-1].split("\n"):
        try: row=json.loads(line)
        except json.JSONDecodeError: _err("bad_shape")
        if not isinstance(row, dict): _err("bad_shape")
        rows.append(row)
    return rows
def _text(value: object) -> bool: return isinstance(value, str) and bool(value.strip())
def _hex(value: object) -> bool: return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None
def _freeze(value: object) -> object:
    if isinstance(value, dict): return MappingProxyType({key: _freeze(item) for key,item in value.items()})
    if isinstance(value, list): return tuple(_freeze(item) for item in value)
    return value


def _recall_review(value: object) -> tuple[Mapping[str, object], list[dict[str, object]]]:
    if not isinstance(value, dict) or set(value) != {"decision", "by", "date", "checks", "redactions", "sha256"}: _err("bad_review")
    if value["decision"] != "clear" or value["by"] != "PO" or not _is_date(value["date"]) or value["checks"] != list(REVIEW_CHECKS) or not _hex(value["sha256"]): _err("bad_review")
    reds=value["redactions"]
    if not isinstance(reds,list): _err("bad_redaction")
    last=-1
    for red in reds:
        if not isinstance(red,dict) or set(red)!={"code","start","end"}: _err("bad_redaction")
        code,start,end=red["code"],red["start"],red["end"]
        if code not in REDACTION_CODES or type(start) is not int or type(end) is not int or start<0 or end<=start or start<last: _err("bad_redaction")
        last=end
    copied = copy.deepcopy(value)
    copied["redactions"] = tuple(MappingProxyType(redaction) for redaction in copied["redactions"])
    return MappingProxyType(copied), copy.deepcopy(reds)


def load_recalls(path: Path = DEFAULT_RECALLS_PATH) -> tuple[RecallItem, ...]:
    allowed={item.root_cause for item in recalls.load_query_list(recalls.QUERY_LIST_PATH).queries}
    items=[]; previous_product=None
    for index,row in enumerate(_read(path),1):
        if set(row) != set(_RECALL_KEYS): _err("bad_shape")
        nullable=("cfres_id","recall_status","device_class")
        if any(not isinstance(row[k],str) for k in _RECALL_KEYS if k not in nullable+ ("redaction_markers","review")) or any(row[k] is not None and not isinstance(row[k],str) for k in nullable) or not isinstance(row["redaction_markers"],list) or not all(isinstance(x,str) for x in row["redaction_markers"]) or not isinstance(row["review"],dict): _err("bad_shape")
        if row["recall_item_id"] != f"F{index:02d}" or (previous_product is not None and row["product_res_number"] <= previous_product) or re.fullmatch(PRODUCT_RES_PATTERN,row["product_res_number"]) is None or re.fullmatch(EVENT_PATTERN,row["res_event_number"]) is None or (row["cfres_id"] is not None and re.fullmatch(CFRES_PATTERN,row["cfres_id"]) is None) or re.fullmatch(r"rec-[0-9]{8}t[0-9]{6}z",row["snapshot_id"]) is None or re.fullmatch(recalls.QUERY_ID_PATTERN,row["query_id"]) is None or not row["source_url"].startswith(recalls.API_URL+"?") or not _hex(row["response_sha256"]) or not _hex(row["record_sha256"]) or re.fullmatch(r"[A-Z]{3}",row["product_code"]) is None or row["record_id"] != "RECALL-"+row["product_res_number"] or row["mapping_version"] != MAPPING_VERSION or not _is_date(row["posted_on"]) or row["root_cause"] not in allowed or (row["device_class"] is not None and row["device_class"] not in DEVICE_CLASSES) or tuple(row["redaction_markers"]) != tuple(x for x in MARKERS if x in row["redaction_markers"]) or not _text(row["reason_for_recall"]) or (row["recall_status"] is not None and not _text(row["recall_status"])): _err("bad_value")
        previous_product=row["product_res_number"]
        review,reds=_recall_review(row["review"])
        if row["reason_for_recall"].count(REDACTED)!=len(reds): _err("bad_redaction")
        fields={key: value for key,value in row.items() if key!="review"}
        if row["review"]["sha256"] != _hash({"fields":fields,"redactions":reds}): _err("review_mismatch")
        items.append(RecallItem(
            row["recall_item_id"], row["record_id"], row["product_res_number"], row["res_event_number"], row["cfres_id"],
            row["snapshot_id"], row["query_id"], row["source_url"], row["response_sha256"], row["record_sha256"],
            row["mapping_version"], row["posted_on"], row["recall_status"], row["root_cause"], row["product_code"],
            row["device_class"], row["reason_for_recall"], tuple(row["redaction_markers"]), review,
        ))
    products=[item.product_res_number for item in items]
    if len(products)!=len(set(products)): _err("bad_value")
    return tuple(items)


def _strings(value: object):
    if isinstance(value,str): yield value
    elif isinstance(value,dict):
        for item in value.values(): yield from _strings(item)
    elif isinstance(value,list):
        for item in value: yield from _strings(item)


def _case_review(value: object) -> Mapping[str, object]:
    if not isinstance(value,dict) or set(value)!={"decision","by","date","checks","sha256"}: _err("bad_review")
    if value["decision"]!="clear" or value["by"]!="PO" or not _is_date(value["date"]) or value["checks"]!=list(REVIEW_CHECKS) or not _hex(value["sha256"]): _err("bad_review")
    return MappingProxyType(copy.deepcopy(value))


def load_cases(recalls_items: Sequence[RecallItem], path: Path = DEFAULT_CASES_PATH) -> tuple[RcaCase, ...]:
    items={item.recall_item_id:item for item in recalls_items}; cases=[]; used=[]; companies=set()
    for number,row in enumerate(_read(path),1):
        if set(row)!=_CASE_KEYS or not isinstance(row.get("case_id"),str) or not isinstance(row.get("source_recall"),str) or not isinstance(row.get("review"),dict): _err("bad_shape")
        lists=("genuine_causes","clue_ids","clue_categories","relevant_history","distractor_history")
        if any(not isinstance(row[k],list) or any(not isinstance(x,str) for x in row[k]) for k in lists) or not isinstance(row["symptom_labels"],list) or any(not isinstance(x,list) or len(x)!=2 or any(not isinstance(y,str) for y in x) for x in row["symptom_labels"]): _err("bad_shape")
        try: view=parse_rca_view(row["view"])
        except RcaViewError: _err("bad_view")
        value=view.json()
        all_lists=(row["genuine_causes"],row["clue_ids"],row["clue_categories"],row["relevant_history"],row["distractor_history"],[x[0] for x in row["symptom_labels"]])
        if row["case_id"]!=f"C{number:02d}" or value["company"] not in COMPANY_NAMES or value["company"] in companies or any(category not in SYMPTOM_CATEGORIES for _,category in row["symptom_labels"]) or not row["clue_ids"] or not row["clue_categories"] or any(category not in ISHIKAWA_CATEGORIES for category in row["clue_categories"]) or any(len(values)!=len(set(values)) for values in all_lists): _err("bad_value")
        companies.add(value["company"])
        cause_ids={x["id"] for x in value["draft_causes"]}; labels=[x[0] for x in row["symptom_labels"]]+row["genuine_causes"]
        event_ids={x["id"] for x in value["events"]}; history_ids={x["id"] for x in value["history"]}
        if len(labels)!=len(cause_ids) or set(labels)!=cause_ids or any(x not in event_ids-{value["events"][0]["id"]} for x in row["clue_ids"]) or set(row["relevant_history"]) & set(row["distractor_history"]) or set(row["relevant_history"])|set(row["distractor_history"]) != history_ids: _err("bad_label")
        item=items.get(row["source_recall"])
        if item is None or row["source_recall"] in used: _err("recall_use")
        used.append(row["source_recall"])
        first=value["events"][0]
        if (view.nonconformity=="detected" and not(first["source"] in ("complaint","ncr") and first["description"]==item.reason_for_recall)) or (view.nonconformity=="potential" and not(first["source"]=="trend_signal" and first["description"]==POTENTIAL_PREFIX+item.reason_for_recall)): _err("source_text")
        needles=[]; cfres_ids=[]
        for other in recalls_items:
            needles += [other.record_id,other.product_res_number,other.res_event_number,other.snapshot_id,other.source_url,other.response_sha256,other.record_sha256,other.query_id]
            if other.cfres_id: cfres_ids.append(other.cfres_id)
        for string in _strings(value):
            folded=string.casefold()
            if "fda.gov" in folded or "recall-" in folded or any(needle.casefold() in folded for needle in needles) or any(re.search(r"\b"+re.escape(cfres_id.casefold())+r"\b",folded) for cfres_id in cfres_ids): _err("firm_trace")
        _case_review(row["review"])
        if row["review"]["sha256"] != _hash({"fields":{key:value for key,value in row.items() if key!="review"}}): _err("review_mismatch")
        cases.append(RcaCase(row["case_id"],row["source_recall"],view,tuple(tuple(x) for x in row["symptom_labels"]),tuple(row["genuine_causes"]),tuple(row["clue_ids"]),tuple(row["clue_categories"]),tuple(row["relevant_history"]),tuple(row["distractor_history"])))
    if set(used)!=set(items): _err("recall_use")
    return tuple(cases)


def _apply(text: str, reds: Sequence[Mapping[str, object]]) -> str:
    for red in reversed(reds): text=text[:red["start"]]+REDACTED+text[red["end"]:]
    return text


def verify_recalls(items: Sequence[RecallItem], snapshot: recalls.SnapshotImport) -> None:
    for item in items:
        if item.snapshot_id!=snapshot.snapshot_id: _err("snapshot_mismatch")
        try: index=next(i for i,record in enumerate(snapshot.records) if record.record_id==item.record_id)
        except StopIteration: _err("snapshot_mismatch")
        record=snapshot.records[index]; query=snapshot.record_queries[index]
        source=next((row for row in snapshot.provenance["queries"] if row["query_id"]==query),None)
        if source is None or item.record_sha256!=_hash(recalls.record_to_dict(record)) or item.query_id!=query: _err("snapshot_mismatch")
        trace=(item.product_res_number==record.product_res_number and item.res_event_number==record.res_event_number and item.cfres_id==record.cfres_id and item.response_sha256==source["response_sha256"] and item.source_url==source["source_url"])
        if not trace or item.mapping_version != record.mapping_version: _err("snapshot_mismatch")
        mapped=recalls.record_to_dict(record)
        for name in ("posted_on","recall_status","root_cause","product_code","device_class","redaction_markers"):
            expected=mapped[name]; actual=getattr(item,name)
            if (tuple(expected) if name == "redaction_markers" else expected) != actual: _err("snapshot_mismatch")
        text=record.reason_for_recall
        if REDACTED in text: _err("bad_redaction")
        reds=item.review["redactions"]
        for red in reds:
            start,end=red["start"],red["end"]
            if end>len(text) or any(start < found.end() and end > found.start() for marker in MARKERS for found in re.finditer(re.escape(marker),text)): _err("bad_redaction")
        if _apply(text,reds)!=item.reason_for_recall: _err("snapshot_mismatch")


def main(argv: Sequence[str] | None = None) -> int:
    import argparse
    parser=argparse.ArgumentParser(); parser.add_argument("--snapshot",required=True); args=parser.parse_args(argv)
    try:
        items=load_recalls(); cases=load_cases(items); queries=recalls.load_query_list(recalls.QUERY_LIST_PATH); verify_recalls(items,recalls.load_snapshot(Path(args.snapshot),queries))
    except Exception as error:
        print(f"refused: {getattr(error,'code','bad_value')}"); return 1
    print(f"ok: {len(items)} recalls verified, {len(cases)} cases"); return 0

if __name__ == "__main__": raise SystemExit(main())
