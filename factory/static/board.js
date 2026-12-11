// Compatibility for the streamlined board. New approvals have native revision targets.
(() => {
  if (/^\/[^/]+\/org\/?$/.test(location.pathname)) {
    const timer = setInterval(() => {
      if (!/\/agents\/all$/.test(location.pathname)) return;
      const chart = document.querySelector('button[aria-label="Org chart view"]');
      if (chart) {
        clearInterval(timer);
        chart.click();
      }
    }, 200);
    setTimeout(() => clearInterval(timer), 8000);
  }

  document.addEventListener('click', async (event) => {
    if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('a[data-testid="coordinator-decision-receipt"]');
    if (!link || link.origin !== location.origin) return;
    const match = link.href.match(/\/issues\/([\da-f-]{36})#interaction-([\da-f-]{36})$/i);
    if (!match) return;
    const [, issue, interaction] = match;
    const initialPage = location.pathname;
    try {
      const response = await fetch('/api/issues/' + issue + '/interactions');
      if (!response.ok) return;
      const item = (await response.json()).find(i => i.id === interaction);
      if (item?.status !== 'accepted' || item.payload?.target ||
          !/^scope\/[\da-f-]{36}$/i.test(item.idempotencyKey)) return;
      const key = 'scope-' + item.idempotencyKey.slice(6);
      const saved = await fetch('/api/issues/' + issue + '/documents/' + key);
      if (!saved.ok) return;
      const doc = await saved.json();
      if (doc.issueId !== issue || doc.latestRevisionNumber !== 1 ||
          !item.payload.detailsMarkdown || !doc.body.startsWith(item.payload.detailsMarkdown)) return;
      if (location.hash !== link.hash ||
          (location.pathname !== initialPage && location.pathname !== link.pathname)) return;
      location.hash = 'document-' + key + '&revision=' + encodeURIComponent(doc.latestRevisionId);
    } catch {
      // Keep the original Paperclip receipt if offline or missing evidence.
    }
  }, true);
})();
