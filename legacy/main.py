"""Jewellers Promise API starter. Run: uvicorn main:app --reload"""
from datetime import datetime, timezone
from hashlib import sha256
import json
import sys
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
from app.engines.three_lock import ThreeLockInspectInput, evaluate_three_lock

app = FastAPI(title="Jewellers Promise API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

class ExchangeInput(BaseModel):
    weight_g: float = Field(gt=0)
    purity: float = Field(gt=0, le=1, description="Purity fraction, e.g. 0.916")
    melting_loss: float = Field(ge=0, lt=1, description="Deduction fraction")
    rate_per_gram: float = Field(gt=0)
    agreed_charges: float = Field(ge=0, default=0)

class JobReconciliation(BaseModel):
    issued_g: float = Field(gt=0)
    returned_piece_g: float = Field(ge=0)
    recovered_scrap_g: float = Field(ge=0)
    expected_min_g: float = Field(ge=0)
    expected_max_g: float = Field(ge=0)
    wastage_allowance_g: float = Field(ge=0, default=0)

@app.get("/health")
def health(): return {"status": "ok", "service": "jewellers-promise", "timestamp": datetime.now(timezone.utc).isoformat()}

@app.post("/api/exchange/quote")
def exchange_quote(data: ExchangeInput):
    net = data.weight_g * data.purity * (1-data.melting_loss)
    return {"net_gold_g": round(net, 3), "gross_value": round(net*data.rate_per_gram, 2), "final_value": round(net*data.rate_per_gram-data.agreed_charges, 2), "formula": "weight × purity × (1 − melting loss) × rate − agreed charges"}

@app.post("/api/jobs/reconcile")
def reconcile(data: JobReconciliation):
    accounted = data.returned_piece_g + data.recovered_scrap_g
    unaccounted = max(0, data.issued_g-accounted)
    in_band = data.expected_min_g <= data.returned_piece_g <= data.expected_max_g
    flagged = unaccounted > data.wastage_allowance_g or not in_band
    return {"accounted_g": round(accounted,3), "unaccounted_g": round(unaccounted,3), "within_expected_band": in_band, "flagged": flagged}

# Production note: persist records transactionally and anchor signed entries server-side.
ledger: list[dict] = []
class LedgerInput(BaseModel):
    event_type: str
    description: str
    payload: dict
    actor: str = "demo-user"

@app.post("/api/ledger/records")
def add_ledger_record(data: LedgerInput):
    previous = ledger[-1]["hash"] if ledger else "GENESIS"
    record = {"sequence":len(ledger)+1,"event_type":data.event_type,"description":data.description,"payload":data.payload,"actor":data.actor,"timestamp":datetime.now(timezone.utc).isoformat(),"previous_hash":previous}
    record["hash"] = sha256(json.dumps(record,sort_keys=True,separators=(",",":" )).encode()).hexdigest()
    ledger.append(record)
    return record

@app.get("/api/ledger/verify")
def verify_ledger():
    previous="GENESIS"
    for i,record in enumerate(ledger):
        body={k:v for k,v in record.items() if k!="hash"}
        expected=sha256(json.dumps(body,sort_keys=True,separators=(",",":" )).encode()).hexdigest()
        if record["previous_hash"]!=previous or record["hash"]!=expected: return {"valid":False,"invalid_sequence":i+1}
        previous=record["hash"]
    return {"valid":True,"records":len(ledger)}


@app.get("/api/v1/health")
def health_v1():
    return health()


@app.post("/api/digital-twin/inspect")
@app.post("/api/v1/digital-twin/inspect")
def digital_twin_inspect(data: ThreeLockInspectInput):
    return evaluate_three_lock(data)
