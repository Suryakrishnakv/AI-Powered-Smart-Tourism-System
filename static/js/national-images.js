/**
 * Centralized Destination Image Configuration & Safe SVG Fallback Handler
 * Uses verified Wikimedia Commons public media or local database image URLs with deterministic SVG fallback.
 */
(function (window) {
    'use strict';

    window.PORTAL_DESTINATION_IMAGES = {
        'taj-mahal': {
            url: 'https://commons.wikimedia.org/wiki/Special:FilePath/Taj_Mahal_(Edited).jpeg?width=1200',
            fallback: '/static/images/fallbacks/historical-places-and-museums.svg',
            caption: 'Taj Mahal, Agra, Uttar Pradesh',
            credit: 'Wikimedia Commons'
        },
        'ladakh': {
            url: 'https://commons.wikimedia.org/wiki/Special:FilePath/Pangong_lake.jpg?width=1200',
            fallback: '/static/images/fallbacks/hill-stations-and-nature.svg',
            caption: 'Pangong Tso, Ladakh',
            credit: 'Wikimedia Commons'
        },
        'kerala-backwaters': {
            url: 'https://upload.wikimedia.org/wikipedia/commons/8/88/House_Boat_in_morning%2C_Alappuzha%2C_Kerala.jpg',
            fallback: '/static/images/fallbacks/dams-lakes-and-backwaters.svg',
            caption: 'Alappuzha Backwaters, Kerala',
            credit: 'Wikimedia Commons'
        },
        'rajasthan': {
            url: 'https://commons.wikimedia.org/wiki/Special:FilePath/Amber_Fort,_Jaipur.jpg?width=1200',
            fallback: '/static/images/fallbacks/historical-places-and-museums.svg',
            caption: 'Amber Fort & Rajasthan Heritage',
            credit: 'Wikimedia Commons'
        },
        'goa': {
            url: 'https://commons.wikimedia.org/wiki/Special:FilePath/Palolem_beach_goa.jpg?width=1200',
            fallback: '/static/images/fallbacks/beaches-and-coastal.svg',
            caption: 'Coastal Beaches of Goa',
            credit: 'Wikimedia Commons'
        },
        'meenakshi-temple': {
            url: 'https://commons.wikimedia.org/wiki/Special:FilePath/Madurai_Meenakshi_temple.jpg?width=960',
            fallback: '/static/images/fallbacks/temples-and-religious.svg',
            caption: 'Meenakshi Amman Temple, Tamil Nadu',
            credit: 'Wikimedia Commons'
        },
        'munnar': {
            url: 'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/94/Munnar_Tea_Plantations-WUS07343-Pano.jpg/1280px-Munnar_Tea_Plantations-WUS07343-Pano.jpg',
            fallback: '/static/images/fallbacks/hill-stations-and-nature.svg',
            caption: 'Munnar Tea Hills, Idukki, Kerala',
            credit: 'Wikimedia Commons'
        },
        'varanasi': {
            url: 'https://commons.wikimedia.org/wiki/Special:FilePath/Dashashwamedh_Ghat,_Varanasi.jpg?width=960',
            fallback: '/static/images/fallbacks/temples-and-religious.svg',
            caption: 'Dashashwamedh Ghat, Varanasi, Uttar Pradesh',
            credit: 'Wikimedia Commons'
        }
    };

    window.portalImageFallback = function (imgEl, customFallback) {
        if (!imgEl || imgEl.dataset.fallbackApplied === '1') return;
        imgEl.dataset.fallbackApplied = '1';
        var key = imgEl.getAttribute('data-image-key');
        var cfg = key && window.PORTAL_DESTINATION_IMAGES[key];
        imgEl.src = customFallback || (cfg && cfg.fallback) || '/static/images/fallbacks/default-kerala.svg';
    };
})(window);
