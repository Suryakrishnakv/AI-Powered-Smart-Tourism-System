/**
 * Interactive Cinematic All-India Homepage & Navigation Controller
 */
(function () {
    'use strict';

    function initNavbarScroll() {
        var nav = document.getElementById('cinematicNavbar');
        if (!nav) return;
        function onScroll() {
            nav.classList.toggle('is-scrolled', window.scrollY > 36);
        }
        onScroll();
        window.addEventListener('scroll', onScroll, { passive: true });
    }

    function initSearchOverlay() {
        var toggleBtn = document.getElementById('cinematicSearchToggle');
        var closeBtn = document.getElementById('cinematicSearchClose');
        var drawer = document.getElementById('cinematicSearchDrawer');
        var input = document.getElementById('cinSearchInput');
        var resultsBox = document.getElementById('cinSearchResults');
        if (!toggleBtn || !drawer) return;

        var debounceTimer = null;

        function setOpen(open) {
            drawer.classList.toggle('is-open', open);
            drawer.setAttribute('aria-hidden', open ? 'false' : 'true');
            if (open && input) {
                setTimeout(function () { input.focus(); }, 60);
            }
        }

        toggleBtn.addEventListener('click', function () {
            setOpen(!drawer.classList.contains('is-open'));
        });
        if (closeBtn) {
            closeBtn.addEventListener('click', function () { setOpen(false); });
        }
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && drawer.classList.contains('is-open')) {
                setOpen(false);
            }
        });

        if (input && resultsBox) {
            input.addEventListener('input', function () {
                var q = input.value.trim();
                clearTimeout(debounceTimer);
                if (q.length < 2) {
                    resultsBox.innerHTML = '';
                    return;
                }
                debounceTimer = setTimeout(function () {
                    fetch('/destinations/api/autocomplete/?q=' + encodeURIComponent(q))
                        .then(function (r) { return r.json(); })
                        .then(function (data) {
                            var list = data.results || [];
                            resultsBox.innerHTML = '';
                            if (!list.length) {
                                var empty = document.createElement('div');
                                empty.className = 'small text-white-50 px-2 py-2';
                                empty.textContent = 'No exact match found. Press Enter to search all states.';
                                resultsBox.appendChild(empty);
                                return;
                            }
                            list.slice(0, 6).forEach(function (item) {
                                var link = document.createElement('a');
                                link.className = 'cin-search-result-row';
                                link.href = item.detail_url || ('/destinations/search/?q=' + encodeURIComponent(item.name));

                                var left = document.createElement('div');
                                var title = document.createElement('div');
                                title.className = 'fw-semibold small';
                                title.textContent = item.name;
                                var sub = document.createElement('div');
                                sub.className = 'text-white-50';
                                sub.style.fontSize = '0.75rem';
                                sub.textContent = [item.district, item.category].filter(Boolean).join(' • ');
                                left.appendChild(title);
                                left.appendChild(sub);

                                var icon = document.createElement('i');
                                icon.className = 'bi bi-arrow-right text-info';
                                link.appendChild(left);
                                link.appendChild(icon);
                                resultsBox.appendChild(link);
                            });
                        })
                        .catch(function () {});
                }, 220);
            });
        }
    }

    function initHeroCardsCarousel() {
        var track = document.getElementById('heroCardsTrack');
        var cards = Array.prototype.slice.call(document.querySelectorAll('.hero-float-card'));
        var railDots = Array.prototype.slice.call(document.querySelectorAll('.cin-rail-dot'));
        var prevBtn = document.getElementById('heroCardPrev');
        var nextBtn = document.getElementById('heroCardNext');
        var counterEl = document.getElementById('heroCardCounter');
        var bgImg = document.getElementById('cinHeroBgImg');
        var watermarkEl = document.getElementById('cinHeroWatermark');

        if (!track || !cards.length) return;
        var activeIdx = 0;

        function setActive(index) {
            activeIdx = (index + cards.length) % cards.length;
            var card = cards[activeIdx];

            cards.forEach(function (el, idx) {
                el.classList.toggle('is-active', idx === activeIdx);
            });
            railDots.forEach(function (dot, idx) {
                var active = idx === activeIdx;
                dot.classList.toggle('is-active', active);
                dot.textContent = active ? String(idx + 1) : '';
            });

            if (counterEl) {
                var c = activeIdx + 1;
                var total = cards.length;
                counterEl.textContent = (c < 10 ? '0' : '') + c + ' — ' + (total < 10 ? '0' : '') + total;
            }

            if (watermarkEl) {
                var name = card.getAttribute('data-dest-name') || 'India';
                var st = card.getAttribute('data-dest-state') || '';
                var url = card.getAttribute('data-dest-url') || '#explore-india';
                watermarkEl.textContent = st ? (name + ' · ' + st) : name;
                watermarkEl.href = url;
            }

            if (bgImg) {
                var newBg = card.getAttribute('data-dest-bg');
                if (newBg && bgImg.getAttribute('src') !== newBg) {
                    bgImg.style.opacity = '0.35';
                    setTimeout(function () {
                        bgImg.src = newBg;
                        bgImg.style.opacity = '1';
                    }, 160);
                }
            }

            card.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
        }

        cards.forEach(function (card, idx) {
            var box = card.querySelector('.hero-float-media-box');
            if (box) {
                box.addEventListener('click', function (e) {
                    if (e.target.closest('a')) return;
                    setActive(idx);
                });
            }
        });

        railDots.forEach(function (dot, idx) {
            dot.addEventListener('click', function () {
                setActive(idx);
            });
        });

        if (prevBtn) {
            prevBtn.addEventListener('click', function () {
                setActive(activeIdx - 1);
            });
        }
        if (nextBtn) {
            nextBtn.addEventListener('click', function () {
                setActive(activeIdx + 1);
            });
        }

        document.addEventListener('keydown', function (e) {
            if (document.activeElement && (document.activeElement.tagName === 'INPUT' || document.activeElement.tagName === 'TEXTAREA')) return;
            if (e.key === 'ArrowRight' && document.activeElement.closest('.cin-hero')) {
                e.preventDefault();
                setActive(activeIdx + 1);
            } else if (e.key === 'ArrowLeft' && document.activeElement.closest('.cin-hero')) {
                e.preventDefault();
                setActive(activeIdx - 1);
            }
        });
    }

    function initStatesFilter() {
        var grid = document.getElementById('statesDirectoryGrid');
        var input = document.getElementById('stateFilterInput');
        var sortSelect = document.getElementById('stateSortSelect');
        var pills = document.querySelectorAll('[data-region-filter]');
        var emptyEl = document.getElementById('statesEmptyState');
        if (!grid) return;

        var currentRegion = 'ALL';

        function refresh() {
            var q = (input ? input.value : '').trim().toLowerCase();
            var sortBy = sortSelect ? sortSelect.value : 'alpha';
            var items = Array.prototype.slice.call(grid.querySelectorAll('.state-region-item'));

            items.sort(function (a, b) {
                if (sortBy === 'count') {
                    var ca = parseInt(a.getAttribute('data-dest-count') || '0', 10);
                    var cb = parseInt(b.getAttribute('data-dest-count') || '0', 10);
                    if (cb !== ca) return cb - ca;
                }
                return (a.getAttribute('data-name') || '').localeCompare(b.getAttribute('data-name') || '');
            });

            var shown = 0;
            items.forEach(function (item) {
                grid.appendChild(item);
                var name = (item.getAttribute('data-name') || '').toLowerCase();
                var code = (item.getAttribute('data-code') || '').toLowerCase();
                var type = item.getAttribute('data-region-type') || 'STATE';
                var ok = (currentRegion === 'ALL' || type === currentRegion) && (!q || name.indexOf(q) !== -1 || code.indexOf(q) !== -1);
                item.classList.toggle('d-none', !ok);
                if (ok) shown++;
            });

            if (emptyEl) emptyEl.classList.toggle('d-none', shown > 0);
        }

        if (input) input.addEventListener('input', refresh);
        if (sortSelect) sortSelect.addEventListener('change', refresh);
        pills.forEach(function (pill) {
            pill.addEventListener('click', function () {
                currentRegion = pill.getAttribute('data-region-filter') || 'ALL';
                pills.forEach(function (p) {
                    p.classList.toggle('is-active', p === pill);
                });
                refresh();
            });
        });
        refresh();
    }

    function initSpotlightTabs() {
        var tabBtns = document.querySelectorAll('[data-spotlight-tab]');
        var panes = document.querySelectorAll('[data-spotlight-pane]');
        if (!tabBtns.length) return;
        tabBtns.forEach(function (btn) {
            btn.addEventListener('click', function () {
                var target = btn.getAttribute('data-spotlight-tab');
                tabBtns.forEach(function (b) { b.classList.toggle('is-active', b === btn); });
                panes.forEach(function (pane) {
                    pane.classList.toggle('d-none', pane.getAttribute('data-spotlight-pane') !== target);
                });
            });
        });
    }

    function initStateToDistrictSelector() {
        var dataEl = document.getElementById('statesDistrictsData');
        var grid = document.getElementById('statesDirectoryGrid');
        var distGrid = document.getElementById('selectedStateDistrictsGrid');
        var eyebrowEl = document.getElementById('districtPanelEyebrow');
        var titleEl = document.getElementById('districtPanelTitle');
        var hubLink = document.getElementById('districtPanelHubLink');
        var panelEl = document.getElementById('districts');
        if (!dataEl || !grid || !distGrid) return;

        var stateMap = {};
        try {
            stateMap = JSON.parse(dataEl.textContent || '{}');
        } catch (e) {
            return;
        }

        function renderStateDistricts(stateSlug) {
            var info = stateMap[stateSlug];
            if (!info) return;

            grid.querySelectorAll('.cin-state-pill').forEach(function (pill) {
                pill.classList.toggle('is-selected', pill.getAttribute('data-state-slug') === stateSlug);
            });

            var count = (info.districts || []).length;
            if (eyebrowEl) {
                eyebrowEl.textContent = info.name + ' · ' + count + (count === 1 ? ' District' : ' Districts');
            }
            if (titleEl) {
                titleEl.textContent = stateSlug === 'kerala'
                    ? 'Explore All 14 Districts of Kerala'
                    : 'Explore Districts of ' + info.name;
            }
            if (hubLink) {
                hubLink.href = info.state_url;
                hubLink.innerHTML = 'Open ' + info.name + ' Hub &rarr;';
            }

            distGrid.innerHTML = '';
            if (!count) {
                var emptyDiv = document.createElement('div');
                emptyDiv.className = 'col-12 small text-white-50 py-2';
                emptyDiv.textContent = 'Browse verified destinations directly in the ' + info.name + ' portal.';
                distGrid.appendChild(emptyDiv);
            } else {
                info.districts.forEach(function (d) {
                    var col = document.createElement('div');
                    col.className = 'col-6 col-sm-4 col-md-3 col-lg-2';

                    var a = document.createElement('a');
                    a.href = d.url;
                    a.className = 'cin-state-pill py-2 px-3';

                    var spanName = document.createElement('span');
                    spanName.className = 'small fw-semibold text-truncate pe-2';
                    spanName.textContent = d.name;

                    var badge = document.createElement('span');
                    badge.className = 'badge bg-info text-dark rounded-pill flex-shrink-0';
                    badge.textContent = String(d.count);

                    a.appendChild(spanName);
                    a.appendChild(badge);
                    col.appendChild(a);
                    distGrid.appendChild(col);
                });
            }
        }

        grid.querySelectorAll('.cin-state-pill[data-state-slug]').forEach(function (pill) {
            pill.addEventListener('click', function (e) {
                if (e.metaKey || e.ctrlKey || e.shiftKey) return;
                e.preventDefault();
                var slug = pill.getAttribute('data-state-slug');
                renderStateDistricts(slug);
                if (panelEl) {
                    panelEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                }
            });
        });
    }

    document.addEventListener('DOMContentLoaded', function () {
        initNavbarScroll();
        initSearchOverlay();
        initHeroCardsCarousel();
        initStatesFilter();
        initSpotlightTabs();
        initStateToDistrictSelector();
    });
})();
