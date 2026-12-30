import threading
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.db import (
    fetch_all_results,
    fetch_company_signals,
    init_db,
    save_signal,
    save_verdict,
    upsert_company,
)
from app.enrich import enrich_company
from app.judge import judge_company
from app.sheets import get_pending_rows, write_verdict_to_sheet

load_dotenv()
pipeline_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="LH2 Company Intelligence Agent", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/companies")
def list_companies():
    return {"companies": fetch_all_results()}


@app.get("/api/companies/{company_id}/signals")
def company_signals(company_id: int):
    return {"company_id": company_id, "signals": fetch_company_signals(company_id)}


@app.post("/api/run")
def run_pipeline(force: bool = False):
    if not pipeline_lock.acquire(blocking=False):
        return {"status": "already_running", "processed_count": 0}

    try:
        rows = get_pending_rows(force=force)
        processed = []
        for row in rows:
            try:
                company_id = upsert_company(row["name"], row["website"], "PROCESSING")
                signals = enrich_company(row["name"], row["website"])
                for sig in signals:
                    save_signal(
                        company_id,
                        sig["source_type"],
                        sig["source_url"],
                        sig["payload"],
                        sig["success"],
                        sig["error"],
                    )
                verdict = judge_company(row["name"], row["website"], signals)
                save_verdict(company_id, verdict)
                write_verdict_to_sheet(row["row_index"], "DONE", verdict)
                processed.append({"company": row["name"], "verdict": verdict["fit_call"]})
            except Exception as e:
                write_verdict_to_sheet(row["row_index"], "FAILED")
                processed.append({"company": row["name"], "error": str(e)[:200]})
        return {"status": "completed", "processed_count": len(processed), "details": processed}
    finally:
        pipeline_lock.release()


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return """
<!DOCTYPE html>
<html>
<head>
  <title>LH2 Company Intelligence Agent</title>
  <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-950 text-slate-100 p-8 max-w-5xl mx-auto">
  <div class="flex justify-between items-center mb-8">
    <div>
      <h1 class="text-3xl font-bold">Company Intelligence Agent</h1>
      <p class="text-slate-400 text-sm mt-1">Google Sheet -> Playwright + News + GitHub -> PostgreSQL -> Gemini Judge -> Sheet Sync</p>
    </div>
    <button onclick="runPipeline()" id="runBtn" class="bg-indigo-600 hover:bg-indigo-500 px-5 py-2.5 rounded-lg font-semibold">
      Run Pipeline Now
    </button>
  </div>
  <div id="statusMsg" class="mb-4 text-sm text-emerald-400"></div>
  <div id="cards" class="space-y-4">Loading...</div>
  <script>
    async function loadData() {
      const res = await fetch('/api/companies');
      const data = await res.json();
      const container = document.getElementById('cards');
      if (!data.companies.length) {
        container.innerHTML = '<p class="text-slate-400">No companies processed yet. Click "Run Pipeline Now" to process your Google Sheet.</p>';
        return;
      }
      container.innerHTML = data.companies.map(c => `
        <div class="bg-slate-900 border border-slate-800 p-5 rounded-xl">
          <div class="flex justify-between items-center">
            <h2 class="text-xl font-bold">${c.name} <a href="${c.website}" target="_blank" class="text-sm text-indigo-400 font-normal ml-2">${c.website}</a></h2>
            <span class="px-3 py-1 rounded-full text-sm font-semibold bg-indigo-900 text-indigo-200">${c.fit_call || c.status} (${c.confidence ?? 0}%)</span>
          </div>
          <p class="mt-3 text-slate-300">${c.reasoning || ''}</p>
          <ul class="mt-2 list-disc list-inside text-sm text-slate-400">
            ${(c.evidence || []).map(e => `<li>${e}</li>`).join('')}
          </ul>
          <p class="mt-3 text-sm text-amber-300"><strong>Follow-up:</strong> ${c.follow_up_question || ''}</p>
        </div>
      `).join('');
    }
    async function runPipeline() {
      const btn = document.getElementById('runBtn');
      const msg = document.getElementById('statusMsg');
      btn.disabled = true; btn.innerText = 'Running...';
      msg.innerText = 'Scraping websites with Playwright & generating Gemini verdicts... (takes ~20-30s)';
      try {
        const res = await fetch('/api/run', { method: 'POST' });
        const data = await res.json();
        msg.innerText = 'Done! Processed: ' + (data.processed_count ?? 0) + ' company(ies). Check your Google Sheet too!';
      } catch (err) {
        msg.innerText = 'Error running pipeline: ' + err;
      }
      btn.disabled = false; btn.innerText = 'Run Pipeline Now';
      loadData();
    }
    loadData();
  </script>
</body>
</html>
"""