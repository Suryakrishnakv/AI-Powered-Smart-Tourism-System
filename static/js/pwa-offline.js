(function () {
    const DB_NAME = 'kerala_smart_tour_offline_db';
    const DB_VERSION = 1;
    let deferredPrompt = null;

    function openOfflineDB() {
        return new Promise((resolve, reject) => {
            if (!('indexedDB' in window)) {
                reject(new Error('IndexedDB unavailable'));
                return;
            }
            const req = indexedDB.open(DB_NAME, DB_VERSION);
            req.onupgradeneeded = (e) => {
                const db = e.target.result;
                if (!db.objectStoreNames.contains('trips')) db.createObjectStore('trips', { keyPath: 'id' });
                if (!db.objectStoreNames.contains('destinations')) db.createObjectStore('destinations', { keyPath: 'id' });
                if (!db.objectStoreNames.contains('sync_queue')) db.createObjectStore('sync_queue', { keyPath: 'client_sync_id' });
            };
            req.onsuccess = () => resolve(req.result);
            req.onerror = () => reject(req.error);
        });
    }

    async function putRecords(storeName, items) {
        const db = await openOfflineDB();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(storeName, 'readwrite');
            const store = tx.objectStore(storeName);
            items.forEach((item) => store.put(item));
            tx.oncomplete = () => resolve(true);
            tx.onerror = () => reject(tx.error);
        });
    }

    async function getAllRecords(storeName) {
        const db = await openOfflineDB();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(storeName, 'readonly');
            const store = tx.objectStore(storeName);
            const req = store.getAll();
            req.onsuccess = () => resolve(req.result || []);
            req.onerror = () => reject(req.error);
        });
    }

    async function deleteRecord(storeName, key) {
        const db = await openOfflineDB();
        return new Promise((resolve, reject) => {
            const tx = db.transaction(storeName, 'readwrite');
            tx.objectStore(storeName).delete(key);
            tx.oncomplete = () => resolve(true);
            tx.onerror = () => reject(tx.error);
        });
    }

    function getCsrfToken() {
        const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        if (match) return decodeURIComponent(match[1]);
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute('content') : '';
    }

    async function cacheTripForOffline(tripPayload) {
        const stamped = { ...tripPayload, cached_at: new Date().toISOString() };
        await putRecords('trips', [stamped]);
        return stamped;
    }

    async function cacheDestinationForOffline(destPayload) {
        const stamped = { ...destPayload, cached_at: new Date().toISOString() };
        await putRecords('destinations', [stamped]);
        return stamped;
    }

    async function downloadOfflineBundle() {
        const fb = document.getElementById('pwaSyncFeedback');
        try {
            const res = await fetch('/destinations/api/offline-bundle/', { credentials: 'same-origin' });
            if (res.status === 401) {
                if (fb) {
                    fb.className = 'alert alert-warning small mb-4';
                    fb.textContent = 'Sign in to download your personal trips & favourites for offline use.';
                    fb.classList.remove('d-none');
                }
                return;
            }
            const data = await res.json();
            if (data.status === 'success') {
                const nowIso = data.server_timestamp || new Date().toISOString();
                if (Array.isArray(data.trips) && data.trips.length) {
                    await putRecords('trips', data.trips.map((t) => ({ ...t, cached_at: nowIso })));
                }
                if (Array.isArray(data.destinations) && data.destinations.length) {
                    await putRecords('destinations', data.destinations.map((d) => ({ ...d, cached_at: nowIso })));
                }
                if (fb) {
                    fb.className = 'alert alert-success small mb-4';
                    fb.textContent = `Downloaded ${data.trips.length} trip(s) and ${data.destinations.length} destination guide(s) cleanly at ${new Date(nowIso).toLocaleString()}.`;
                    fb.classList.remove('d-none');
                }
                renderOfflineLibraryPage();
            }
        } catch (err) {
            if (fb) {
                fb.className = 'alert alert-danger small mb-4';
                fb.textContent = 'Currently offline — unable to download fresh bundle until internet returns.';
                fb.classList.remove('d-none');
            }
        }
    }

    async function queueOfflineTripUpdate(tripId, baseSyncVersion, title, notes) {
        const cid = `offline-trip-${tripId}-${Date.now()}`;
        await putRecords('sync_queue', [{
            client_sync_id: cid,
            trip_id: tripId,
            base_sync_version: baseSyncVersion,
            title: title,
            notes: notes,
            queued_at: new Date().toISOString(),
        }]);
        renderOfflineLibraryPage();
    }

    async function syncPendingChanges() {
        const fb = document.getElementById('pwaSyncFeedback');
        const queue = await getAllRecords('sync_queue');
        if (!queue.length) {
            if (fb) {
                fb.className = 'alert alert-info small mb-4';
                fb.textContent = 'All offline changes are already synchronized with the server.';
                fb.classList.remove('d-none');
            }
            return;
        }
        if (!navigator.onLine) {
            if (fb) {
                fb.className = 'alert alert-warning small mb-4';
                fb.textContent = `You are offline. ${queue.length} pending change(s) will sync automatically when connectivity returns.`;
                fb.classList.remove('d-none');
            }
            return;
        }

        try {
            const res = await fetch('/destinations/api/trip/sync/', {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken(),
                },
                body: JSON.stringify({ actions: queue }),
            });
            const data = await res.json();
            if (Array.isArray(data.results)) {
                let syncedCount = 0;
                let conflictCount = 0;
                for (const r of data.results) {
                    if (r.status === 'synced' || r.status === 'duplicate_skipped') {
                        await deleteRecord('sync_queue', r.client_sync_id);
                        syncedCount++;
                    } else if (r.status === 'conflict') {
                        conflictCount++;
                    }
                }
                if (fb) {
                    fb.className = conflictCount ? 'alert alert-warning small mb-4' : 'alert alert-success small mb-4';
                    fb.textContent = conflictCount
                        ? `Synced ${syncedCount} item(s). ${conflictCount} conflict(s) detected: newer server edits were preserved and NOT overwritten.`
                        : `Successfully synchronized ${syncedCount} offline update(s)!`;
                    fb.classList.remove('d-none');
                }
                renderOfflineLibraryPage();
            }
        } catch (err) {
            if (fb) {
                fb.className = 'alert alert-warning small mb-4';
                fb.textContent = 'Sync interrupted — offline queue preserved safely for retry.';
                fb.classList.remove('d-none');
            }
        }
    }

    async function renderOfflineLibraryPage() {
        const badge = document.getElementById('pwaNetStatusBadge');
        if (badge) {
            badge.textContent = navigator.onLine ? 'Online & Ready to Sync' : 'Offline Mode (Local IndexedDB)';
            badge.className = navigator.onLine ? 'badge bg-success px-3 py-2' : 'badge bg-warning text-dark px-3 py-2';
        }
        const tripsEl = document.getElementById('offlineTripsList');
        const destsEl = document.getElementById('offlineDestsList');
        const pendingEl = document.getElementById('offlinePendingCount');
        if (!tripsEl || !destsEl) return;

        try {
            const [trips, dests, queue] = await Promise.all([
                getAllRecords('trips'),
                getAllRecords('destinations'),
                getAllRecords('sync_queue'),
            ]);
            if (pendingEl) pendingEl.textContent = `${queue.length} pending sync`;

            if (!trips.length) {
                tripsEl.innerHTML = '<p class="text-muted mb-0">No saved trips cached offline yet. Open any trip or click "Download My Offline Bundle" while online.</p>';
            } else {
                tripsEl.innerHTML = '';
                trips.forEach((t) => {
                    const box = document.createElement('div');
                    box.className = 'p-3 mb-2 rounded-3 bg-light border';
                    const stopsHtml = (t.stops || []).map((s) => `<li>Day ${s.day_number || 1}: <strong>${s.name}</strong> (${s.district || ''})</li>`).join('');
                    box.innerHTML = `
                        <div class="d-flex justify-content-between align-items-start gap-2">
                            <strong class="text-dark">${t.title}</strong>
                            <span class="badge bg-success-subtle text-success">v${t.sync_version || 1}</span>
                        </div>
                        <div class="text-muted mb-1">Distance: ${t.total_distance_km || 0} km &bull; Cached: ${t.cached_at ? new Date(t.cached_at).toLocaleString() : 'Local'}</div>
                        ${stopsHtml ? `<ul class="ps-3 mb-2">${stopsHtml}</ul>` : ''}
                        <div class="d-flex gap-1">
                            <input type="text" class="form-control form-control-sm offline-note-input" value="${(t.notes || '').replace(/"/g, '&quot;')}" placeholder="Offline travel note...">
                            <button type="button" class="btn btn-outline-primary btn-sm text-nowrap save-offline-note-btn">Queue Note</button>
                        </div>
                    `;
                    box.querySelector('.save-offline-note-btn').addEventListener('click', () => {
                        const newNote = box.querySelector('.offline-note-input').value;
                        queueOfflineTripUpdate(t.id, t.sync_version || 1, t.title, newNote);
                    });
                    tripsEl.appendChild(box);
                });
            }

            if (!dests.length) {
                destsEl.innerHTML = '<p class="text-muted mb-0">No destination guides cached yet.</p>';
            } else {
                destsEl.innerHTML = dests.map((d) => `
                    <div class="p-3 mb-2 rounded-3 bg-light border">
                        <strong class="text-dark">${d.name}</strong> <span class="badge bg-primary-subtle text-primary">${d.district || ''}</span>
                        <div class="text-muted">Entry: ${d.entry_fee || 'N/A'} &bull; Hours: ${d.opening_hours || 'N/A'}</div>
                        <div class="text-muted">Safety: ${d.safety_instructions || 'Follow local authority signage.'}</div>
                        <div class="text-muted" style="font-size:0.72rem;">Last Cached: ${d.cached_at ? new Date(d.cached_at).toLocaleString() : 'Local'}</div>
                    </div>
                `).join('');
            }
        } catch (err) {
            tripsEl.textContent = 'Offline IndexedDB storage unavailable in this browser.';
        }
    }

    // Register Root-Scoped Service Worker & Install Prompt
    if ('serviceWorker' in navigator) {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
        });
    }

    window.addEventListener('beforeinstallprompt', (e) => {
        e.preventDefault();
        deferredPrompt = e;
        const banner = document.getElementById('pwaInstallBanner');
        if (banner) banner.classList.remove('d-none');
    });

    window.addEventListener('online', () => {
        syncPendingChanges();
        renderOfflineLibraryPage();
    });
    window.addEventListener('offline', () => {
        renderOfflineLibraryPage();
    });

    document.addEventListener('DOMContentLoaded', () => {
        const instBtn = document.getElementById('pwaInstallConfirmBtn');
        const dismissBtn = document.getElementById('pwaInstallDismissBtn');
        if (instBtn) {
            instBtn.addEventListener('click', async () => {
                if (!deferredPrompt) return;
                deferredPrompt.prompt();
                await deferredPrompt.userChoice;
                deferredPrompt = null;
                document.getElementById('pwaInstallBanner')?.classList.add('d-none');
            });
        }
        if (dismissBtn) {
            dismissBtn.addEventListener('click', () => {
                document.getElementById('pwaInstallBanner')?.classList.add('d-none');
            });
        }
        document.getElementById('pwaRefreshOfflineBundleBtn')?.addEventListener('click', downloadOfflineBundle);
        document.getElementById('pwaSyncNowBtn')?.addEventListener('click', syncPendingChanges);
    });

    window.KeralaPWA = {
        cacheTripForOffline,
        cacheDestinationForOffline,
        downloadOfflineBundle,
        queueOfflineTripUpdate,
        syncPendingChanges,
        renderOfflineLibraryPage,
    };
})();
