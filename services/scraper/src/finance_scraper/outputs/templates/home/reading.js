const readingKey = 'finance.reading.v1';
async function loadReadingStates() {
  try {
    const r = await fetch('/api/reading');
    if (!r.ok) throw new Error();
    readingStates = await r.json();
    readingReady = true;
    document.getElementById('reading-status').textContent = '';
  } catch {
    readingReady = false;
    document.getElementById('reading-status').textContent =
      '閱讀狀態暫時無法載入，請重新整理後再修改。';
  }
}
async function updateReading(uid, field, button) {
  if (!readingReady) return;
  const card = button?.closest('[data-reading-uid]');
  if (card) card.querySelectorAll('[data-reading-action]').forEach((b) => (b.disabled = true));
  try {
    const r = await fetch('/api/events/' + encodeURIComponent(uid) + '/reading', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ [field]: !(readingStates[uid] || {})[field] }),
      keepalive: true,
    });
    if (!r.ok) throw new Error();
    readingStates[uid] = await r.json();
    renderFeedView();
  } catch {
    showToast('閱讀狀態儲存失敗，請重試。');
    if (card) card.querySelectorAll('[data-reading-action]').forEach((b) => (b.disabled = false));
  }
}
document.getElementById('feed-content').addEventListener('click', (e) => {
  const card = e.target.closest('[data-reading-uid]');
  if (!card) return;
  const button = e.target.closest('[data-reading-action]');
  if (button) {
    e.preventDefault();
    updateReading(card.dataset.readingUid, button.dataset.readingAction, button);
  } else if (
    e.target.closest('.card-title a') &&
    !(readingStates[card.dataset.readingUid] || {}).read
  ) {
    updateReading(card.dataset.readingUid, 'read');
  }
});
function saveReadingView() {
  if (!restoredPosition) return;
  try {
    const old = JSON.parse(localStorage.getItem(readingKey) || '{}');
    localStorage.setItem(
      readingKey,
      JSON.stringify({
        ...old,
        source: currentFeed.source,
        feed: currentFeed.feed_name,
        category: currentFeed.category_id,
        query: searchQuery,
        filter: contentFilter,
        reading: readingFilter,
      }),
    );
  } catch {}
}
function restoreReadingView() {
  try {
    const state = JSON.parse(localStorage.getItem(readingKey) || '{}');
    if (!state || typeof state !== 'object') return;
    if (new URL(location.href).searchParams.has('event')) return;
    if (state.source === null || typeof state.source === 'string')
      currentFeed = {
        source: state.source,
        category_id: state.category || null,
        feed_name: typeof state.feed === 'string' ? state.feed : null,
      };
    if (typeof state.query === 'string') {
      searchQuery = state.query;
      document.getElementById('feed-search').value = searchQuery;
    }
    if (['all', 'pending', 'ready'].includes(state.filter)) contentFilter = state.filter;
    if (['all', 'unread', 'read', 'later', 'hidden'].includes(state.reading)) {
      readingFilter = state.reading;
      document.getElementById('reading-filter').value = readingFilter;
    }
    document
      .querySelectorAll('[data-filter]')
      .forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.filter === contentFilter)));
  } catch {}
}
function restoreReadingPosition() {
  try {
    const state = JSON.parse(localStorage.getItem(readingKey) || '{}');
    const card = [...document.querySelectorAll('[data-reading-uid]')].find(
      (c) => c.dataset.readingUid === (new URL(location.href).searchParams.get('event') || state.uid),
    );
    if (card) {
      const group = card.closest('details');
      if (group) group.open = true;
      window.scrollTo(
        0,
        Math.max(
          0,
          window.scrollY + card.getBoundingClientRect().top - (Number(state.offset) || 0),
        ),
      );
    }
  } catch {}
  restoredPosition = true;
}
window.addEventListener(
  'scroll',
  () => {
    if (!restoredPosition) return;
    clearTimeout(readingSaveTimer);
    readingSaveTimer = setTimeout(() => {
      const cards = [...document.querySelectorAll('#feed-content [data-reading-uid]')].filter(
        (c) => c.getBoundingClientRect().height > 0,
      );
      const card = cards.find((c) => c.getBoundingClientRect().bottom > 0);
      if (card)
        try {
          const state = JSON.parse(localStorage.getItem(readingKey) || '{}');
          localStorage.setItem(
            readingKey,
            JSON.stringify({
              ...state,
              uid: card.dataset.readingUid,
              offset: card.getBoundingClientRect().top,
            }),
          );
        } catch {}
    }, 150);
  },
  { passive: true },
);
init();
