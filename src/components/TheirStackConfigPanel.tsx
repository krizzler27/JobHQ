import React, { useEffect, useState } from 'react';
import { Clock, KeyRound, Save, ShieldCheck, Trash2 } from 'lucide-react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';
import type { TheirStackConfig, WorkerConfig } from '../types';
import { formatLocalDateTime } from '../utils/appHelpers';

const parseClampedInt = (raw: string, min: number, max: number, fallback: number): number => {
  const parsed = Number.parseInt(raw, 10);
  if (Number.isNaN(parsed)) return fallback;
  return Math.max(min, Math.min(max, parsed));
};

export interface TheirStackConfigPanelProps {
  config?: TheirStackConfig | null;
  onConfigUpdated?: (updated: TheirStackConfig) => void;
  title?: string;
}

export const TheirStackConfigPanel: React.FC<TheirStackConfigPanelProps> = ({
  config: externalConfig,
  onConfigUpdated,
  title = 'TheirStack Job Search',
}) => {
  const { toast } = useToast();
  const [config, setConfig] = useState<TheirStackConfig | null>(externalConfig ?? null);
  const [worker, setWorker] = useState<WorkerConfig | null>(null);
  const [isEnabled, setIsEnabled] = useState(externalConfig?.is_enabled ?? false);
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [dailyLimitInput, setDailyLimitInput] = useState(
    String(externalConfig?.daily_credit_limit ?? 10),
  );
  const [maxAgeDaysInput, setMaxAgeDaysInput] = useState(
    String(externalConfig?.max_age_days ?? 5),
  );
  const [directEmployerOnly, setDirectEmployerOnly] = useState(
    externalConfig?.direct_employer_only ?? false,
  );
  const [saving, setSaving] = useState(false);
  const [savingWorker, setSavingWorker] = useState(false);

  const syncFormState = (cfg: TheirStackConfig) => {
    setConfig(cfg);
    setIsEnabled(cfg.is_enabled);
    setDailyLimitInput(String(cfg.daily_credit_limit));
    setMaxAgeDaysInput(String(cfg.max_age_days));
    setDirectEmployerOnly(cfg.direct_employer_only);
  };

  useEffect(() => {
    if (externalConfig) {
      syncFormState(externalConfig);
    }
  }, [externalConfig]);

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      try {
        const [cfg, workers] = await Promise.all([
          externalConfig ? Promise.resolve(externalConfig) : api.getTheirStackConfig(),
          api.getWorkers(),
        ]);
        if (!mounted) return;
        syncFormState(cfg);
        setWorker(workers.find((w) => w.name === 'theirstack_job_sync') ?? null);
      } catch {
        // Non-fatal: individual views handle retry
      }
    };
    load();
    return () => {
      mounted = false;
    };
  }, [externalConfig]);

  const hasApiKeyProvided = Boolean(apiKeyInput.trim() || config?.has_api_key);

  const handleToggleEnabled = (nextEnabled: boolean) => {
    if (nextEnabled && !hasApiKeyProvided) {
      toast.error('API Key Required', 'Add your TheirStack API key before enabling TheirStack Jobs.');
      return;
    }
    setIsEnabled(nextEnabled);
  };

  const handleSave = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (isEnabled && !hasApiKeyProvided) {
      toast.error('API Key Required', 'Add your TheirStack API key before enabling TheirStack Jobs.');
      return;
    }
    setSaving(true);
    try {
      const updated = await api.updateTheirStackConfig({
        is_enabled: isEnabled,
        api_key: apiKeyInput.trim() ? apiKeyInput.trim() : undefined,
        daily_credit_limit: parseClampedInt(dailyLimitInput, 1, 200, 10),
        max_age_days: parseClampedInt(maxAgeDaysInput, 1, 30, 5),
        direct_employer_only: directEmployerOnly,
      });
      syncFormState(updated);
      setApiKeyInput('');
      onConfigUpdated?.(updated);
      toast.success('TheirStack Settings Saved', 'Job discovery configuration updated.');
    } catch (err) {
      toast.error('Save Failed', err instanceof Error ? err.message : 'Could not save settings.');
    } finally {
      setSaving(false);
    }
  };

  const handleClearKey = async () => {
    setSaving(true);
    try {
      const updated = await api.updateTheirStackConfig({
        clear_api_key: true,
        is_enabled: false,
      });
      syncFormState(updated);
      setApiKeyInput('');
      onConfigUpdated?.(updated);
      toast.success('API Key Removed', 'TheirStack credentials cleared and integration paused.');
    } catch (err) {
      toast.error('Failed to Clear Key', err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setSaving(false);
    }
  };

  const handleWorkerUpdate = async (payload: { is_enabled?: boolean; interval_minutes?: number }) => {
    setSavingWorker(true);
    try {
      const updated = await api.updateWorker('theirstack_job_sync', payload);
      setWorker(updated);
      toast.success(
        updated.is_enabled ? 'Scheduled Sync Enabled' : 'Scheduled Sync Paused',
        updated.is_enabled
          ? 'TheirStack worker will run automatically on schedule.'
          : 'TheirStack worker will only run when you fetch manually.',
      );
    } catch (err) {
      toast.error('Worker Update Failed', err instanceof Error ? err.message : 'Could not update schedule.');
    } finally {
      setSavingWorker(false);
    }
  };

  return (
    <div className="studio-card rounded-2xl border border-[#e5e3dc] dark:border-slate-800 p-6 space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3 pb-3 border-b border-[#e5e3dc] dark:border-slate-800">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-semibold text-stone-900 dark:text-slate-100">{title}</h3>
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${
                isEnabled && config?.has_api_key
                  ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300'
                  : 'bg-stone-100 text-stone-600 dark:bg-slate-800 dark:text-slate-400'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  isEnabled && config?.has_api_key ? 'bg-emerald-500 ring-4 ring-emerald-500/20' : 'bg-stone-400'
                }`}
              />
              {isEnabled && config?.has_api_key ? 'Active' : 'Disabled'}
            </span>
          </div>
          <p className="text-xs text-stone-500 dark:text-slate-400 mt-1">
            Optional job search using your Job Preferences. Your key stays encrypted on this device.
          </p>
        </div>

        <label className="inline-flex items-center gap-2 text-xs font-semibold text-stone-800 dark:text-slate-200 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={isEnabled}
            onChange={(e) => handleToggleEnabled(e.target.checked)}
            className="rounded border-[#e5e3dc] dark:border-slate-600 text-[#234aff] focus:ring-[#234aff]"
          />
          <span>Enable TheirStack Jobs</span>
        </label>
      </div>

      <form onSubmit={handleSave} className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="md:col-span-2">
            <label className="block text-xs font-semibold text-stone-700 dark:text-slate-300 mb-1.5">
              TheirStack API Key
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative flex-1 min-w-[220px]">
                <KeyRound className="w-3.5 h-3.5 text-stone-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="password"
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  placeholder={
                    config?.has_api_key
                      ? `Saved (${config.api_key_preview}) - enter new key to replace`
                      : 'Paste your TheirStack API key'
                  }
                  className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-[#234aff]/30"
                />
              </div>
              {config?.has_api_key && (
                <button
                  type="button"
                  onClick={handleClearKey}
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-rose-200 dark:border-rose-900/60 text-rose-700 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/30 disabled:opacity-60"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Clear Key
                </button>
              )}
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-stone-700 dark:text-slate-300 mb-1.5">
              Max Jobs Per Search
            </label>
            <input
              type="text"
              inputMode="numeric"
              value={dailyLimitInput}
              onChange={(e) => setDailyLimitInput(e.target.value.replace(/[^\d]/g, ''))}
              onBlur={() => setDailyLimitInput(String(parseClampedInt(dailyLimitInput, 1, 200, 10)))}
              className="w-full px-3 py-2 text-xs font-mono-tabular rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
            />
            <p className="text-[11px] text-stone-500 dark:text-slate-400 mt-1">
              Maximum jobs to pull at once (1 credit per job returned).
            </p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-stone-700 dark:text-slate-300 mb-1.5">
              Posted Within (Days)
            </label>
            <input
              type="text"
              inputMode="numeric"
              value={maxAgeDaysInput}
              onChange={(e) => setMaxAgeDaysInput(e.target.value.replace(/[^\d]/g, ''))}
              onBlur={() => setMaxAgeDaysInput(String(parseClampedInt(maxAgeDaysInput, 1, 30, 5)))}
              className="w-full px-3 py-2 text-xs font-mono-tabular rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
            />
            <p className="text-[11px] text-stone-500 dark:text-slate-400 mt-1">
              Only looks for jobs posted within this many days.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <label className="inline-flex items-center gap-2 text-xs text-stone-700 dark:text-slate-300 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={directEmployerOnly}
              onChange={(e) => setDirectEmployerOnly(e.target.checked)}
              className="rounded border-[#e5e3dc] dark:border-slate-600 text-[#234aff] focus:ring-[#234aff]"
            />
            <span>Direct employers only (exclude staffing agencies)</span>
          </label>

          <button
            type="submit"
            disabled={saving}
            className="btn-cobalt inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white rounded-xl shadow-xs disabled:opacity-60"
          >
            <Save className="w-3.5 h-3.5" />
            {saving ? 'Saving...' : 'Save Settings'}
          </button>
        </div>
      </form>

      {/* Background Worker Schedule (Off by default) */}
      {worker && (
        <div className="rounded-xl border border-[#e5e3dc] dark:border-slate-800 bg-[#f9f8f6] dark:bg-[#0e1420]/70 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-start gap-2.5">
              <Clock className="w-4 h-4 text-stone-500 dark:text-slate-400 mt-0.5 shrink-0" />
              <div>
                <div className="text-xs font-semibold text-stone-900 dark:text-slate-100">
                  Automatic Schedule
                </div>
                <p className="text-[11px] text-stone-500 dark:text-slate-400 mt-0.5">
                  Off by default so no credits are used automatically.
                </p>
              </div>
            </div>

            <label className="inline-flex items-center gap-2 text-xs font-semibold text-stone-800 dark:text-slate-200 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={worker.is_enabled}
                disabled={savingWorker}
                onChange={(e) => handleWorkerUpdate({ is_enabled: e.target.checked })}
                className="rounded border-[#e5e3dc] dark:border-slate-600 text-[#234aff] focus:ring-[#234aff]"
              />
              <span>{worker.is_enabled ? 'Scheduled On' : 'Manual Only'}</span>
            </label>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 text-[11px] text-stone-600 dark:text-slate-400">
            <div className="flex items-center gap-2">
              <span>Interval:</span>
              <select
                value={worker.interval_minutes}
                disabled={savingWorker}
                onChange={(e) => handleWorkerUpdate({ interval_minutes: Number(e.target.value) })}
                className="px-2.5 py-1 rounded-lg border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-800 dark:text-slate-200 font-medium"
              >
                {worker.interval_options.map((opt) => (
                  <option key={opt.minutes} value={opt.minutes}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-3 font-mono-tabular">
              <span className="inline-flex items-center gap-1">
                <ShieldCheck className="w-3.5 h-3.5 text-stone-400" />
                Last run: {worker.last_run_at ? formatLocalDateTime(worker.last_run_at) : 'Never'}
              </span>
              {worker.last_error && (
                <span className="text-rose-600 dark:text-rose-400 truncate max-w-[220px]" title={worker.last_error}>
                  {worker.last_error}
                </span>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
