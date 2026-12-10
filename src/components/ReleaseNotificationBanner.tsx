import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowUpRight, Download, RefreshCw, X } from 'lucide-react';
import type { Update } from '@tauri-apps/plugin-updater';
import { api } from '../api.ts';
import { useToast } from '../context/ToastContext.tsx';
import type { ReleaseAnnouncement, UpdatesStatusResponse } from '../types.ts';
import { isTauriEnvironment } from '../utils/desktopNotification.ts';
import { openExternalUrl } from '../utils/externalLink.ts';

interface DownloadProgressState {
  downloaded: number;
  total: number | null;
  pct: number;
}

const SEVERITY_STYLES: Record<
  string,
  { dot: string; border: string; badge: string; label: string }
> = {
  critical: {
    dot: 'bg-rose-500 ring-4 ring-rose-500/20',
    border: 'border-l-4 border-l-rose-500',
    badge: 'bg-rose-500/10 text-rose-700 dark:text-rose-300',
    label: 'Important',
  },
  warning: {
    dot: 'bg-amber-500 ring-4 ring-amber-500/20',
    border: 'border-l-4 border-l-amber-500',
    badge: 'bg-amber-500/10 text-amber-700 dark:text-amber-300',
    label: 'Notice',
  },
  info: {
    dot: 'bg-[#234aff] ring-4 ring-[#234aff]/20',
    border: 'border-l-4 border-l-[#234aff]',
    badge: 'bg-[#234aff]/10 text-[#234aff] dark:text-blue-300',
    label: 'Release Note',
  },
};

export const ReleaseNotificationBanner: React.FC = () => {
  const { toast } = useToast();
  const [nativeUpdate, setNativeUpdate] = useState<Update | null>(null);
  const [backendUpdates, setBackendUpdates] = useState<UpdatesStatusResponse | null>(null);
  const [announcements, setAnnouncements] = useState<ReleaseAnnouncement[]>([]);
  const [updateDismissed, setUpdateDismissed] = useState(false);
  const [updating, setUpdating] = useState(false);
  const [progress, setProgress] = useState<DownloadProgressState | null>(null);
  const [dismissingIds, setDismissingIds] = useState<Record<string, boolean>>({});

  const nativeUpdateRef = useRef<Update | null>(null);

  useEffect(() => {
    let cancelled = false;

    const checkForUpdates = async () => {
      // 1. Check backend manifest & announcements
      try {
        const res = await api.getUpdates();
        if (!cancelled) {
          setBackendUpdates(res);
          setAnnouncements(Array.isArray(res.announcements) ? res.announcements : []);
        }
      } catch {
        // Silent failure on startup when offline or endpoint unavailable
      }

      // 2. Check Tauri native auto-updater when running in desktop shell
      if (isTauriEnvironment()) {
        try {
          const { check } = await import('@tauri-apps/plugin-updater');
          const update = await check();
          if (cancelled) {
            if (update) await update.close().catch(() => {});
            return;
          }
          if (update) {
            nativeUpdateRef.current = update;
            setNativeUpdate(update);
          }
        } catch {
          // Silent fallback to backend manifest check
        }
      }
    };

    void checkForUpdates();

    return () => {
      cancelled = true;
      if (nativeUpdateRef.current) {
        void nativeUpdateRef.current.close().catch(() => {});
        nativeUpdateRef.current = null;
      }
    };
  }, []);

  const handleInstallAndRestart = useCallback(async () => {
    if (!nativeUpdate || updating) return;
    setUpdating(true);
    setProgress({ downloaded: 0, total: null, pct: 0 });

    let downloadedBytes = 0;
    let totalBytes: number | null = null;
    let maxPct = 0;

    try {
      await nativeUpdate.downloadAndInstall((event) => {
        if (event.event === 'Started') {
          totalBytes = event.data.contentLength ?? null;
          setProgress({ downloaded: 0, total: totalBytes, pct: 0 });
        } else if (event.event === 'Progress') {
          downloadedBytes += event.data.chunkLength;
          const rawPct =
            totalBytes && totalBytes > 0
              ? Math.min(99, Math.round((downloadedBytes / totalBytes) * 100))
              : maxPct;
          maxPct = Math.max(maxPct, rawPct);
          setProgress({ downloaded: downloadedBytes, total: totalBytes, pct: maxPct });
        } else if (event.event === 'Finished') {
          maxPct = 100;
          setProgress({ downloaded: downloadedBytes, total: totalBytes, pct: 100 });
        }
      });

      toast.success('Update installed', 'Restarting JobHQ to apply the update...');
      nativeUpdateRef.current = null;
      const { relaunch } = await import('@tauri-apps/plugin-process');
      await relaunch();
    } catch (err) {
      setUpdating(false);
      setProgress(null);
      const message = err instanceof Error ? err.message : 'Could not complete update.';
      toast.error('Update failed', message);
    }
  }, [nativeUpdate, updating, toast]);

  const handleOpenLink = useCallback(
    async (url: string) => {
      await openExternalUrl(url, {
        showToast: (type, title, options) => {
          toast[type](title, options);
        },
      });
    },
    [toast],
  );

  const handleDismissAnnouncement = useCallback(
    async (id: string) => {
      if (dismissingIds[id]) return;
      setDismissingIds((prev) => ({ ...prev, [id]: true }));
      try {
        await api.dismissAnnouncement(id);
        setAnnouncements((prev) => prev.filter((item) => item.id !== id));
        toast.success('Announcement dismissed');
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Unable to dismiss announcement.';
        toast.error('Dismiss failed', message);
      } finally {
        setDismissingIds((prev) => {
          const next = { ...prev };
          delete next[id];
          return next;
        });
      }
    },
    [dismissingIds, toast],
  );

  const showNativeUpdate = Boolean(nativeUpdate) && !updateDismissed;
  const showBackendUpdate =
    !showNativeUpdate && Boolean(backendUpdates?.update_available) && !updateDismissed;

  if (!showNativeUpdate && !showBackendUpdate && announcements.length === 0) {
    return null;
  }

  const updateVersion = nativeUpdate?.version ?? backendUpdates?.latest_version ?? '';
  const updateNotes = nativeUpdate?.body ?? backendUpdates?.release_notes ?? null;
  const fallbackDownloadUrl = backendUpdates?.download_url ?? null;

  return (
    <div className="px-6 pt-4 max-w-[1440px] w-full mx-auto shrink-0 space-y-3">
      {(showNativeUpdate || showBackendUpdate) && (
        <div className="studio-card rounded-2xl px-4 py-3.5 border-l-4 border-l-[#234aff] shadow-2xs">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-start gap-3 min-w-0 flex-1">
              <span className="mt-1.5 h-2 w-2 rounded-full bg-[#234aff] ring-4 ring-[#234aff]/20 shrink-0" />
              <div className="min-w-0 space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-bold text-stone-900 dark:text-slate-100">
                    Update Available
                  </span>
                  {updateVersion && (
                    <span className="font-mono-tabular text-[11px] font-bold px-2 py-0.5 rounded-md bg-[#234aff]/10 text-[#234aff] dark:text-blue-300">
                      v{updateVersion}
                    </span>
                  )}
                  {backendUpdates?.current_version && (
                    <span className="font-mono-tabular text-[11px] text-stone-500 dark:text-slate-400">
                      Current: v{backendUpdates.current_version}
                    </span>
                  )}
                </div>
                {updateNotes && (
                  <p className="text-xs text-stone-600 dark:text-slate-300 line-clamp-2">
                    {updateNotes}
                  </p>
                )}
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {showNativeUpdate ? (
                <button
                  type="button"
                  onClick={handleInstallAndRestart}
                  disabled={updating}
                  className="btn-cobalt inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg disabled:opacity-60 cursor-pointer"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${updating ? 'animate-spin' : ''}`} />
                  {updating
                    ? progress && progress.pct > 0
                      ? `Updating ${progress.pct}%`
                      : 'Downloading...'
                    : 'Update & Restart'}
                </button>
              ) : fallbackDownloadUrl ? (
                <button
                  type="button"
                  onClick={() => handleOpenLink(fallbackDownloadUrl)}
                  className="btn-cobalt inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download
                </button>
              ) : null}

              {!updating && (
                <button
                  type="button"
                  onClick={() => setUpdateDismissed(true)}
                  aria-label="Dismiss update notification"
                  className="p-1.5 rounded-lg text-stone-400 hover:text-stone-700 dark:hover:text-slate-200 hover:bg-[#f6f5f2] dark:hover:bg-slate-800 transition-colors cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>

          {updating && progress && (
            <div className="mt-3 space-y-1">
              <div className="h-1.5 w-full rounded-full bg-[#eeece6] dark:bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-[#234aff] rounded-full transition-all duration-200"
                  style={{ width: `${progress.pct}%` }}
                />
              </div>
              <div className="flex justify-between text-[11px] font-mono-tabular text-stone-500 dark:text-slate-400">
                <span>Installing release package...</span>
                <span>{progress.pct}%</span>
              </div>
            </div>
          )}
        </div>
      )}

      {announcements.map((announcement) => {
        const style = SEVERITY_STYLES[announcement.severity ?? 'info'] ?? SEVERITY_STYLES.info;
        const isDismissing = Boolean(dismissingIds[announcement.id]);

        return (
          <div
            key={announcement.id}
            className={`studio-card rounded-2xl px-4 py-3 shadow-2xs ${style.border}`}
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-start gap-3 min-w-0 flex-1">
                <span className={`mt-1.5 h-2 w-2 rounded-full shrink-0 ${style.dot}`} />
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-bold text-stone-900 dark:text-slate-100">
                      {announcement.title}
                    </span>
                    <span
                      className={`text-[10px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded ${style.badge}`}
                    >
                      {style.label}
                    </span>
                  </div>
                  <p className="text-xs text-stone-600 dark:text-slate-300">
                    {announcement.message}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {announcement.link && (
                  <button
                    type="button"
                    onClick={() => handleOpenLink(announcement.link!)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold text-[#234aff] dark:text-blue-300 bg-[#234aff]/8 hover:bg-[#234aff]/15 rounded-lg transition-colors cursor-pointer"
                  >
                    Details
                    <ArrowUpRight className="w-3.5 h-3.5" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => handleDismissAnnouncement(announcement.id)}
                  disabled={isDismissing}
                  className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold text-stone-600 dark:text-slate-300 bg-white dark:bg-[#182030] border border-[#e5e3dc] dark:border-slate-700 hover:bg-[#f6f5f2] dark:hover:bg-slate-800 rounded-lg disabled:opacity-50 transition-colors cursor-pointer"
                >
                  <X className="w-3 h-3" />
                  {isDismissing ? 'Dismissing...' : 'Dismiss'}
                </button>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
};
