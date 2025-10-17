# main.py
# ──────────────────────────────────────────────────────────
# Streamlit UI  →  CrewAI pipeline  →  XLSX CRM updater
# ──────────────────────────────────────────────────────────

import os
from dotenv import load_dotenv

# 1) load .env immediately
load_dotenv()

# 2) pull in whatever key the user put in Streamlit secrets / env
# OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
# (or hard‑code/testing)
OPENAI_API_KEY = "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"

import io
import json
import streamlit as st
import pandas as pd
import logging
import re
import sys

import streamlit.components.v1 as components

from contextlib import redirect_stdout, redirect_stderr

from datetime import datetime, timezone

from pathlib import Path
from dotenv import load_dotenv

# ── CrewAI bits
from crewai import Crew
from agents import AgentFactory
from tasks import TaskFactory

# ── Local helpers
import utils as U
import search_engine as SE
import email_search as ES


# ╭────────────────────────────────────────────────────────╮
# │  SETUP                                                 │
# ╰────────────────────────────────────────────────────────╯

# Debugging Agents

# os.makedirs("output", exist_ok=True)
# dbg_log = open("output/agent_debug.txt", "a", encoding="utf-8")

# class TeeStream:
#     def __init__(self, *streams):
#         self.streams = streams
#     def write(self, data):
#         for s in self.streams:
#             s.write(data)
#     def flush(self):
#         for s in self.streams:
#             s.flush()

# sys.stdout = TeeStream(sys.stdout, dbg_log)
# sys.stderr = TeeStream(sys.stderr, dbg_log)

load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
st.set_page_config(page_title="Investment Lead Generator", page_icon="🌱")
st.title("🌱 Investment Lead Generator ＋ CrewAI")

with st.sidebar:
    st.subheader("✉️ Tools")
    if st.button("Open Email Generator"):
        js = "window.open('https://email-generation-crew-zanegraper.replit.app/', '_blank')"
        components.html(f"<script>{js}</script>", height=0)

    st.divider()

    # --- CRM generation  tool
    st.subheader("📝 CRM Generator")
    query_crm = st.text_input(
        "Search Query", value="sustainable farmland investment family office")
    max_crm = st.number_input("Number of URLs",
                              min_value=10,
                              max_value=500,
                              value=100)
    if st.button("Generate CRM", key="gen_crm"):
        if not query_crm.strip():
            st.error("Please enter a search query.")
        else:
            st.info(f"Searching DuckDuckGo for {max_crm} results...")
            try:
                urls = SE.duckduckgo_search(query_crm, max_results=max_crm)
            except Exception as e:
                st.error(f"Search failed: {e}")
                urls = []
            if urls:
                df_crm = pd.DataFrame({"URL": urls})
                buf = io.BytesIO()
                df_crm.to_excel(buf, index=False, engine="openpyxl")
                buf.seek(0)
                st.sidebar.download_button(
                    "⬇️ Download new CRM",
                    buf,
                    file_name=f"new_crm_{datetime.now(timezone.utc):%Y%m%d%H%M}.xlsx",
                    mime=
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
            else:
                st.warning("No URLs found.")

uploaded_xlsx = st.file_uploader("Upload your CRM (.xlsx)", type=["xlsx"])
sector = st.text_input("Financial Sector", value="Private Equity")
investor_type = st.text_area(
    "Targeted Investor Type(s)",
    value="Family offices, sustainable agriculture investors, etc.")
investment_prod = st.text_area(
    "Investment Product",
    value=
    "High-yield farmland investment opportunity in Latin America that supports sustainable agriculture"
)
company_info = st.text_area(
    "About *your* Company",
    value=
    "We are a global investment platform that focuses on sustainable agriculture and impactful real estate investments."
)
num_leads = st.number_input("Leads to process this run", min_value=1, value=5)

# turn on basic logging to console
logging.basicConfig(level=logging.DEBUG)

# ╭────────────────────────────────────────────────────────╮
# │  BUTTON: RUN PIPELINE                                  │
# ╰────────────────────────────────────────────────────────╯
if st.button("🚀 Run Lead Generation"):

    # ── pre-flight
    if not OPENAI_API_KEY:
        st.error("OpenAI API key missing.")
        st.stop()
    if not uploaded_xlsx:
        st.error("Please upload an .xlsx CRM first.")
        st.stop()

    os.environ["OPENAI_API_KEY"] = OPENAI_API_KEY
    os.environ["LITELLM_OPENAI_API_KEY"] = OPENAI_API_KEY

    # ── 1. LOAD & PREPARE CRM ─────────────────────────────
    crm_df = pd.read_excel(uploaded_xlsx, engine="openpyxl")
    needed_cols = [
        "URL",
        "Timestamp Processed",
        "Page Type",
        "Company Name",
        "Contact Names",
        "Emails (GPT)",
        "Emails (EmailFinder)",
        "Emails (Contact-Based)",
        "Phone Numbers",
        "LinkedIn Profiles",
        "Investment Interests",
        "Match Rating (1-10)",
    ]
    for col in needed_cols:
        if col not in crm_df.columns:
            crm_df[col] = ""

    crm_df["URL"] = (crm_df["URL"].astype(str).str.strip().str.rstrip("/"))
    crm_df["Timestamp Processed"] = (
        crm_df["Timestamp Processed"].fillna("").astype(str).str.strip())

    # ── 2. CHECK IF WE NEED MORE URLS ────────────────────
    unproc_idx = crm_df.index[crm_df["Timestamp Processed"] == ""]
    missing = len(unproc_idx)

    if missing < num_leads:
        to_find = (num_leads - missing) * 3
        st.info(f"🔍 Only {missing} unprocessed; gathering {to_find} new URLs…")

        # one-off gather_urls
        ctx = {
            "investor_type": investor_type,
            "investment_product": investment_prod,
            "sector": sector,
            "company_info": company_info,
            "max_urls": to_find
        }
        agent_factory = AgentFactory("config/agents.yaml")
        task_factory = TaskFactory(Path("config/tasks.yaml"),
                                   agent_factory=agent_factory)
        gather = task_factory.build_by_id("gather_urls", ctx)
        crew = Crew(agents=agent_factory.build_all(),
                    tasks=[gather],
                    verbose=False)
        out = crew.kickoff()

        try:
            new_urls = json.loads(out.raw)["urls"]
        except Exception:
            st.error("Failed to parse gather_urls output.")
            new_urls = []

        # dedupe & append
        existing = set(crm_df["URL"])
        fresh = [
            u.rstrip("/") for u in new_urls
            if u.startswith("https://") and u not in existing
        ]
        if fresh:
            st.success(f"Adding {len(fresh)} new URLs to CRM")
            tail = pd.DataFrame({
                "URL": fresh,
                "Timestamp Processed": [""] * len(fresh)
            })
            crm_df = pd.concat([crm_df, tail], ignore_index=True)

        # recompute unprocessed
        unproc_idx = crm_df.index[crm_df["Timestamp Processed"] == ""]

    # pick exactly N to process
    selected_idxs = list(unproc_idx[:num_leads])
    urls_to_process = crm_df.loc[selected_idxs, "URL"].tolist()
    st.success(f"Will process {len(urls_to_process)} URLs (one at a time)")

    # prepare factories
    agent_factory = AgentFactory("config/agents.yaml")
    task_factory = TaskFactory(Path("config/tasks.yaml"),
                               agent_factory=agent_factory)

    # ── 3. LOOP OVER EACH URL ────────────────────────────
    for idx, url in zip(selected_idxs, urls_to_process):
        lead = {}
        ef_emails = []
        classified_page_type = ""

        st.write(f"🔗 Processing: {url}")

        # Attempt to safely fetch page
        html = U.safe_scrape(url)
        if html is None:
            crm_df.at[idx, "Page Type"] = "Skipped: Forbidden or Invalid Page"
            crm_df.at[
                idx,
                "Timestamp Processed"] = datetime.now(timezone.utc).isoformat() + "Z"
            st.warning(f"Skipping URL due to forbidden or invalid page: {url}")
            continue  # Skip to the next URL

        # Skip if URL is obviously a PDF
        if url.lower().endswith(".pdf"):
            st.warning(f"Skipping PDF URL: {url}")
            crm_df.at[
                idx,
                "Timestamp Processed"] = datetime.now(timezone.utc).isoformat() + "Z"
            crm_df.at[idx, "Page Type"] = "PDF_skipped"
            continue

        now = datetime.now(timezone.utc).isoformat() + "Z"

        # per‐URL context
        ctx_url = {
            "url": url,
            "urls": [url],
            "investor_type": investor_type,
            "investment_product": investment_prod,
            "sector": sector,
            "company_info": company_info,
            "max_pages": 5,
            "max_urls": 5,
            "timestamp_processed": now
        }

        # shim in quoted-key versions so if your YAML says { "url" } it still finds something
        for k, v in list(ctx_url.items()):
            ctx_url[f'"{k}"'] = v

        # debug print
        # st.write("DEBUG: building tasks with these context keys:", list(ctx_url.keys()))
        # st.json(ctx_url)

        # 3a) Classify this URL
        classify_task = task_factory.build_by_id("classify_url", ctx_url)
        classify_crew = Crew(agents=agent_factory.build_all(),
                             tasks=[classify_task],
                             verbose=False,
                             max_reruns=5)
        with st.expander("🔍 Classification output", expanded=False):
            classify_result = classify_crew.kickoff()
            # raw_output = getattr(classify_result, "raw", "") or ""
            if classify_result:
                st.code(classify_result.raw,
                        language="markdown")  # better format

        page_type = ""
        try:
            cls = {}
            raw_output = getattr(classify_result, "raw", "").strip()
            if raw_output:
                for line in raw_output.splitlines():
                    if ':' in line:
                        key, value = line.split(':', 1)
                        cls[key.strip()] = value.strip()
            page_type = cls.get("Site Type", "").lower().strip()
        except Exception as e:
            st.warning(f"Failed to parse page type: {e}")
            page_type = ""

        # if not page_type:
        #     st.warning(f"Could not classify {url}. Skipping.")
        #     crm_df.at[idx, "Page Type"] = "unknown"
        #     crm_df.at[idx, "Timestamp Processed"] = datetime.utcnow().isoformat() + "Z"
        #     continue

        # Write the Page Type immediately
        crm_df.at[idx, "Page Type"] = page_type

        # 3b) Depending on type, pick follow-ups
        if page_type == "article_page":
            st.info(f"Skipping article page: {url}")
            crm_df.at[
                idx,
                "Timestamp Processed"] = datetime.utcnow().isoformat() + "Z"
            continue

        if page_type == "investor_site":
            step_ids = ["process_investor_site"]

        else:
            step_ids = ["process_investor_site"]

        tasks = []
        for name in step_ids:
            try:
                tasks.append(task_factory.build_by_id(name, ctx_url))
            except Exception as e:
                st.error(f"Error constructing task '{name}': {e}")
                st.stop()
        crew = Crew(agents=agent_factory.build_all(),
                    tasks=tasks,
                    verbose=False,
                    max_reruns=5)

        with st.expander("🔍 Lead extraction output", expanded=False):
            run = crew.kickoff()
            raw_output = getattr(run, "raw", "")
            if raw_output:
                st.code(raw_output, language="markdown")

        # capture the agent prompts, responses, and debug prints
        # log_path = os.path.join("output", "agent_debug.txt")
        # with open(log_path, "a", encoding="utf-8") as logf:
        # stamp which URL we're now kicking off
        #     print(f"\n\n===RUNNING CREW FOR: {url}  @ {datetime.utcnow().isoformat()} ===\n", file=logf)
        # redirect bot stdout & stderr into our log file
        # with redirect_stdout(logf), redirect_stderr(logf):
        #     crew = Crew(agents=agent_factory.build_all(), tasks=tasks, verbose=True)
        #     run = crew.kickoff()

    # ── 4. PARSE Key:Value OUTPUT ───────────────────────
        raw_output = getattr(run, "raw", "") or ""
        if not raw_output.strip().startswith(
                "Company Name:") and "Summary:" in raw_output:
            st.warning(
                f"Output is a summary, not structured fields. Skipping URL: {url}"
            )
            crm_df.at[idx, "Page Type"] = "Summary Only"
            crm_df.at[
                idx,
                "Timestamp Processed"] = datetime.utcnow().isoformat() + "Z"
            continue

        # Parse Key: Value lines into a dictionary
        lead = {}
        for line in raw_output.strip().splitlines():
            if ':' in line:
                key, value = line.split(':', 1)
                lead[key.strip()] = value.strip()

        # Force add URL if missing
        if "URL" not in lead or not lead["URL"]:
            lead["URL"] = url

        # Sanity check if we actually got something
        if not lead.get("Company Name") or lead.get(
                "Company Name",
                "").lower() in {"n/a", "no suitable company found"}:
            st.warning(f"No suitable lead extracted from {url}")
            crm_df.at[
                idx,
                "Timestamp Processed"] = datetime.utcnow().isoformat() + "Z"
            continue

        # ── 5. WRITE BACK INTO CRM ───────────────────────
        field_map = {
            "URL": "URL",
            "Page Type": "Page Type",
            "Company Name": "Company Name",
            "Contact Names": "Contact Names",
            "Emails": "Emails (GPT)",
            "Phone Numbers": "Phone Numbers",
            "LinkedIn Profiles": "LinkedIn Profiles",
            "Investment Interests": "Investment Interests",
            "Match Rating": "Match Rating (1-10)",
            "Timestamp Processed": "Timestamp Processed",
        }

        # Reset all relevant fields FIRST:
        for field_key, crm_col in field_map.items():
            value = lead.get(field_key, "")  # default to blank if missing
            if value in (None, "", "N/A"):
                crm_df.at[idx, crm_col] = ""
            else:
                crm_df.at[idx, crm_col] = value

        # EmailFinder Lookup
        domain = url.split("://", 1)[-1].split("/")[0]
        names = (lead.get("Contact Names") or "").split(" | ")
        names = [name.strip() for name in names if name.strip()]
        ef_emails = ES.discover_emails(domain,
                                       candidate_names=names,
                                       max_pages=6,
                                       verify=False)
        crm_df.loc[idx, "Emails (EmailFinder)"] = " | ".join(ef_emails)

        # Email Finder based on Contact Names
        domain = url.split("://", 1)[-1].split("/")[0]
        names = (lead.get("Contact Names") or "").split(" | ")

        cleaned_names = []
        for name in names:
            name = name.strip()
            if name:
                name = re.sub(r'\s*\(.*?\)\s*', '', name)
                cleaned_names.append(name)

        ef_emails = U.discover_emails(domain,
                                      candidate_names=cleaned_names,
                                      max_pages=6,
                                      verify=False)
        crm_df.loc[idx, "Emails (Contact-Based)"] = " | ".join(ef_emails)

        # always ensure a timestamp if missing
        if not crm_df.loc[idx, "Timestamp Processed"]:
            crm_df.loc[
                idx,
                "Timestamp Processed"] = datetime.utcnow().isoformat() + "Z"

    # ── 6. SHOW & DOWNLOAD UPDATED CRM ───────────────────
    st.subheader("Updated CRM (first 30 rows)")
    st.dataframe(crm_df.head(30))

    # expose the raw agent log for download
    # with open("output/agent_debug.txt", "r", encoding="utf-8") as f:
    #     log_contents = f.read()
    # st.subheader("📝 Agent Debug Log")
    # with open("output/agent_debug.txt", "r", encoding="utf-8") as f:
    #     log_data = f.read()
    # st.download_button(
    #     "⬇️ Download agent debug log",
    #     log_data,
    #     file_name="agent_debug.txt",
    #     mime="text/plain",
    # )

    buf = io.BytesIO()
    crm_df.to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)
    st.download_button(
        "⬇️ Download updated CRM",
        buf,
        file_name=f"updated_crm_{datetime.utcnow():%Y%m%d%H%M}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    st.balloons()
