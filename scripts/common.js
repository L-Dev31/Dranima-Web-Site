const LOADER_THRESHOLD = 200;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function escapeHtml(str) {
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function sanitizeHtml(html) {
    const template = document.createElement('template');
    template.innerHTML = String(html);

    // Static NodeLists: removing nodes while walking a live TreeWalker would skip their siblings.
    template.content
        .querySelectorAll('script, style, iframe, object, embed, link, base, meta, form')
        .forEach((node) => node.remove());

    template.content.querySelectorAll('*').forEach((node) => {
        for (const attr of Array.from(node.attributes)) {
            const name = attr.name.toLowerCase();
            // Browsers ignore whitespace and control characters inside a URL scheme.
            const value = attr.value.replace(/[\s\u0000-\u001f]/g, '').toLowerCase();
            if (name.startsWith('on') || value.startsWith('javascript:') || value.startsWith('vbscript:')) {
                node.removeAttribute(attr.name);
            }
        }
    });

    return template.innerHTML;
}

function getCurrentPage() {
    return location.pathname.split('/').pop() || 'index.html';
}

async function fetchJson(url, container) {
    try {
        const response = await fetch(url);
        if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
        return await response.json();
    } catch (err) {
        if (container)
            container.innerHTML =
                '<p class="no-results" role="alert">Could not load this content. Please try again later.</p>';
        throw err;
    }
}

async function loadFragment(src, container) {
    if (typeof container === 'string') container = document.getElementById(container);
    if (!container) return;

    try {
        const response = await fetch(src);
        if (!response.ok) return;
        container.innerHTML = sanitizeHtml(await response.text());
    } catch (err) {
        console.warn('Failed to load fragment', src, err);
    }
}

async function loadNavbar() {
    const container = document.getElementById('navbar-container');
    if (!container) return;

    await loadFragment('partials/navbar.html', container);

    if (getCurrentPage() === 'index.html') {
        document.querySelectorAll('.navbar-links a, .navbar-menu-mobile a').forEach((link) => {
            const href = link.getAttribute('href');
            if (href && href.startsWith('index.html#')) link.setAttribute('href', `#${href.split('#')[1]}`);
        });
    }

    initNavbar();
}

function initNavbar() {
    const page = getCurrentPage();
    const current =
        {
            'index.html': 'main',
            'wiki-page.html': 'wiki',
            'artist-page.html': 'credits',
        }[page] || page.replace('.html', '');
    document.querySelectorAll('[data-link]').forEach((link) => {
        const isCurrent = link.dataset.link === current;
        link.classList.toggle('active', isCurrent);
        if (isCurrent) link.setAttribute('aria-current', 'page');
    });

    const navbar = document.querySelector('.navbar');
    const toggle = document.querySelector('.navbar-toggle');
    const menuSection = document.querySelector('.navbar-menu-mobile');

    if (!navbar || !toggle || !menuSection) return;

    // Outside of the navbar so they can stay fixed, but still first in the tab order
    document.getElementById('navbar-container').before(toggle, menuSection);

    const setMenu = (open) => {
        menuSection.classList.toggle('open', open);
        menuSection.setAttribute('aria-hidden', String(!open));
        toggle.setAttribute('aria-expanded', String(open));
        toggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
        toggle.querySelector('use').setAttribute('href', `images/icons/sprite.svg#${open ? 'xmark' : 'bars'}`);
        // The menu covers the page: keep the keyboard inside of it
        document
            .querySelectorAll('.skip-link, #navbar-container, main, #footer-container, #back-to-top')
            .forEach((el) => {
                el.inert = open;
            });
    };

    toggle.addEventListener('click', () => {
        const open = !menuSection.classList.contains('open');
        setMenu(open);
        if (open) menuSection.querySelector('a').focus();
    });

    menuSection.querySelectorAll('a').forEach((link) => {
        link.addEventListener('click', () => setMenu(false));
    });

    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape' || !menuSection.classList.contains('open')) return;
        setMenu(false);
        toggle.focus();
    });

    // The toggle disappears on wide screens
    window.matchMedia('(min-width: 961px)').addEventListener('change', () => setMenu(false));
}

function loadLoader() {
    return loadFragment('partials/loader.html', 'loader-container');
}

function loadFooter() {
    return loadFragment('partials/footer.html', 'footer-container');
}

function initLoader() {
    const loader = document.getElementById('loader');
    if (!loader) return;

    const dismiss = () => {
        if (loader.classList.contains('loader-visible')) {
            loader.classList.add('loader-exit');
            setTimeout(() => loader.remove(), 900);
        } else {
            loader.remove();
        }
    };

    if (document.readyState === 'complete') {
        dismiss();
        return;
    }

    window.addEventListener('load', dismiss, { once: true });
    setTimeout(() => {
        if (document.readyState !== 'complete') loader.classList.add('loader-visible');
    }, LOADER_THRESHOLD);
}

function createCard({ name, alias, image, link, labels }) {
    const card = document.createElement(link ? 'a' : 'div');
    card.className = 'credit-card';
    if (link) card.href = link;

    const img = document.createElement('img');
    img.className = 'credit-pfp card';
    img.src = image || 'images/placeholder.webp';
    img.alt = name;
    card.appendChild(img);

    const nameSpan = document.createElement('span');
    nameSpan.className = 'credit-name';
    nameSpan.innerHTML = alias ? `${escapeHtml(name)}<br>(${escapeHtml(alias)})` : escapeHtml(name);
    card.appendChild(nameSpan);

    (labels || []).forEach((label) => {
        const labelSpan = document.createElement('span');
        labelSpan.className = 'credit-role';
        labelSpan.textContent = label;
        card.appendChild(labelSpan);
    });

    return card;
}

function createCardRow(cards) {
    const row = document.createElement('div');
    row.className = 'credits-row';
    row.append(...cards);
    return row;
}

function formatDate(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.valueOf())) return iso;
    return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
}

function lockBodyScroll() {
    document.body.classList.add('body--modal-open');
}

function unlockBodyScroll() {
    document.body.classList.remove('body--modal-open');
}

function initPatterns() {
    const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry) => entry.target.classList.toggle('off-screen', !entry.isIntersecting));
    });
    document.querySelectorAll('.bg-pattern').forEach((el) => observer.observe(el));
}

function initBackToTop() {
    const btn = document.createElement('button');
    btn.id = 'back-to-top';
    btn.type = 'button';
    btn.innerHTML = '<img src="images/icons/back-to-top.svg" alt="Back to top">';
    document.body.appendChild(btn);

    const updateVisibility = () => btn.classList.toggle('show', window.scrollY > 120);

    window.addEventListener('scroll', updateVisibility, { passive: true });
    // The smooth scroll comes from the CSS scroll-behavior, which respects reduced motion
    btn.addEventListener('click', () => window.scrollTo({ top: 0 }));
    updateVisibility();
}
