# hellworth.github.io

Official Website for the upcoming video game Dranima

## Where things live

```
*.html            the pages (they stay at the root: their URLs are public)
partials/         navbar, footer and loader, inserted in every page by scripts/common.js
styles/           base.css for every page, then one file per page or component
scripts/          common.js for every page, then one file per page
data/             the content (news, FAQ, credits, wiki, Dradeck), edited with tools/editor.py
tools/            the content editor: python tools/editor.py
                  sitemap.xml, rebuilt from the data after content changes: python tools/build_seo.py
                  its tests: python -m unittest discover tools
fonts/            the two fonts and their licenses
images/
  brand/          logo, favicon, social preview (read by other sites)
  backgrounds/    the pictures behind the pages
  decor/          pattern, spikes, title star
  icons/          pixel art icons (sprite.svg holds the small interface ones)
  home/           pictures of the home page
  news/<date-name>/   cover.webp, then 1, 2, 3... in the order of the text
  wiki/<entry id>/    icon.png and the pictures of that entry
  wiki/types|dna|moves|field-effects|gender/   one icon per entry
  credits/<name>.webp
  placeholder.webp    shown until a real picture exists
```

## Image formats

| Format | For                                             | Why                                                |
| ------ | ----------------------------------------------- | -------------------------------------------------- |
| SVG    | icons and decorations, pixel art icons included | sharp at any size                                  |
| PNG    | wiki pixel art sprites                          | lossless, and the editor reads them without Pillow |
| WebP   | every other still picture                       | smallest                                           |
| AVIF   | animated clips of the news                      | far smaller than animated WebP or GIF              |
| JPG    | images/brand/social-preview.jpg only            | some social networks do not read WebP              |
