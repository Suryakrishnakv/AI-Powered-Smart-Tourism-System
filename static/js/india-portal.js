/**
 * India Smart Tourism Portal Controls
 * Handles theme/contrast/font-size persistence, language selection banner,
 * accessible news ticker pause/play, non-autoplaying hero slideshow, and State/UT live explorer.
 */
(function () {
    'use strict';

    var root = document.documentElement;

    function initAccessibilityAndTheme() {
        var savedTheme = localStorage.getItem('portalTheme') || 'light';
        var savedContrast = localStorage.getItem('portalContrast') || 'normal';
        var savedScale = localStorage.getItem('portalFontScale') || 'md';

        function applyTheme(theme) {
            root.setAttribute('data-theme', theme);
            localStorage.setItem('portalTheme', theme);
            var btn = document.getElementById('themeToggleBtn');
            if (btn) {
                var isDark = theme === 'dark';
                btn.setAttribute('aria-pressed', isDark ? 'true' : 'false');
                btn.innerHTML = isDark
                    ? '<i class="bi bi-sun-fill me-1"></i>Light'
                    : '<i class="bi bi-moon-stars-fill me-1"></i>Dark';
            }
        }

        function applyContrast(contrast) {
            root.setAttribute('data-contrast', contrast);
            localStorage.setItem('portalContrast', contrast);
            var btn = document.getElementById('contrastToggleBtn');
            if (btn) {
                var isHigh = contrast === 'high';
                btn.classList.toggle('active', isHigh);
                btn.setAttribute('aria-pressed', isHigh ? 'true' : 'false');
            }
        }

        function applyScale(scale) {
            root.setAttribute('data-font-scale', scale);
            localStorage.setItem('portalFontScale', scale);
            document.querySelectorAll('[data-font-btn]').forEach(function (el) {
                var match = el.getAttribute('data-font-btn') === scale;
                el.classList.toggle('active', match);
                el.setAttribute('aria-pressed', match ? 'true' : 'false');
            });
        }

        applyTheme(savedTheme);
        applyContrast(savedContrast);
        applyScale(savedScale);

        var themeBtn = document.getElementById('themeToggleBtn');
        if (themeBtn) {
            themeBtn.addEventListener('click', function () {
                var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
                applyTheme(next);
            });
        }

        var contrastBtn = document.getElementById('contrastToggleBtn');
        if (contrastBtn) {
            contrastBtn.addEventListener('click', function () {
                var next = root.getAttribute('data-contrast') === 'high' ? 'normal' : 'high';
                applyContrast(next);
            });
        }

        document.querySelectorAll('[data-font-btn]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                applyScale(btn.getAttribute('data-font-btn') || 'md');
            });
        });

        var langSelect = document.getElementById('portalLanguageSelect');
        var langNote = document.getElementById('portalLanguageStatus');
        if (langSelect) {
            var savedLang = localStorage.getItem('portalLang') || 'en';
            if (langSelect.querySelector('option[value="' + savedLang + '"]')) {
                langSelect.value = savedLang;
            }
            langSelect.addEventListener('change', function () {
                var code = langSelect.value;
                localStorage.setItem('portalLang', code);
                if (langNote) {
                    if (code === 'en') {
                        langNote.classList.add('d-none');
                    } else {
                        var selectedText = langSelect.options[langSelect.selectedIndex].text;
                        langNote.textContent = selectedText + ' interface translation pack is structured for future localization; portal pages currently display in English.';
                        langNote.classList.remove('d-none');
                    }
                }
            });
        }
    }

    function initNewsTicker() {
        var items = Array.prototype.slice.call(document.querySelectorAll('.ticker-item'));
        var toggleBtn = document.getElementById('tickerToggleBtn');
        var nextBtn = document.getElementById('tickerNextBtn');
        if (!items.length) return;

        var idx = 0;
        var paused = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        var timer = null;

        function showItem(targetIdx) {
            idx = (targetIdx + items.length) % items.length;
            items.forEach(function (item, i) {
                item.classList.toggle('active', i === idx);
            });
        }

        function updateToggleUI() {
            if (!toggleBtn) return;
            toggleBtn.setAttribute('aria-pressed', paused ? 'true' : 'false');
            toggleBtn.setAttribute('title', paused ? 'Resume updates' : 'Pause updates');
            toggleBtn.innerHTML = paused ? '<i class="bi bi-play-fill"></i>' : '<i class="bi bi-pause-fill"></i>';
        }

        function startTimer() {
            if (timer) clearInterval(timer);
            if (!paused && items.length > 1) {
                timer = setInterval(function () {
                    showItem(idx + 1);
                }, 6000);
            }
        }

        showItem(0);
        updateToggleUI();
        startTimer();

        if (toggleBtn) {
            toggleBtn.addEventListener('click', function () {
                paused = !paused;
                updateToggleUI();
                startTimer();
            });
        }
        if (nextBtn) {
            nextBtn.addEventListener('click', function () {
                showItem(idx + 1);
            });
        }
    }

    function initHeroSlideshow() {
        var slider = document.getElementById('portalHeroSlider');
        if (!slider) return;
        var slides = Array.prototype.slice.call(slider.querySelectorAll('.hero-slide-item'));
        var dots = Array.prototype.slice.call(slider.querySelectorAll('.hero-dot-btn'));
        var prevBtn = document.getElementById('heroPrevBtn');
        var nextBtn = document.getElementById('heroNextBtn');
        var statusEl = document.getElementById('heroSlideStatus');
        if (!slides.length) return;

        var current = 0;

        function goTo(index) {
            current = (index + slides.length) % slides.length;
            slides.forEach(function (s, i) {
                var active = i === current;
                s.classList.toggle('active', active);
                s.setAttribute('aria-hidden', active ? 'false' : 'true');
            });
            dots.forEach(function (d, i) {
                var active = i === current;
                d.classList.toggle('active', active);
                d.setAttribute('aria-selected', active ? 'true' : 'false');
            });
            if (statusEl) {
                statusEl.textContent = (current + 1) + ' / ' + slides.length;
            }
        }

        goTo(0);

        if (prevBtn) {
            prevBtn.addEventListener('click', function () {
                goTo(current - 1);
            });
        }
        if (nextBtn) {
            nextBtn.addEventListener('click', function () {
                goTo(current + 1);
            });
        }
        dots.forEach(function (dot, idx) {
            dot.addEventListener('click', function () {
                goTo(idx);
            });
        });
        slider.addEventListener('keydown', function (e) {
            if (e.key === 'ArrowLeft') {
                e.preventDefault();
                goTo(current - 1);
            } else if (e.key === 'ArrowRight') {
                e.preventDefault();
                goTo(current + 1);
            }
        });
    }

    function initStatesDirectory() {
        var grid = document.getElementById('statesDirectoryGrid');
        var searchInput = document.getElementById('stateFilterInput');
        var sortSelect = document.getElementById('stateSortSelect');
        var typeButtons = document.querySelectorAll('[data-region-filter]');
        var emptyState = document.getElementById('statesEmptyState');
        if (!grid) return;

        var currentType = 'ALL';

        function applyFiltersAndSort() {
            var q = (searchInput ? searchInput.value : '').trim().toLowerCase();
            var sortBy = sortSelect ? sortSelect.value : 'alpha';
            var cards = Array.prototype.slice.call(grid.querySelectorAll('.state-region-item'));

            cards.sort(function (a, b) {
                if (sortBy === 'count') {
                    var ca = parseInt(a.getAttribute('data-dest-count') || '0', 10);
                    var cb = parseInt(b.getAttribute('data-dest-count') || '0', 10);
                    if (cb !== ca) return cb - ca;
                }
                var na = (a.getAttribute('data-name') || '').toLowerCase();
                var nb = (b.getAttribute('data-name') || '').toLowerCase();
                return na.localeCompare(nb);
            });

            var visibleCount = 0;
            cards.forEach(function (card) {
                grid.appendChild(card);
                var name = (card.getAttribute('data-name') || '').toLowerCase();
                var code = (card.getAttribute('data-code') || '').toLowerCase();
                var rtype = card.getAttribute('data-region-type') || 'STATE';
                var matchesType = currentType === 'ALL' || rtype === currentType;
                var matchesQuery = !q || name.indexOf(q) !== -1 || code.indexOf(q) !== -1;
                var show = matchesType && matchesQuery;
                card.classList.toggle('d-none', !show);
                if (show) visibleCount++;
            });

            if (emptyState) {
                emptyState.classList.toggle('d-none', visibleCount > 0);
            }
        }

        if (searchInput) searchInput.addEventListener('input', applyFiltersAndSort);
        if (sortSelect) sortSelect.addEventListener('change', applyFiltersAndSort);
        typeButtons.forEach(function (btn) {
            btn.addEventListener('click', function () {
                currentType = btn.getAttribute('data-region-filter') || 'ALL';
                typeButtons.forEach(function (b) {
                    var active = b === btn;
                    b.classList.toggle('btn-portal-primary', active);
                    b.classList.toggle('btn-outline-secondary', !active);
                });
                applyFiltersAndSort();
            });
        });

        applyFiltersAndSort();
    }

    document.addEventListener('DOMContentLoaded', function () {
        initAccessibilityAndTheme();
        initNewsTicker();
        initHeroSlideshow();
        initStatesDirectory();
    });
})();
