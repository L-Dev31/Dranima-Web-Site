(async () => {
    // allSettled: one failing part must not stop the others from loading
    await Promise.allSettled([loadNavbar(), loadFooter(), loadLoader()]);
    initLoader();
    initPatterns();

    if (window.initNewsPopup) initNewsPopup();

    // Each page only loads the scripts of its own sections
    const pageInits = [
        window.initNews,
        window.initFaq,
        window.initCredits,
        window.initWiki,
        window.initWikiPage,
        window.initArtistPage,
    ];
    const results = await Promise.allSettled(pageInits.filter(Boolean).map((init) => init()));
    results.forEach((result) => {
        if (result.status === 'rejected') console.error('Page section init failed:', result.reason);
    });

    initBackToTop();
})();
