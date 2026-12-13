"""Small DOM contract for Paperclip 2026.1207.0. Also run against the npm UI on upgrades."""
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

CSS = Path(__file__).resolve().parents[2] / "factory/static/approvals.css"
MEASURE = """panel => {
  const name = panel.querySelector('div.flex > span + span');
  const field = panel.querySelector('textarea').getBoundingClientRect();
  const buttons = [...panel.querySelectorAll('[data-attention-actions] button')]
    .map(b => b.getBoundingClientRect());
  return {
    name: name.innerText,
    fits: panel.scrollWidth <= panel.clientWidth && name.scrollWidth <= name.clientWidth,
    gap: Math.min(...buttons.map(b => b.top)) - field.bottom,
    distinct: buttons.length === 3 && buttons.every((b,i) =>
      b.width > 0 && b.height > 0 && buttons.slice(i+1).every(c =>
        b.bottom <= c.top || b.right <= c.left))
  }
}"""


def render(name):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 320, "height": 640})
        page.set_content("""
          <style>
            .flex {display:flex;gap:8px} textarea {display:block}
            button {padding:10px;white-space:nowrap}
          </style>
          <div data-coordinator-review-panel data-artifact="approval">
            <div><div><div class="flex"><span>Name</span><span></span></div></div></div>
            <div class="coordinator-review-actions">
              <textarea></textarea>
              <div data-attention-actions class="flex"><span></span><div class="flex">
                <button>Request revision</button><button>Reject</button><button>Approve</button>
              </div></div>
            </div>
          </div>""")
        page.locator("span + span").evaluate("(el, name) => el.textContent = name", name)
        page.add_style_tag(path=CSS)
        return page.locator("[data-coordinator-review-panel]").evaluate(MEASURE)


EDGES = """inbox => {
  const bounds = selector => {
    const rect = inbox.querySelector(selector).getBoundingClientRect();
    return [Math.round(rect.left), Math.round(rect.right)];
  };
  return {
    toolbar: bounds('[data-canonical-toolbar="inbox"]'),
    count: bounds('[data-needs-you-summary]'),
    card: bounds('[data-attention-card]')
  };
}"""


def measure_feed():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_content("""
          <style>
            .coordinator-needs-you:not([data-coordinator-decision-history]) >
              :not([role=toolbar],[data-inbox-folders]) {max-width:896px;margin-inline:auto}
          </style>
          <main class="coordinator-needs-you">
            <div role="toolbar" data-canonical-toolbar="inbox">Search</div>
            <p data-needs-you-summary>1 decision</p>
            <div><article data-attention-card>Review</article></div>
          </main>""")
        page.add_style_tag(path=CSS)
        sizes = []
        for width in (1520, 1024, 390):
            page.set_viewport_size(dict(width=width, height=800))
            sizes.append(page.locator("main").evaluate(EDGES))
        return sizes
