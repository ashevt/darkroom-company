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
