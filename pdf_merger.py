import os, re, json, zipfile, threading, webbrowser, subprocess, sys
from flask import Flask, render_template_string, request, jsonify, send_file
from pypdf import PdfReader, PdfWriter

app = Flask(__name__)
app.secret_key = "ez_secret"
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".ez_merger_settings.json")

# ── Helpers ───────────────────────────────────────────────────────────────────
def int_to_roman(n):
    val = [1000,900,500,400,100,90,50,40,10,9,5,4,1]
    syb = ["M","CM","D","CD","C","XC","L","XL","X","IX","V","IV","I"]
    roman, i = '', 0
    while n > 0:
        for _ in range(n // val[i]):
            roman += syb[i]; n -= val[i]
        i += 1
    return roman

def get_matching_exhibit(report_name, ex_folder):
    if not ex_folder or not os.path.exists(ex_folder): return None
    exhibits = [f for f in os.listdir(ex_folder) if f.endswith('.pdf')]
    clean = re.sub(r'\d{4}|Q\d|\.pdf|copy', '', report_name, flags=re.IGNORECASE).strip()
    numbers = re.findall(r'\d+', clean)
    search_terms = [clean.lower()]
    for n in numbers:
        search_terms.append(clean.replace(n, int_to_roman(int(n))).lower())
    for ex in exhibits:
        if any(term in ex.lower() for term in search_terms):
            return ex
    return None

# ── Template ──────────────────────────────────────────────────────────────────
HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>EZ Report Merger</title>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #f0f2f5;
      min-height: 100vh;
      padding: 40px 24px;
      color: #1a1a2e;
    }

    .shell {
      max-width: 980px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    /* ── Header ── */
    .header {
      display: flex;
      align-items: center;
      gap: 14px;
    }
    .header-icon {
      width: 48px; height: 48px;
      background: linear-gradient(135deg, #0071e3, #0051a8);
      border-radius: 14px;
      display: flex; align-items: center; justify-content: center;
      font-size: 24px;
      box-shadow: 0 4px 14px rgba(0,113,227,.3);
      flex-shrink: 0;
    }
    .header-text h1 { font-size: 20px; font-weight: 700; letter-spacing: -.3px; }
    .header-text p  { font-size: 13px; color: #888; margin-top: 3px; }

    /* ── Card ── */
    .card {
      background: #fff;
      border-radius: 18px;
      box-shadow: 0 4px 24px rgba(0,0,0,.07);
      padding: 28px 32px;
    }

    .card-title {
      font-size: 13px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: .6px;
      color: #aaa;
      margin-bottom: 18px;
    }

    /* ── Folder rows ── */
    .folder-row {
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 14px;
    }
    .folder-row:last-of-type { margin-bottom: 0; }

    .folder-label {
      font-size: 12px;
      font-weight: 600;
      color: #888;
      margin-bottom: 6px;
      text-transform: uppercase;
      letter-spacing: .4px;
    }

    .folder-input-wrap { flex: 1; }

    input[type="text"] {
      width: 100%;
      padding: 10px 14px;
      border: 1.5px solid #e5e5ea;
      border-radius: 10px;
      font-size: 13.5px;
      font-family: inherit;
      color: #1a1a2e;
      background: #fafafa;
      outline: none;
      transition: border-color .18s, background .18s;
    }
    input[type="text"]:focus { border-color: #0071e3; background: #fff; }

    input[type="number"] {
      width: 100%;
      padding: 8px 10px;
      border: 1.5px solid #e5e5ea;
      border-radius: 8px;
      font-size: 13px;
      font-family: inherit;
      text-align: center;
      color: #1a1a2e;
      background: #fafafa;
      outline: none;
      transition: border-color .18s;
      -moz-appearance: textfield;
    }
    input[type="number"]::-webkit-inner-spin-button,
    input[type="number"]::-webkit-outer-spin-button { -webkit-appearance: none; }
    input[type="number"]:focus { border-color: #0071e3; background: #fff; }

    /* ── Output name row ── */
    .output-row {
      display: flex;
      align-items: flex-end;
      gap: 14px;
      margin-top: 16px;
      padding-top: 16px;
      border-top: 1px solid #f0f0f0;
    }
    .output-row .folder-input-wrap { flex: 1; }

    /* ── Buttons ── */
    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      padding: 10px 18px;
      border: none;
      border-radius: 10px;
      font-size: 13.5px;
      font-family: inherit;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: opacity .15s, transform .1s, box-shadow .15s;
      text-decoration: none;
    }
    .btn:active { transform: scale(.97); }
    .btn:disabled { opacity: .4; cursor: not-allowed; }

    .btn-ghost {
      background: #f0f2f5;
      color: #444;
      border: 1.5px solid #e5e5ea;
    }
    .btn-ghost:hover { background: #e8eaed; }

    .btn-refresh {
      background: #eef4ff;
      color: #0071e3;
      border: 1.5px solid #cce0ff;
      width: 100%;
      margin-top: 16px;
    }
    .btn-refresh:hover { background: #ddeeff; }

    .btn-merge {
      background: linear-gradient(135deg, #0071e3, #0051a8);
      color: #fff;
      width: 100%;
      padding: 14px;
      font-size: 15px;
      box-shadow: 0 4px 16px rgba(0,113,227,.3);
    }
    .btn-merge:hover { opacity: .92; }

    .btn-download {
      background: linear-gradient(135deg, #2ecc71, #27ae60);
      color: #fff;
      box-shadow: 0 4px 16px rgba(46,204,113,.28);
      padding: 14px 22px;
      font-size: 15px;
    }
    .btn-download:hover { opacity: .92; }

    /* ── Table ── */
    .table-wrap {
      overflow-x: auto;
      border-radius: 12px;
      border: 1.5px solid #f0f0f0;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13.5px;
    }

    thead tr {
      background: #f8f8fa;
    }

    th {
      padding: 11px 16px;
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: .5px;
      color: #aaa;
      text-align: left;
      border-bottom: 1.5px solid #f0f0f0;
    }

    td {
      padding: 11px 16px;
      border-bottom: 1px solid #f8f8fa;
      color: #333;
    }

    tbody tr:last-child td { border-bottom: none; }
    tbody tr:hover td { background: #fafbff; }

    .page-col { width: 140px; }

    .empty-state {
      text-align: center;
      padding: 40px 20px;
      color: #bbb;
      font-size: 14px;
    }
    .empty-state .empty-icon { font-size: 32px; margin-bottom: 10px; }

    /* ── Action row ── */
    .action-row {
      display: flex;
      gap: 12px;
      align-items: center;
      flex-wrap: wrap;
    }
    .action-row .btn-merge { flex: 1; min-width: 200px; }

    /* ── Log ── */
    .log-card {
      background: #16161e;
      border-radius: 14px;
      padding: 22px 24px;
      font-family: "SF Mono", "Menlo", "Consolas", monospace;
      font-size: 12.5px;
      color: #e0e0e0;
      max-height: 260px;
      overflow-y: auto;
      line-height: 1.8;
    }
    .log-title {
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: .6px;
      color: #666;
      margin-bottom: 14px;
      font-family: -apple-system, sans-serif;
    }
    .log-line { display: block; }
    .log-line.ok   { color: #2ecc71; }
    .log-line.warn { color: #f39c12; }
    .log-line.err  { color: #e74c3c; }
  </style>
</head>
<body>
<div class="shell">

  <!-- Header -->
  <div class="header">
    <div class="header-icon">📑</div>
    <div class="header-text">
      <h1>EquityZen Report Merger</h1>
      <p>Merge quarterly reports with exhibits in seconds</p>
    </div>
  </div>

  <form method="POST">

    <!-- Settings card -->
    <div class="card">
      <div class="card-title">Folders &amp; Settings</div>

      <div class="folder-row">
        <div class="folder-input-wrap">
          <div class="folder-label">Report Folder</div>
          <input type="text" id="report_path" name="report_path"
                 placeholder="/Users/you/Reports"
                 value="{{ settings.report_path }}">
        </div>
        <button type="button" class="btn btn-ghost" onclick="pickFolder('report_path')"
                style="margin-top:22px;">
          📁 Browse
        </button>
      </div>

      <div class="folder-row">
        <div class="folder-input-wrap">
          <div class="folder-label">Exhibit A Folder</div>
          <input type="text" id="exhibit_path" name="exhibit_path"
                 placeholder="/Users/you/Exhibits"
                 value="{{ settings.exhibit_path }}">
        </div>
        <button type="button" class="btn btn-ghost" onclick="pickFolder('exhibit_path')"
                style="margin-top:22px;">
          📁 Browse
        </button>
      </div>

      <div class="output-row">
        <div class="folder-input-wrap">
          <div class="folder-label">Output Folder Name <span style="font-weight:400; text-transform:none; letter-spacing:0;">(saved to Desktop)</span></div>
          <input type="text" name="output_name" value="{{ settings.output_name }}"
                 placeholder="Final_Merged">
        </div>
        <button type="submit" name="action" value="refresh" class="btn btn-refresh"
                style="width:auto; margin-top:22px;">
          🔄 Refresh File List
        </button>
      </div>
    </div>

    <!-- Reports table card -->
    <div class="card">
      <div class="card-title">Set Insertion Points</div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Report File</th>
              <th class="page-col" style="text-align:center;">Insert After Page #</th>
            </tr>
          </thead>
          <tbody>
            {% if reports %}
              {% for r in reports %}
              <tr>
                <td>{{ r }}</td>
                <td class="page-col">
                  <input type="number" name="page_{{ r }}"
                         value="{{ settings.pages.get(r, '') }}" min="1">
                </td>
              </tr>
              {% endfor %}
            {% else %}
              <tr>
                <td colspan="2">
                  <div class="empty-state">
                    <div class="empty-icon">📂</div>
                    Select a report folder and click <strong>Refresh File List</strong> to load files.
                  </div>
                </td>
              </tr>
            {% endif %}
          </tbody>
        </table>
      </div>
    </div>

    <!-- Actions -->
    <div class="action-row">
      <button type="submit" name="action" value="merge" class="btn btn-merge">
        ⚡ Run Merge Process
      </button>
      {% if show_download %}
      <a href="/download" class="btn btn-download">⬇ Download ZIP</a>
      {% endif %}
    </div>

  </form>

  <!-- Log -->
  {% if results %}
  <div>
    <div class="log-title">Output Log</div>
    <div class="log-card">
      {% for line in results %}
        {% if line.startswith('✅') %}
          <span class="log-line ok">{{ line }}</span>
        {% elif line.startswith('⚠️') %}
          <span class="log-line warn">{{ line }}</span>
        {% else %}
          <span class="log-line err">{{ line }}</span>
        {% endif %}
      {% endfor %}
    </div>
  </div>
  {% endif %}

</div>

<script>
function pickFolder(fieldId) {
  fetch('/select_folder', { method: 'POST' })
    .then(r => r.json())
    .then(data => {
      if (data.path) {
        document.getElementById(fieldId).value = data.path;
        if (fieldId === 'report_path') {
          // Auto-submit refresh so the file list updates immediately
          const btn = document.createElement('button');
          btn.name = 'action'; btn.value = 'refresh';
          btn.style.display = 'none';
          document.querySelector('form').appendChild(btn);
          btn.click();
        }
      }
    });
}
</script>
</body>
</html>"""

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/", methods=["GET", "POST"])
def index():
    settings = {"report_path": "", "exhibit_path": "", "output_name": "Final_Merged", "pages": {}}
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE) as f: settings = json.load(f)
        except: pass

    if request.method == "POST":
        action = request.form.get("action")
        settings.update({
            "report_path":  request.form.get("report_path", "").strip(),
            "exhibit_path": request.form.get("exhibit_path", "").strip(),
            "output_name":  request.form.get("output_name", "Final_Merged").strip(),
        })
        try:
            with open(SETTINGS_FILE, "w") as f: json.dump(settings, f)
        except: pass

        reports = []
        if os.path.isdir(settings["report_path"]):
            reports = sorted([f for f in os.listdir(settings["report_path"]) if f.endswith('.pdf')])

        if action == "refresh":
            return render_template_string(HTML, settings=settings, reports=reports)

        results, page_mapping = [], {}
        for r in reports:
            v = request.form.get(f"page_{r}")
            if v: page_mapping[r] = v
        settings["pages"] = page_mapping

        out_dir = os.path.join(os.path.expanduser("~"), "Desktop", settings["output_name"])
        os.makedirs(out_dir, exist_ok=True)

        for r in reports:
            ex_file = get_matching_exhibit(r, settings["exhibit_path"])
            p_input = page_mapping.get(r)
            if ex_file and p_input:
                try:
                    insert_at = int(p_input) - 1
                    writer = PdfWriter()
                    with open(os.path.join(settings["report_path"], r), "rb") as rf, \
                         open(os.path.join(settings["exhibit_path"], ex_file), "rb") as ef:
                        reader, ex_reader = PdfReader(rf), PdfReader(ef)
                        for i, page in enumerate(reader.pages):
                            writer.add_page(page)
                            if i == insert_at:
                                for ep in ex_reader.pages: writer.add_page(ep)
                        with open(os.path.join(out_dir, r), "wb") as f: writer.write(f)
                    results.append(f"✅ {r} merged with {ex_file}")
                except Exception as e:
                    results.append(f"❌ Error {r}: {e}")
            else:
                results.append(f"⚠️ Skipped {r} (missing page # or exhibit)")

        return render_template_string(HTML, settings=settings, reports=reports,
                                      results=results, show_download=True)

    reports = []
    if os.path.isdir(settings["report_path"]):
        reports = sorted([f for f in os.listdir(settings["report_path"]) if f.endswith('.pdf')])
    return render_template_string(HTML, settings=settings, reports=reports)

@app.route("/select_folder", methods=["POST"])
def select_folder():
    proc = subprocess.run(
        ['osascript', '-e', 'POSIX path of (choose folder)'],
        capture_output=True, text=True
    )
    path = proc.stdout.strip()
    return jsonify({"path": path if proc.returncode == 0 and path else None})

@app.route("/download")
def download():
    try:
        with open(SETTINGS_FILE) as f: settings = json.load(f)
        path = os.path.join(os.path.expanduser("~"), "Desktop", settings["output_name"])
        zip_path = path + ".zip"
        if os.path.exists(path):
            with zipfile.ZipFile(zip_path, 'w') as z:
                for fn in os.listdir(path):
                    if fn.endswith('.pdf'): z.write(os.path.join(path, fn), fn)
            return send_file(zip_path, as_attachment=True)
    except: pass
    return "Error: output folder not found.", 404

# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    PORT = 5001
    url  = f"http://localhost:{PORT}"
    print(f"\n✅  EZ Report Merger  →  {url}")
    print("   Press Ctrl+C to stop.\n")
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(debug=False, port=PORT)
