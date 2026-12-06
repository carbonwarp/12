/* The whole runtime in one file: config · core · features.
   Each feature owns its DOM, state and listeners, talks to nothing else, and quietly does nothing
   if its markup is missing. To remove one: delete its function and its entry in FEATURES.
   Nothing here touches the DOM at load time, so .astro frontmatter can import the pure config below. */

/* ───────── config (pure data + class strings; edit freely) ───────── */

export const CONFIG = {
  storageKey: 'homepage-settings-v2', notesKey: 'homepage-notes-v1', todosKey: 'homepage-todos-v1',
  feedCacheKey: 'homepage-feed-v2', ogCacheKey: 'homepage-og-v1', iconCacheKey: 'homepage-icons-v1',
  feedTtlMs: 6 * 60 * 60 * 1000,  // posts are reused for 6 hours; only ↻ Refresh (or expiry) fetches new ones
  iconTtlMs: 30 * 24 * 60 * 60 * 1000,  // search-engine / link icons are kept for 30 days
  openInNewTab: false,            // true = search results and cards open in a new tab
  fetchPreviewImages: true        // look up preview images for Hacker News links
};

export const GROUPS = [
  { id: 'search', label: 'Search engines', singular: 'Search engine', placeholder: 'Search the web…', verb: 'Searching with' },
  { id: 'ai',     label: 'AI',             singular: 'AI assistant',  placeholder: 'Ask anything…',  verb: 'Asking' }
];

// %s is replaced by the query. Icons come from the site's favicon.
export const BUILTIN_TARGETS = [
  { id: 'google',     group: 'search', name: 'Google',       url: 'https://www.google.com/search?q=%s' },
  { id: 'duckduckgo', group: 'search', name: 'DuckDuckGo',   url: 'https://duckduckgo.com/?q=%s' },
  { id: 'bing',       group: 'search', name: 'Bing',         url: 'https://www.bing.com/search?q=%s' },
  { id: 'brave',      group: 'search', name: 'Brave Search', url: 'https://search.brave.com/search?q=%s' },
  { id: 'ecosia',     group: 'search', name: 'Ecosia',       url: 'https://www.ecosia.org/search?q=%s' },
  { id: 'wikipedia',  group: 'search', name: 'Wikipedia',    url: 'https://en.wikipedia.org/w/index.php?search=%s' },
  { id: 'claude',     group: 'ai',     name: 'Claude',       url: 'https://claude.ai/new?q=%s' },
  { id: 'duckai',     group: 'ai',     name: 'Duck.ai',      url: 'https://duck.ai/?q=%s' },
  { id: 'leo',        group: 'ai',     name: 'Brave Leo',    url: 'https://search.brave.com/ask?q=%s' },
  { id: 'chatgpt',    group: 'ai',     name: 'ChatGPT',      url: 'https://chatgpt.com/?q=%s' }
];

export const QUICK_LINKS = [{ name: 'Carbonwarp.com', url: 'https://carbonwarp.com/' }];

export const BACKGROUNDS = [
  { id: 'default', label: 'Default', colors: ['#182628', '#284246', '#172326'] },
  { id: 'violet',  label: 'Violet',  colors: ['#211d28', '#3b3042', '#241f2b'] },
  { id: 'copper',  label: 'Copper',  colors: ['#262624', '#2d2c29', '#222321'] },
  { id: 'ember',   label: 'Ember',   colors: ['#2b211d', '#503328', '#251d19'] }
];

// Page background strings, used by Base.astro (build time) and the background feature (runtime).
export const backgroundCss = bg =>
  `radial-gradient(ellipse at 72% 15%,#a8111a26,transparent 38%),linear-gradient(135deg,${bg.colors.join(',')})`;
export const imageCss = url => `linear-gradient(#0009,#0009),url("${url}")`;

// Custom checkbox, shared by Notes.astro and the to-do rows. Add checked:border-* / bg-* / after:text-* where used.
export const CHECKBOX =
  'appearance-none grid size-[17px] flex-none cursor-pointer place-items-center rounded-[5px] border-[1.5px] border-faintest bg-transparent ' +
  "checked:after:content-['✓'] checked:after:text-[12px] checked:after:leading-none checked:after:font-extrabold " +
  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent';

/* ───────── core (tiny helpers every feature may use) ───────── */

const $ = id => document.getElementById(id);
const on = (target, type, fn, opts) => target?.addEventListener(type, fn, opts);
const put = (id, text) => { const n = $(id); if (n) n.textContent = text; };
const uid = () => crypto.randomUUID?.() ?? String(Date.now() + Math.random());
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const letter = name => name[0].toUpperCase();

function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  Object.assign(n, props);
  n.append(...kids);
  return n;
}

/* localStorage with JSON. A feature that caches data registers its key in `volatile`; if a write
   fails (quota), those caches are dropped and the write retried, so no feature needs to know about another. */
const volatile = new Set();
const store = {
  get(key, fallback) { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; } },
  set(key, value) {
    const write = () => { try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch { return false; } };
    if (write()) return true;
    volatile.forEach(k => { try { localStorage.removeItem(k); } catch {} });
    return write();
  }
};

/* One settings object persisted under CONFIG.storageKey. `background` owns background/backgroundImage,
   `search` owns custom/defaultId. Filled by start(). */
const settings = {};
const saveSettings = () => store.set(CONFIG.storageKey, settings) || toast('Could not save settings. The image may be too large.');

let toastTimer;
function toast(msg) {
  const t = $('toast');
  if (!t) return;
  t.textContent = msg;
  t.toggleAttribute('data-show', true);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.toggleAttribute('data-show', false), 2300);
}

const go = url => CONFIG.openInNewTab ? window.open(url, '_blank', 'noopener') : location.assign(url);
const hostOf = url => { try { return new URL(String(url).replaceAll('%s', 'x')).hostname.replace(/^www\./, ''); } catch { return ''; } };
const compact = n => new Intl.NumberFormat(undefined, { notation: 'compact' }).format(n || 0);

function timeAgo(iso) {
  const s = (Date.now() - new Date(iso)) / 1000;
  if (!isFinite(s)) return '';
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

function gradientFor(seed) {
  let h = 0;
  for (const c of seed) h = (h * 31 + c.charCodeAt(0)) % 360;
  return `linear-gradient(135deg,hsl(${h} 30% 24%),hsl(${(h + 40) % 360} 34% 14%))`;
}

async function getJson(url, timeout = 9000) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeout);
  try {
    const r = await fetch(url, { signal: ctl.signal });
    if (!r.ok) throw new Error(r.status);
    return await r.json();
  } finally { clearTimeout(timer); }
}

/* Favicons. With keep=true (search engines, quick links) the icon is stored as a data URL, so after the
   first visit it appears instantly with no network. Sources: Google's icon service, then DuckDuckGo's,
   then a letter. If a source can't be read as data (CORS), it is shown as a plain image and not stored. */
let icons, iconsTimer;
volatile.add(CONFIG.iconCacheKey);   // droppable if storage fills up; it just refetches
const iconCache = () => icons ??= store.get(CONFIG.iconCacheKey, {});
const toDataUrl = blob => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(blob); });

const inflight = new Map();   // one request per host, even if several places ask at once
const fetchIcon = (host, sources) => {
  if (!inflight.has(host)) inflight.set(host, loadIcon(host, sources).finally(() => inflight.delete(host)));
  return inflight.get(host);
};

async function loadIcon(host, sources) {
  for (const src of sources) {
    try {
      const r = await fetch(src, { referrerPolicy: 'no-referrer' });
      const blob = r.ok && await r.blob();
      if (!blob || !blob.size || !blob.type.startsWith('image/')) continue;
      const d = await toDataUrl(blob);
      iconCache()[host] = { d, t: Date.now() };
      clearTimeout(iconsTimer);
      iconsTimer = setTimeout(() => store.set(CONFIG.iconCacheKey, icons), 300);
      return d;
    } catch { /* blocked or offline: try the next source */ }
  }
}

function favicon(host, fallback, keep = false) {
  const img = el('img', { alt: '', className: 'block object-contain', decoding: 'async', referrerPolicy: 'no-referrer' });
  const sources = [
    `https://www.google.com/s2/favicons?domain=${encodeURIComponent(host)}&sz=64`,
    `https://icons.duckduckgo.com/ip3/${encodeURIComponent(host)}.ico`
  ];
  let i = 0;
  const next = () => i < sources.length ? (img.src = sources[i++]) : img.replaceWith(fallback);   // plain <img> chain
  img.onerror = next;
  const hit = iconCache()[host];
  if (hit && (!keep || Date.now() - hit.t < CONFIG.iconTtlMs)) img.src = hit.d;                    // cached: no network
  else if (keep) fetchIcon(host, sources).then(d => (d || hit?.d) ? (img.src = d || hit.d) : next());  // fetch + store
  else next();
  return img;
}

// Light backing so dark favicons stay visible; `cls` sets size + radius.
const iconTile = (host, fallback, cls = '', keep = false) =>
  el('span', { className: `icon-tile ${cls}`.trim() }, host ? favicon(host, fallback, keep) : fallback);

/* ───────── features ───────── */

function clock() {
  put('clock', new Intl.DateTimeFormat(undefined, { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date()));
}

/* Two arms that draw inward, then curl away. */
function spiral() {
  const root = $('spiral');
  if (!root) return;
  const [turns, outer, inner, steps] = [2.6, 46, 3, 150];
  let d = '';
  for (let i = 0; i <= steps; i++) {
    const k = i / steps, a = k * turns * 2 * Math.PI, r = outer - (outer - inner) * k;
    d += `${i ? 'L' : 'M'}${(50 + r * Math.cos(a)).toFixed(2)} ${(50 + r * Math.sin(a)).toFixed(2)} `;
  }
  d = d.trim();
  const ARM = 'animate-curl fill-none stroke-3 [stroke-dasharray:1_1] [stroke-linecap:round] motion-reduce:animate-none motion-reduce:[stroke-dashoffset:0]';
  root.innerHTML = `
    <svg viewBox="0 0 100 100" focusable="false">
      <defs>
        <linearGradient id="sgA" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f08a91"/><stop offset="1" stop-color="#a8111a"/></linearGradient>
        <linearGradient id="sgB" x1="1" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#eeeae2"/><stop offset="1" stop-color="#9a958b"/></linearGradient>
      </defs>
      <g class="origin-[50px_50px] animate-spin-slow motion-reduce:animate-none">
        <path class="${ARM}" pathLength="1" d="${d}" stroke="url(#sgA)"/>
        <path class="${ARM}" style="animation-delay:-1.9s" pathLength="1" d="${d}" stroke="url(#sgB)" transform="rotate(180 50 50)"/>
      </g>
      <circle class="origin-[50px_50px] animate-pulse-core fill-accent-soft motion-reduce:animate-none" cx="50" cy="50" r="2.2"/>
    </svg>`;
}

/* The customize drawer's open/close. Its sections belong to the features that fill them. */
function drawer() {
  const d = $('drawer'), overlay = $('overlay');
  if (!d) return;
  const set = open => {
    overlay?.toggleAttribute('data-open', open);
    d.toggleAttribute('data-open', open);
    d.toggleAttribute('inert', !open);          // a closed drawer must not be tabbable
    d.setAttribute('aria-hidden', String(!open));
  };
  on($('openSettings'), 'click', () => set(true));
  on($('closeSettings'), 'click', () => set(false));
  on(overlay, 'click', () => set(false));
  on(document, 'keydown', e => e.key === 'Escape' && set(false));
}

/* Page background: colour swatches, own image, reset. (Base.astro applies the saved one before first paint.) */
function background() {
  const swatches = $('swatches'), file = $('backgroundFile');

  const apply = () => {
    const bg = BACKGROUNDS.find(b => b.id === settings.background) || BACKGROUNDS[0];
    const root = document.documentElement.style;
    root.setProperty('--bg-base', bg.colors[0]);   // sidebar, cards and panels are tinted from this
    root.setProperty('--page-bg', settings.backgroundImage ? imageCss(settings.backgroundImage) : backgroundCss(bg));
    swatches?.querySelectorAll('button').forEach(b =>
      b.setAttribute('aria-pressed', String(b.dataset.bg === settings.background && !settings.backgroundImage)));
  };
  const set = (id, image = '') => { settings.background = id; settings.backgroundImage = image; saveSettings(); apply(); };

  swatches?.replaceChildren(...BACKGROUNDS.map(b => {
    const s = el('button', {
      className: 'h-[35px] w-[42px] rounded-[9px] border-2 border-transparent aria-pressed:border-accent-soft aria-pressed:outline-2 aria-pressed:outline-accent/25',
      type: 'button', title: b.label
    });
    s.dataset.bg = b.id;
    s.setAttribute('aria-label', b.label);
    s.style.background = `linear-gradient(135deg,${b.colors[0]},${b.colors[1]})`;
    s.onclick = () => set(b.id);
    return s;
  }));

  on($('removeBackground'), 'click', () => { set('default'); if (file) file.value = ''; toast('Background reset'); });
  on(file, 'change', e => {
    const f = e.target.files[0];
    if (!f) return;
    if (!f.type.startsWith('image/') || f.size > 3 * 1024 * 1024) return toast('Choose an image smaller than 3 MB.');
    const r = new FileReader();
    r.onload = () => { set(settings.background, r.result); toast('Background updated'); };
    r.readAsDataURL(f);
  });
  apply();
}

/* Search targets: the sidebar list, the search box, the "add to sidebar" form and the default picker.
   They share one selection, so they live together. */
function search() {
  const ENGINE = 'flex items-center gap-[11px] rounded-[11px] border border-transparent px-2.5 py-2 text-left text-ink-dim hover:bg-white/5 hover:text-ink aria-pressed:border-accent/22 aria-pressed:bg-accent/12 aria-pressed:text-blush max-compact:justify-center max-compact:px-1 max-compact:py-1.5';
  const ENGINE_ICON = 'size-7 rounded-[9px] text-xs [&>img]:size-[18px] max-compact:size-[34px] max-compact:[&>img]:size-[21px]';
  // on narrow screens the group label collapses into a thin divider (and the first one disappears)
  const GROUP_LABEL = 'px-[11px] pb-2.5 text-[10px] font-bold tracking-[1.45px] text-faint uppercase max-compact:mx-2.5 max-compact:mb-2.5 max-compact:h-px max-compact:overflow-hidden max-compact:bg-line max-compact:p-0 max-compact:text-[0px] group-first/rail:max-compact:hidden';

  settings.custom = (Array.isArray(settings.custom) ? settings.custom : [])
    .filter(t => t && t.id && t.name && typeof t.url === 'string' && GROUPS.some(g => g.id === t.group));
  const all = () => [...BUILTIN_TARGETS, ...settings.custom];
  const byId = id => all().find(t => t.id === id) || BUILTIN_TARGETS[0];
  const group = id => GROUPS.find(g => g.id === id) || GROUPS[0];
  if (!all().some(t => t.id === settings.defaultId)) settings.defaultId = 'google';
  let active = settings.defaultId;

  const rail = $('railSections'), query = $('query'), defaults = $('defaultTarget');

  function renderRail() {
    rail?.replaceChildren(...GROUPS.map(g => {
      const nav = el('nav', { className: 'flex flex-col gap-1' }, ...all().filter(t => t.group === g.id).map(t => {
        const b = el('button', { className: ENGINE, type: 'button', title: t.name },
          iconTile(hostOf(t.url), letter(t.name), ENGINE_ICON, true),
          el('span', { className: 'truncate text-[13px] font-[550] max-compact:hidden', textContent: t.name }));
        b.dataset.id = t.id;
        b.setAttribute('aria-pressed', String(t.id === active));
        return b;
      }));
      nav.setAttribute('aria-label', g.label);
      return el('section', { className: 'group/rail mb-[18px]' }, el('div', { className: GROUP_LABEL, textContent: g.label }), nav);
    }));
  }

  function renderBar() {
    const t = byId(active), g = group(t.group), host = hostOf(t.url);
    $('selectedIcon')?.replaceChildren(host ? favicon(host, letter(t.name), true) : letter(t.name));
    if (query) query.placeholder = g.placeholder;
    put('hintVerb', g.verb);
    put('selectedName', t.name);
  }

  function renderManaged() {
    $('managedTargets')?.replaceChildren(...settings.custom.map(t => {
      const remove = el('button', { className: 'border-0 bg-transparent text-[11px] text-accent-soft', type: 'button', textContent: 'Remove' });
      remove.onclick = () => {
        settings.custom = settings.custom.filter(x => x.id !== t.id);
        if (settings.defaultId === t.id) settings.defaultId = 'google';
        if (active === t.id) active = settings.defaultId;
        saveSettings(); render();
      };
      return el('div', { className: 'flex items-center justify-between gap-2.5 border-b border-white/5 py-[9px] text-xs' },
        el('span', {}, t.name, el('small', { className: 'ml-1.5 text-faint', textContent: group(t.group).singular })), remove);
    }));
  }

  function renderDefaults() {
    if (!defaults) return;
    defaults.replaceChildren(...GROUPS.map(g => el('optgroup', { label: g.label },
      ...all().filter(t => t.group === g.id).map(t => el('option', { value: t.id, textContent: t.name })))));
    defaults.value = settings.defaultId;
  }

  function render() { renderRail(); renderBar(); renderManaged(); renderDefaults(); }

  function select(id) {
    if (!all().some(t => t.id === id)) return;
    active = id;
    renderRail(); renderBar();
    query?.focus();
  }

  function addTarget() {
    const name = $('targetName').value.trim(), url = $('targetUrl').value.trim();
    const fail = msg => put('targetError', msg);
    fail('');
    if (!name) return fail('Enter a name.');
    if (!url.includes('%s')) return fail('The URL must contain %s where the query goes.');
    let parsed; try { parsed = new URL(url.replaceAll('%s', 'sample')); } catch {}
    if (!parsed || !['https:', 'http:'].includes(parsed.protocol)) return fail('Enter a valid HTTP or HTTPS URL.');
    const id = 'custom-' + uid();
    settings.custom.push({ id, group: $('targetGroup').value, name, url });
    saveSettings();
    active = id;
    render();
    $('targetName').value = $('targetUrl').value = '';
    toast(`${name} added`);
  }

  $('targetGroup')?.replaceChildren(...GROUPS.map(g => el('option', { value: g.id, textContent: g.singular })));
  on(rail, 'click', e => { const b = e.target.closest('button[data-id]'); if (b) select(b.dataset.id); });
  on($('addTarget'), 'click', addTarget);
  on(defaults, 'change', e => { settings.defaultId = e.target.value; saveSettings(); select(settings.defaultId); toast('Default updated'); });
  on($('searchForm'), 'submit', e => {
    e.preventDefault();
    const q = query.value.trim();
    if (q) go(byId(active).url.replaceAll('%s', encodeURIComponent(q)));
  });
  on(document, 'keydown', e => {
    if (e.key === '/' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) { e.preventDefault(); query?.focus(); }
  });
  render();
}

function quickLinks() {
  $('quickLinks')?.replaceChildren(...QUICK_LINKS.map(q => {
    const a = el('a', { className: 'inline-flex items-center gap-2 rounded-full border border-white/12 bg-white/5 py-2 pr-3.5 pl-[9px] text-xs text-ink-dim hover:bg-white/8 hover:text-white', href: q.url, rel: 'noopener noreferrer' },
      iconTile(hostOf(q.url), letter(q.name), 'size-5 rounded-[7px] text-[10px] [&>img]:size-[13px]', true), `${q.name} ↗`);
    if (CONFIG.openInNewTab) a.target = '_blank';
    return a;
  }));
}

/* Notepad panel: autosave, edit/read modes, resize grip, docks to the right edge on wide screens. */
function notes() {
  const [text, read, panel, toggle, status, grip, clear, mEdit, mRead, wrap] =
    ['notesText', 'notesRead', 'notesPanel', 'notesToggle', 'notesStatus', 'notesGrip', 'notesClear', 'modeEdit', 'modeRead', 'notes'].map($);
  if (!panel) return;
  const saved = { text: '', open: false, w: 0, h: 0, ...store.get(CONFIG.notesKey, {}) };
  const MIN = { w: 240, h: 300 };
  const dockMq = matchMedia('(min-width: 1280px)');   // wide screens: dock to the right edge and stay open
  let editing = true;

  const write = () => store.set(CONFIG.notesKey, saved);
  const label = () => `Saved · ${text.value.length} char${text.value.length === 1 ? '' : 's'}`;
  const flush = () => { saved.text = text.value; status.textContent = write() ? label() : 'Not saved (browser storage blocked)'; };

  function updateDock() {                              // reserve room so the page never sits under the notes
    document.documentElement.style.setProperty('--dock', !dockMq.matches ? '0px' : panel.hidden ? '22px' : (panel.offsetWidth + 44) + 'px');
  }

  function renderRead() {
    read.toggleAttribute('data-empty', !text.value);
    read.replaceChildren(...(!text.value ? ['Nothing here yet.'] : text.value.split(/(https?:\/\/[^\s<]+)/g).map((part, i) =>
      i % 2 ? el('a', { className: 'text-accent-soft underline', href: part, target: '_blank', rel: 'noopener noreferrer', textContent: part }) : part)));
  }

  function setMode(edit) {
    editing = edit;
    text.hidden = !edit; read.hidden = edit; clear.hidden = !edit;
    mEdit.setAttribute('aria-pressed', String(edit));
    mRead.setAttribute('aria-pressed', String(!edit));
    if (edit) text.focus(); else renderRead();
  }

  function setOpen(open, persist = true) {
    panel.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    toggle.title = open ? 'Hide panel' : 'Show panel';
    updateDock();
    if (persist) { saved.open = open; write(); if (open && editing) text.focus(); }
  }

  // Drag the bottom-left corner to resize. The size is saved and clamped by CSS on small screens.
  on(grip, 'pointerdown', e => {
    e.preventDefault();
    grip.setPointerCapture(e.pointerId);
    const r = panel.getBoundingClientRect(), sx = e.clientX, sy = e.clientY;
    const maxW = Math.max(MIN.w, dockMq.matches ? Math.min(560, innerWidth - 796) : Math.min(720, innerWidth - 290));
    const maxH = Math.max(MIN.h, innerHeight - (dockMq.matches ? 48 : 120));
    const move = ev => {
      panel.style.setProperty('--nw', clamp(r.width + (sx - ev.clientX), MIN.w, maxW) + 'px');
      panel.style.setProperty('--nh', clamp(r.height + (ev.clientY - sy), MIN.h, maxH) + 'px');
    };
    const up = () => {
      ['pointermove', 'pointerup', 'pointercancel'].forEach((t, i) => grip.removeEventListener(t, [move, up, up][i]));
      const b = panel.getBoundingClientRect();
      saved.w = Math.round(b.width); saved.h = Math.round(b.height);
      write();
    };
    on(grip, 'pointermove', move); on(grip, 'pointerup', up); on(grip, 'pointercancel', up);
  });

  text.value = saved.text || '';
  status.textContent = label();
  if (saved.w) panel.style.setProperty('--nw', saved.w + 'px');
  if (saved.h) panel.style.setProperty('--nh', saved.h + 'px');
  setOpen(!!saved.open, false);
  on(dockMq, 'change', updateDock);
  if (window.ResizeObserver) new ResizeObserver(updateDock).observe(panel);

  on(toggle, 'click', () => setOpen(panel.hidden));
  on(text, 'input', flush);
  on(mEdit, 'click', () => setMode(true));
  on(mRead, 'click', () => setMode(false));
  on(clear, 'click', () => {
    if (text.value && !confirm('Clear all notes?')) return;
    text.value = ''; flush(); text.focus();
  });
  on(window, 'pagehide', flush);
  on(document, 'visibilitychange', () => document.visibilityState === 'hidden' && flush());
  on(window, 'storage', e => {                         // keep other open tabs in sync
    if (e.key !== CONFIG.notesKey || !e.newValue || document.activeElement === text) return;
    try { text.value = saved.text = JSON.parse(e.newValue).text || ''; status.textContent = label(); if (!editing) renderRead(); } catch {}
  });
  on(document, 'pointerdown', e => { if (!dockMq.matches && !panel.hidden && !wrap.contains(e.target)) setOpen(false); });
  on(document, 'keydown', e => { if (e.key === 'Escape' && !dockMq.matches && !panel.hidden) setOpen(false); });
}

/* To-dos: open first (sticky ones pinned on top), checked ones below in a "Done" group.
   Sticky = pinned to the top and kept when you press "Clear done". */
function todos() {
  const list = $('todoList'), input = $('todoInput'), sticky = $('todoSticky'), clearBtn = $('todoClear');
  if (!list) return;
  const BTN = 'flex-none border-0 bg-transparent px-[3px] text-[13px] leading-[1.45] text-faint hover:text-blush focus-visible:opacity-100';
  const load = () => (store.get(CONFIG.todosKey, []) || []).filter(t => t && t.id && typeof t.text === 'string');
  let items = load();
  const persist = () => store.set(CONFIG.todosKey, items);
  const order = (a, b) => (Number(!!b.sticky) - Number(!!a.sticky)) || (a.t || 0) - (b.t || 0);
  const change = fn => { fn(); persist(); render(); };

  function row(t) {
    const cb = el('input', { className: `${CHECKBOX} checked:border-[#5fae6a] checked:bg-[#5fae6a] checked:after:text-[#14231a]`, type: 'checkbox', checked: !!t.done });
    cb.setAttribute('aria-label', `Mark "${t.text}" as ${t.done ? 'not done' : 'done'}`);
    cb.onchange = () => change(() => { t.done = cb.checked; });

    const pin = el('button', { type: 'button', className: `${BTN} opacity-0 grayscale group-hover:opacity-55 aria-pressed:opacity-100 aria-pressed:grayscale-0 max-compact:opacity-60`, textContent: '📌', title: t.sticky ? 'Unpin' : 'Pin as sticky' });
    pin.setAttribute('aria-pressed', String(!!t.sticky));
    pin.onclick = () => change(() => { t.sticky = !t.sticky; });

    const del = el('button', { type: 'button', className: `${BTN} opacity-0 group-hover:opacity-100 max-compact:opacity-60`, textContent: '×', title: 'Delete' });
    del.setAttribute('aria-label', 'Delete to-do');
    del.onclick = () => change(() => { items = items.filter(x => x.id !== t.id); });

    const r = el('div', { className: 'group flex items-start gap-[9px] rounded-[9px] px-1.5 py-[7px] hover:bg-white/5' }, cb,
      el('span', { className: 'min-w-0 flex-1 text-[13px] leading-[1.45] text-ink-soft [overflow-wrap:anywhere] group-data-[done]:text-done group-data-[done]:line-through group-data-[done]:decoration-done', textContent: t.text }),
      pin, del);
    r.toggleAttribute('data-done', !!t.done);
    return r;
  }

  function render() {
    const open = items.filter(t => !t.done).sort(order), done = items.filter(t => t.done).sort(order);
    list.replaceChildren(
      ...(items.length ? [] : [el('div', { className: 'm-auto p-3 text-center text-xs text-faintest', textContent: 'Nothing to do. Add something below.' })]),
      ...open.map(row),
      ...(done.length && open.length ? [el('div', { className: 'px-1.5 pt-2.5 pb-1 text-[10px] font-bold tracking-[1.2px] text-faintest uppercase', textContent: `Done · ${done.length}` })] : []),
      ...done.map(row));
    if (clearBtn) clearBtn.hidden = !items.some(t => t.done && !t.sticky);
  }

  on($('todoForm'), 'submit', e => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    items.push({ id: uid(), text, done: false, sticky: sticky.checked, t: Date.now() });
    persist();
    input.value = ''; sticky.checked = false;
    render(); input.focus();
  });
  on(clearBtn, 'click', () => change(() => { items = items.filter(t => !(t.done && !t.sticky)); }));
  on(window, 'storage', e => { if (e.key === CONFIG.todosKey) { items = load(); render(); } });   // sync other tabs
  render();
}

/* News feed. All sources allow browser (CORS) requests with no sign-in.
   load() returns [{ title, url, image, summary, meta, domain, needsPreview }]. */
const FEED_SOURCES = [
  {
    id: 'hn', name: 'Hacker News', color: '#ff6600', host: 'news.ycombinator.com', limit: 12,
    async load() {
      const d = await getJson('https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=30');
      return d.hits.filter(h => h.title).map(h => ({
        title: h.title, url: h.url || `https://news.ycombinator.com/item?id=${h.objectID}`, image: null,
        needsPreview: !!h.url, domain: h.url ? hostOf(h.url) : 'news.ycombinator.com',
        meta: `▲ ${h.points || 0} · ${h.num_comments || 0} comments`
      }));
    }
  },
  {
    id: 'devto', name: 'DEV', color: '#8b8fff', host: 'dev.to', limit: 8,
    async load() {
      const d = await getJson('https://dev.to/api/articles?top=7&per_page=15');
      return d.map(a => ({
        title: a.title, url: a.url, image: a.cover_image || a.social_image, summary: a.description, domain: 'dev.to',
        meta: `${a.user?.name || 'DEV'} · ${a.reading_time_minutes} min read · ♥ ${a.positive_reactions_count}`
      }));
    }
  },
  {
    id: 'space', name: 'Spaceflight', color: '#4fb3ff', host: 'spaceflightnewsapi.net', limit: 8,
    async load() {
      const d = await getJson('https://api.spaceflightnewsapi.net/v4/articles/?limit=12');
      return d.results.map(a => ({
        title: a.title, url: a.url, image: a.image_url, summary: a.summary,
        domain: hostOf(a.url), meta: `${a.news_site} · ${timeAgo(a.published_at)}`
      }));
    }
  },
  {
    id: 'wiki', name: 'Wikipedia', color: '#c8c8c8', host: 'wikipedia.org', limit: 8,
    async load() {
      const pad = n => String(n).padStart(2, '0');
      const path = d => `${d.getUTCFullYear()}/${pad(d.getUTCMonth() + 1)}/${pad(d.getUTCDate())}`;
      let data = null;
      for (const back of [0, 1, 2]) {
        try { data = await getJson(`https://en.wikipedia.org/api/rest_v1/feed/featured/${path(new Date(Date.now() - back * 864e5))}`); break; } catch {}
      }
      if (!data) throw new Error('wikipedia unavailable');
      const page = a => a.content_urls?.desktop?.page;
      const big = u => u && u.replace(/\/(\d+)px-/, '/500px-');
      const out = [];
      if (data.tfa) out.push({
        title: data.tfa.titles?.normalized || data.tfa.title, url: page(data.tfa), image: big(data.tfa.thumbnail?.source),
        summary: data.tfa.description || data.tfa.extract, domain: 'wikipedia.org', meta: 'Featured article today'
      });
      (data.mostread?.articles || [])
        .filter(a => a.thumbnail && !/^(Main_Page|Special:|Wikipedia:|Portal:|File:|Help:)/.test(a.title))
        .slice(0, 7)
        .forEach(a => out.push({
          title: a.titles?.normalized || a.title, url: page(a), image: big(a.thumbnail.source),
          summary: a.description || '', domain: 'wikipedia.org', meta: `Trending · ${compact(a.views)} views`
        }));
      return out;
    }
  },
  {
    id: 'nasa', name: 'NASA APOD', color: '#fc3d21', host: 'nasa.gov', limit: 1,
    async load() {
      const d = await getJson('https://api.nasa.gov/planetary/apod?api_key=DEMO_KEY');
      if (d.media_type !== 'image') return [];
      return [{ title: d.title, url: 'https://apod.nasa.gov/apod/astropix.html', image: d.url, summary: d.explanation, domain: 'nasa.gov', meta: 'Astronomy picture of the day' }];
    }
  }
];

function feed() {
  const grid = $('feedGrid'), refreshBtn = $('refreshFeed');
  if (!grid) return;
  volatile.add(CONFIG.feedCacheKey).add(CONFIG.ogCacheKey);   // droppable if storage fills up
  const CHIP = 'rounded-full border border-white/12 bg-transparent px-[13px] py-1.5 text-xs text-ink-dim hover:bg-white/6 aria-pressed:border-accent/36 aria-pressed:bg-accent/14 aria-pressed:text-blush';
  const data = { items: [], filter: 'all', updated: 0 };
  const sourceById = id => FEED_SOURCES.find(s => s.id === id);
  const pending = new WeakMap();   // card -> { url, media } waiting for a preview image

  /* Hacker News links have no image in the API, so look one up when the card scrolls into view. */
  const observer = new IntersectionObserver(entries => entries.forEach(async e => {
    if (!e.isIntersecting) return;
    observer.unobserve(e.target);
    const { url, media } = pending.get(e.target) || {};
    if (!url) return;
    try {
      const d = await getJson(`https://api.microlink.io/?url=${encodeURIComponent(url)}`, 8000);
      const image = d?.data?.image?.url || '';
      const cache = store.get(CONFIG.ogCacheKey, {});
      if (Object.keys(cache).length > 300) for (const k in cache) delete cache[k];
      cache[url] = image;
      store.set(CONFIG.ogCacheKey, cache);
      if (image) attachImage(media, image);
    } catch { /* rate-limited or offline: keep the favicon placeholder */ }
  }), { rootMargin: '250px' });

  const interleave = lists => {           // round-robin so sources are mixed together
    const out = [];
    for (let i = 0; lists.some(l => i < l.length); i++) lists.forEach(l => i < l.length && out.push(l[i]));
    return out;
  };

  async function load(force = false) {
    const cache = store.get(CONFIG.feedCacheKey, null);
    if (!force && cache && Date.now() - cache.t < CONFIG.feedTtlMs && cache.items?.length) {
      Object.assign(data, { items: cache.items, updated: cache.t });
      return render();
    }
    if (refreshBtn) refreshBtn.disabled = true;
    put('feedStatus', '');
    grid.replaceChildren(...Array.from({ length: 8 }, () => el('div', { className: 'aspect-[3/3.1] animate-shimmer rounded-2xl bg-surface bg-[linear-gradient(100deg,#ffffff08_30%,#ffffff12_50%,#ffffff08_70%)] bg-[length:300%_100%] motion-reduce:animate-none' })));

    const results = await Promise.allSettled(FEED_SOURCES.map(async s =>
      (await s.load()).filter(i => i.title && i.url).slice(0, s.limit).map(i => ({ ...i, sourceId: s.id }))));
    const items = interleave(results.map(r => r.status === 'fulfilled' ? r.value : []));

    if (items.length) {
      Object.assign(data, { items, updated: Date.now() });
      store.set(CONFIG.feedCacheKey, { t: data.updated, items });
    } else if (cache?.items?.length) {
      Object.assign(data, { items: cache.items, updated: cache.t });   // offline: show the last good feed
    }
    if (refreshBtn) refreshBtn.disabled = false;
    render();
  }

  function renderChips() {
    const present = FEED_SOURCES.filter(s => data.items.some(i => i.sourceId === s.id));
    $('feedChips')?.replaceChildren(...(present.length < 2 ? [] : [{ id: 'all', name: 'All' }, ...present].map(s => {
      const b = el('button', { className: CHIP, type: 'button', textContent: s.name });
      b.setAttribute('aria-pressed', String(data.filter === s.id));
      b.onclick = () => { data.filter = s.id; render(); };
      return b;
    })));
  }

  function render() {
    observer.disconnect();
    if (data.filter !== 'all' && !data.items.some(i => i.sourceId === data.filter)) data.filter = 'all';
    renderChips();
    grid.replaceChildren(...data.items.filter(i => data.filter === 'all' || i.sourceId === data.filter).map(card));
    put('feedStatus', data.items.length
      ? `Updated ${new Date(data.updated).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}`
      : "Couldn't load the feed. Check your connection and press Refresh.");
  }

  /* Card thumbnail: gradient + favicon first, cover image fades in on top when it loads. */
  function attachImage(media, url) {
    const img = el('img', { className: 'absolute inset-0 size-full object-cover opacity-0 transition-opacity duration-[350ms] data-[ready]:opacity-100', loading: 'lazy', decoding: 'async', referrerPolicy: 'no-referrer', alt: '' });
    img.onload = () => img.toggleAttribute('data-ready', true);
    img.onerror = () => img.remove();
    img.src = url;
    media.append(img);
  }

  function card(item) {
    const src = sourceById(item.sourceId), host = item.domain || src.host;
    const media = el('div', { className: 'absolute inset-0 grid place-items-center' }, iconTile(host, letter(src.name), 'size-[52px] rounded-[15px] text-xl opacity-95 [&>img]:size-8'));
    const pill = el('span', { className: "absolute top-2.5 left-2.5 z-1 flex items-center gap-1.5 rounded-full bg-[#191918]/78 px-[9px] py-1 text-[10px] font-bold tracking-[.4px] text-[#f4f0e8] backdrop-blur-[6px] before:size-1.5 before:rounded-full before:bg-(--pill,#a8111a) before:content-['']", textContent: src.name });
    pill.style.setProperty('--pill', src.color);
    const thumb = el('div', { className: 'relative aspect-video overflow-hidden bg-[#3a3935] bg-(image:--thumb-bg)' }, media, pill);
    thumb.style.setProperty('--thumb-bg', gradientFor(item.title + host));

    const body = el('div', { className: 'flex flex-1 flex-col gap-2 px-[15px] pt-3.5 pb-[15px]' }, el('h3', { className: 'line-clamp-3 text-[15px] leading-[1.36] font-[640]', textContent: item.title }));
    if (item.summary) body.append(el('p', { className: 'line-clamp-2 text-xs leading-[1.5] text-muted', textContent: item.summary.replace(/\s+/g, ' ').trim() }));
    body.append(el('div', { className: 'mt-auto pt-1 text-[11px] text-faint', textContent: item.meta || host }));

    const a = el('a', { className: 'flex flex-col overflow-hidden rounded-2xl border border-white/8 bg-surface transition duration-200 hover:-translate-y-[3px] hover:border-accent/38 hover:shadow-[0_18px_40px_#0004] motion-reduce:transition-none motion-reduce:hover:translate-y-0', href: item.url, rel: 'noopener noreferrer' }, thumb, body);
    if (CONFIG.openInNewTab) a.target = '_blank';

    if (item.image) attachImage(media, item.image);
    else if (item.needsPreview && CONFIG.fetchPreviewImages) {
      const cached = store.get(CONFIG.ogCacheKey, {})[item.url];
      if (cached) attachImage(media, cached);
      else if (cached === undefined) { pending.set(a, { url: item.url, media }); observer.observe(a); }
    }
    return a;
  }

  on(refreshBtn, 'click', () => load(true));
  on($('scrollCue'), 'click', () => $('feed')?.scrollIntoView({ behavior: 'smooth' }));
  load();
}

/* ───────── start ───────── */

const FEATURES = { clock, spiral, drawer, background, search, quickLinks, notes, todos, feed };

export function start() {
  Object.assign(settings, { custom: [], defaultId: 'google', background: 'default', backgroundImage: '' }, store.get(CONFIG.storageKey, {}));
  // a broken feature is logged and skipped; the rest of the page still works
  for (const [name, init] of Object.entries(FEATURES)) {
    try { init(); } catch (err) { console.error(`[${name}]`, err); }
  }
}
