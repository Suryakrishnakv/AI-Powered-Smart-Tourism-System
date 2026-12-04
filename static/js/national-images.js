/**
 * Centralized Destination Image Configuration & Safe SVG Fallback Handler
 * Uses curated Wikimedia Commons public media or database image URLs with deterministic SVG fallback.
 */
(function (window) {
    'use strict';

    window.PORTAL_DESTINATION_IMAGES = {
        'taj-mahal': {
            url: 'https://commons.wikimedia.org/wiki/Special:FilePath/Taj_Mahal_(Edited).jpeg?width=1200',
            fallback: '/static/images/fallbacks/historical-places-and-museums.svg',
            caption: 'Taj Mahal, Agra, Uttar Pradesh'
        },
        'munnar': {
            url: 'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/94/Munnar_Tea_Plantations-WUS07343-Pano.jpg/1280px-Munnar_Tea_Plantations-WUS07343-Pano.jpg',
            fallback: '/static/images/fallbacks/hill-stations-and-nature.svg',
            caption: 'Munnar Hill Station, Kerala'
        },
        'ladakh': {
            url: 'https://commons.wikimedia.org/wiki/Special:FilePath/Pangong_lake.jpg?width=1200',
            fallback: '/static/images/fallbacks/hill-stations-and-nature.svg',
            caption: 'Pangong Tso, Ladakh'
        },
        'hampi': {
            url: 'https://commons.wikimedia.org/wiki/Special:FilePath/Virupaksha_Temple_in_Hampi.jpg?width=1200',
            fallback: '/static/images/fallbacks/historical-places-and-museums.svg',
            caption: 'Group of Monuments at Hampi, Karnataka'
        },
        'goa': {
            url: 'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/9c/Palolem_Beach%2C_South_Goa.jpg/1280px-Palolem_Beach%2C_South_Goa.jpg',
            fallback: '/static/images/fallbacks/beaches-and-coastal.svg',
            caption: 'Goa Coast & Beaches'
        },
        'rajasthan': {
            url: 'https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fb/20191219_Fort_Amber%2C_Amer%2C_Jaipur_0955_9481.jpg/960px-20191219_Fort_Amber%2C_Amer%2C_Jaipur_0955_9481.jpg',
            fallback: '/static/images/fallbacks/historical-places-and-museums.svg',
            caption: 'Amber Fort, Jaipur, Rajasthan'
        },
        'varanasi': {
            url: 'https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ad/Dasaswamedh_ghat-varanasi_india-andres_larin.jpg/960px-Dasaswamedh_ghat-varanasi_india-andres_larin.jpg',
            fallback: '/static/images/fallbacks/temples-and-religious.svg',
            caption: 'Dashashwamedh Ghat, Varanasi, Uttar Pradesh'
        },
        'meghalaya': {
            url: 'https://thumb.wikimedia.org/wikipedia/commons/thumb/7/78/NohKaLikai_Falls_V2_Wiki.jpg/960px-NohKaLikai_Falls_V2_Wiki.jpg',
            fallback: '/static/images/fallbacks/waterfalls.svg',
            caption: 'Nohkalikai Falls, Meghalaya'
        },
        'kerala-backwaters': {
            url: 'https://upload.wikimedia.org/wikipedia/commons/8/88/House_Boat_in_morning%2C_Alappuzha%2C_Kerala.jpg',
            fallback: '/static/images/fallbacks/dams-lakes-and-backwaters.svg',
            caption: 'Alappuzha Backwaters, Kerala'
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
