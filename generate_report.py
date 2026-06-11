"""
Workforce Analysis Report Generator
-------------------------------------
• Reads OLLAMA_API_KEY from .env
• Loads wohlig_document_template.html as the HTML shell
• Loads workforce_analysis_output.json as report data
• Uses Ollama cloud (llama3.3 — free tier) to generate rich narrative sections
• Renders a final HTML report → A4 PDF via WeasyPrint

Dependencies:
    pip install python-dotenv ollama weasyprint jinja2

Usage:
    python generate_report.py
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path

# ── third-party ──────────────────────────────────────────────────────────────
try:
    from dotenv import load_dotenv
except ImportError:
    sys.exit("Missing dependency: run  pip install python-dotenv")

try:
    from ollama import Client as OllamaClient
except ImportError:
    sys.exit("Missing dependency: run  pip install ollama")

try:
    from jinja2 import Environment, FileSystemLoader, BaseLoader
except ImportError:
    sys.exit("Missing dependency: run  pip install jinja2")

try:
    from weasyprint import HTML as WeasyprintHTML, CSS
    from weasyprint.text.fonts import FontConfiguration
except ImportError:
    sys.exit("Missing dependency: run  pip install weasyprint")

# ─────────────────────────────────────────────────────────────────────────────
# 1.  CONFIG
# ─────────────────────────────────────────────────────────────────────────────
BASE_DIR          = Path(__file__).parent
TEMPLATE_FILE     = BASE_DIR / "wohlig_document_template.html"
JSON_FILE         = BASE_DIR / "workforce_analysis_output.json"
OUTPUT_HTML_FILE  = BASE_DIR / "workforce_report.html"
OUTPUT_PDF_FILE   = BASE_DIR / "workforce_report.pdf"
OLLAMA_MODEL      = "llama3.3"          # free Ollama cloud model


# ─────────────────────────────────────────────────────────────────────────────
# 2.  LOAD .env
# ─────────────────────────────────────────────────────────────────────────────
load_dotenv(BASE_DIR / ".env")
api_key = os.getenv("OLLAMA_API_KEY", "").strip()
if not api_key:
    sys.exit(
        "OLLAMA_API_KEY not found in .env file.\n"
        "Add a line like:  OLLAMA_API_KEY=ollama_xxxxxxxxxxxxxxxx"
    )


# ─────────────────────────────────────────────────────────────────────────────
# 3.  LOAD INPUT FILES
# ─────────────────────────────────────────────────────────────────────────────
if not TEMPLATE_FILE.exists():
    sys.exit(f"Template not found: {TEMPLATE_FILE}")

if not JSON_FILE.exists():
    sys.exit(f"JSON data not found: {JSON_FILE}")

with open(TEMPLATE_FILE, "r", encoding="utf-8") as fh:
    template_source = fh.read()

with open(JSON_FILE, "r", encoding="utf-8") as fh:
    report_data: dict = json.load(fh)

print(f"✔  Loaded template : {TEMPLATE_FILE.name}")
print(f"✔  Loaded JSON data: {JSON_FILE.name}")


# ─────────────────────────────────────────────────────────────────────────────
# 4.  OLLAMA CLOUD CLIENT
# ─────────────────────────────────────────────────────────────────────────────
client = OllamaClient(
    host="https://api.ollama.ai",   # Ollama cloud endpoint
    headers={"Authorization": f"Bearer {api_key}"},
)


def ask_ollama(prompt: str, max_tokens: int = 800) -> str:
    """Send a prompt to Ollama cloud and return the response text."""
    response = client.chat(
        model=OLLAMA_MODEL,
        messages=[{"role": "user", "content": prompt}],
        options={"num_predict": max_tokens},
    )
    return response["message"]["content"].strip()


# ─────────────────────────────────────────────────────────────────────────────
# 5.  GENERATE AI NARRATIVE SECTIONS
# ─────────────────────────────────────────────────────────────────────────────
print("\n⏳  Generating AI narrative sections via Ollama cloud …")

data_summary = json.dumps(report_data, indent=2)[:3000]   # cap to avoid huge prompts

executive_summary = ask_ollama(
    f"You are a senior HR analyst. Based on the following workforce analysis data, "
    f"write a concise executive summary (3–5 sentences, professional tone).\n\n"
    f"Data:\n{data_summary}"
)
print("   ✔ Executive summary")

key_findings = ask_ollama(
    f"Based on this workforce analysis data, list 4–6 key findings as short, "
    f"impactful bullet points (use '•' prefix). No preamble.\n\nData:\n{data_summary}"
)
print("   ✔ Key findings")

recommendations = ask_ollama(
    f"Based on this workforce analysis data, provide 4–5 actionable strategic "
    f"recommendations for HR leadership. Use '→' prefix per item. No preamble.\n\n"
    f"Data:\n{data_summary}"
)
print("   ✔ Recommendations")

conclusion = ask_ollama(
    f"Write a brief concluding paragraph (2–3 sentences) for a workforce analysis "
    f"report based on this data. Professional, forward-looking tone.\n\n"
    f"Data:\n{data_summary}"
)
print("   ✔ Conclusion")


# ─────────────────────────────────────────────────────────────────────────────
# 6.  BUILD TEMPLATE CONTEXT
# ─────────────────────────────────────────────────────────────────────────────
def fmt_bullet_html(text: str, prefix: str = "•") -> str:
    """Convert prefix-delimited lines to <ul><li> HTML."""
    lines = [l.lstrip(prefix).strip() for l in text.splitlines() if l.strip().startswith(prefix)]
    if not lines:
        # fallback: split on newlines
        lines = [l.strip() for l in text.splitlines() if l.strip()]
    items = "".join(f"<li>{l}</li>" for l in lines)
    return f"<ul>{items}</ul>"


now = datetime.now()
context = {
    # ── meta ─────────────────────────────────────────────────────────────
    "report_title"        : report_data.get("report_title", "Workforce Analysis Report"),
    "report_date"         : now.strftime("%B %d, %Y"),
    "report_year"         : now.year,
    "organization"        : report_data.get("organization", report_data.get("company", "Organisation")),
    "prepared_by"         : report_data.get("prepared_by", "HR Analytics Team"),

    # ── ai sections ──────────────────────────────────────────────────────
    "executive_summary"   : executive_summary,
    "key_findings_html"   : fmt_bullet_html(key_findings, "•"),
    "recommendations_html": fmt_bullet_html(recommendations, "→"),
    "conclusion"          : conclusion,

    # ── raw data pass-through (template can use as needed) ────────────────
    "data"                : report_data,
}

# Flatten top-level JSON keys so they're directly accessible in the template
for k, v in report_data.items():
    if k not in context:
        context[k] = v


# ─────────────────────────────────────────────────────────────────────────────
# 7.  RENDER HTML
# ─────────────────────────────────────────────────────────────────────────────
env = Environment(loader=BaseLoader(), autoescape=False)
template = env.from_string(template_source)
rendered_html = template.render(**context)

# Inject A4 print CSS if not already present in the template
a4_css_block = """
<style>
  @page {
    size: A4;
    margin: 20mm 18mm 20mm 18mm;
  }
  body {
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 11pt;
    line-height: 1.6;
    color: #222;
  }
  @media print {
    .no-print { display: none !important; }
  }
</style>
"""

if "@page" not in rendered_html:
    rendered_html = rendered_html.replace("</head>", a4_css_block + "\n</head>", 1)
    if "</head>" not in rendered_html:
        rendered_html = a4_css_block + rendered_html

with open(OUTPUT_HTML_FILE, "w", encoding="utf-8") as fh:
    fh.write(rendered_html)

print(f"\n✔  HTML report saved → {OUTPUT_HTML_FILE.name}")


# ─────────────────────────────────────────────────────────────────────────────
# 8.  RENDER A4 PDF via WeasyPrint
# ─────────────────────────────────────────────────────────────────────────────
print("⏳  Generating A4 PDF …")

font_config = FontConfiguration()
additional_css = CSS(string="""
  @page {
    size: A4;
    margin: 20mm 18mm 20mm 18mm;
  }
""", font_config=font_config)

WeasyprintHTML(filename=str(OUTPUT_HTML_FILE)).write_pdf(
    target=str(OUTPUT_PDF_FILE),
    stylesheets=[additional_css],
    font_config=font_config,
)

print(f"✔  PDF  report saved → {OUTPUT_PDF_FILE.name}")
print("\n🎉  Done! Both files are ready:")
print(f"     HTML → {OUTPUT_HTML_FILE}")
print(f"     PDF  → {OUTPUT_PDF_FILE}")