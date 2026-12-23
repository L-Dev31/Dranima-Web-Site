(() => {
    let lastFocused = null;

    function iconOf(item) {
        return item.category === 'update' ? 'images/icons/update.svg' : 'images/icons/announcement.svg';
    }

    function trapFocus(e, container) {
        const focusables = container.querySelectorAll(
            'a[href], button:not([disabled]), input, textarea, select, [tabindex]:not([tabindex="-1"])',
        );
        if (!focusables.length) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
            e.preventDefault();
            last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
        }
    }

    function initNewsPopup() {
        const template = document.getElementById('news-popup-template');
        if (!template) return;

        const overlay = template.content.firstElementChild.cloneNode(true);
        document.body.appendChild(overlay);

        overlay.querySelector('.news-popup-close').addEventListener('click', closeNewsPopup);
        overlay.addEventListener('click', (e) => {
            if (e.target === overlay) closeNewsPopup();
        });

        document.addEventListener('keydown', (e) => {
            if (!overlay.classList.contains('active')) return;
            if (e.key === 'Escape') {
                closeNewsPopup();
            } else if (e.key === 'Tab') {
                trapFocus(e, overlay.querySelector('.news-popup'));
            }
        });
    }

    function openNewsPopup(item) {
        const overlay = document.querySelector('.news-popup-overlay');
        lastFocused = document.activeElement;

        const image = overlay.querySelector('.news-popup-image img');
        image.src = item.image;
        image.alt = item.title;
        overlay.querySelector('.news-popup-icon img').src = iconOf(item);
        overlay.querySelector('.news-popup-title').textContent = item.title;
        overlay.querySelector('.news-popup-date').textContent = formatDate(item.date);
        overlay.querySelector('.news-popup-desc').textContent = item.description;
        overlay.querySelector('.news-popup-content').innerHTML = sanitizeHtml(item.content || '');

        overlay.classList.add('active');
        lockBodyScroll();

        const popup = overlay.querySelector('.news-popup');
        popup.scrollTop = 0;
        popup.focus();
    }

    function closeNewsPopup() {
        document.querySelector('.news-popup-overlay').classList.remove('active');
        unlockBodyScroll();
        if (lastFocused) lastFocused.focus();
        lastFocused = null;
    }

    function createNewsCard(item, small = false) {
        const card = document.getElementById('news-card-template').content.firstElementChild.cloneNode(true);
        if (small) card.classList.add('news-card--small');

        const img = card.querySelector('.news-card-image img');
        img.loading = 'lazy';
        img.src = item.image;
        img.alt = item.title;

        card.querySelector('.news-card-title').textContent = item.title;
        card.querySelector('.news-card-desc').textContent = item.description;
        card.querySelector('.news-card-date').textContent = formatDate(item.date);

        const circleImg = card.querySelector('.news-card-circle img');
        circleImg.src = iconOf(item);
        circleImg.alt = item.category === 'update' ? 'Update icon' : 'Announcement icon';

        card.setAttribute('aria-label', `Open news item: ${item.title}`);
        card.addEventListener('click', () => openNewsPopup(item));
        return card;
    }

    function createNewsListItem(item) {
        const li = document.getElementById('news-list-item-template').content.firstElementChild.cloneNode(true);
        li.querySelector('.news-list-title').textContent = item.title;
        li.querySelector('.news-list-date').textContent = formatDate(item.date);
        li.querySelector('button').addEventListener('click', () => openNewsPopup(item));
        return li;
    }

    function renderNewsColumn(items, cardContainerId, listId, showMoreId) {
        const cardContainer = document.getElementById(cardContainerId);
        const list = document.getElementById(listId);
        const showMore = document.getElementById(showMoreId);

        if (!items.length) {
            cardContainer.closest('.news-column').hidden = true;
            return;
        }

        cardContainer.appendChild(createNewsCard(items[0], true));

        const listItems = items.slice(1).map(createNewsListItem);
        const hiddenItems = listItems.slice(3);
        list.append(...listItems);
        list.closest('.news-list-card').hidden = !listItems.length;

        const showHiddenItems = (show) =>
            hiddenItems.forEach((li) => {
                li.hidden = !show;
            });
        showHiddenItems(false);

        let expanded = false;
        showMore.addEventListener('click', () => {
            expanded = !expanded;
            showMore.textContent = expanded ? 'Show less' : 'Show more';
            showHiddenItems(expanded);
        });

        showMore.hidden = !hiddenItems.length;
    }

    async function initNews() {
        const majorContainer = document.getElementById('major-news-container');
        if (!majorContainer) return;
        const news = await fetchJson('data/news.json', majorContainer);
        const byDateDescending = (a, b) => new Date(b.date) - new Date(a.date);
        const announcements = (news.announcement || [])
            .map((item) => ({ ...item, category: 'announcement' }))
            .sort(byDateDescending);
        const updates = (news.update || []).map((item) => ({ ...item, category: 'update' })).sort(byDateDescending);

        announcements.forEach((item) => majorContainer.appendChild(createNewsCard(item)));

        renderNewsColumn(updates, 'update-card-container', 'update-list', 'update-show-more');
        renderNewsColumn(announcements, 'announcement-card-container', 'announcement-list', 'announcement-show-more');
    }

    window.initNews = initNews;
    window.initNewsPopup = initNewsPopup;
})();
