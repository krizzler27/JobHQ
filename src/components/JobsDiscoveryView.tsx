import React, { useCallback, useEffect, useState } from 'react';
import {
  Bookmark,
  Briefcase,
  CheckCircle2,
  Compass,
  ExternalLink,
  Eye,
  EyeOff,
  MapPin,
  RefreshCw,
  Save,
  Search,
  SlidersHorizontal,
  Trash2,
} from 'lucide-react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';
import type {
  CandidateProfile,
  DiscoveredJob,
  DiscoveredJobCounts,
  DiscoveredJobStatus,
  SeniorityLevel,
  TheirStackConfig,
  TheirStackPreviewResult,
  WorkplaceType,
} from '../types';
import { formatLocalDateTime } from '../utils/appHelpers';

export interface JobsDiscoveryViewProps {
  candidateProfile?: CandidateProfile | null;
  onSaveCandidateProfile?: (payload: Partial<CandidateProfile>) => Promise<void>;
  onApplicationCreated?: () => Promise<void> | void;
  onCountsChanged?: (newCount: number) => void;
  onOpenSettings?: () => void;
}

const SENIORITY_OPTIONS: { value: SeniorityLevel; label: string }[] = [
  { value: 'intern', label: 'Intern' },
  { value: 'junior', label: 'Junior' },
  { value: 'mid_level', label: 'Mid-Level' },
  { value: 'senior', label: 'Senior' },
  { value: 'staff', label: 'Staff' },
  { value: 'lead', label: 'Lead' },
  { value: 'manager', label: 'Manager' },
  { value: 'executive', label: 'Executive' },
];

const WORKPLACE_OPTIONS: { value: WorkplaceType; label: string }[] = [
  { value: 'remote', label: 'Remote' },
  { value: 'hybrid', label: 'Hybrid' },
  { value: 'on_site', label: 'On-site' },
];

const parseCsvList = (value: string): string[] =>
  value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean);

const parseClampedInt = (raw: string, min: number, max: number, fallback: number): number => {
  const parsed = Number.parseInt(raw, 10);
  if (Number.isNaN(parsed)) return fallback;
  return Math.max(min, Math.min(max, parsed));
};

const STATUS_TABS: { key: DiscoveredJobStatus | 'all'; label: string }[] = [
  { key: 'new', label: 'New' },
  { key: 'saved', label: 'Saved' },
  { key: 'applied', label: 'Applied' },
  { key: 'dismissed', label: 'Dismissed' },
  { key: 'all', label: 'All' },
];

export const JobsDiscoveryView: React.FC<JobsDiscoveryViewProps> = ({
  candidateProfile,
  onSaveCandidateProfile,
  onApplicationCreated,
  onCountsChanged,
  onOpenSettings,
}) => {
  const { toast } = useToast();
  const [jobs, setJobs] = useState<DiscoveredJob[]>([]);
  const [counts, setCounts] = useState<DiscoveredJobCounts>({
    new: 0,
    saved: 0,
    applied: 0,
    dismissed: 0,
    all: 0,
  });
  const [config, setConfig] = useState<TheirStackConfig | null>(null);
  const [statusFilter, setStatusFilter] = useState<DiscoveredJobStatus | 'all'>('new');
  const [search, setSearch] = useState('');
  const [fetchCountInput, setFetchCountInput] = useState<string>('10');
  const [loading, setLoading] = useState(true);
  const [fetching, setFetching] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [syncingBalance, setSyncingBalance] = useState(false);
  const [resettingCursor, setResettingCursor] = useState(false);
  const [preview, setPreview] = useState<TheirStackPreviewResult | null>(null);
  const [busyJobId, setBusyJobId] = useState<number | null>(null);
  const [showFilters, setShowFilters] = useState(false);
  const [savingFilters, setSavingFilters] = useState(false);
  const [filtersDirty, setFiltersDirty] = useState(false);
  const [targetTitlesText, setTargetTitlesText] = useState('');
  const [skillsText, setSkillsText] = useState('');
  const [keywordsText, setKeywordsText] = useState('');
  const [excludedText, setExcludedText] = useState('');
  const [citiesText, setCitiesText] = useState('');
  const [countriesText, setCountriesText] = useState('');
  const [seniorityLevels, setSeniorityLevels] = useState<SeniorityLevel[]>([]);
  const [workplaceTypes, setWorkplaceTypes] = useState<WorkplaceType[]>([]);
  const [maxAgeDaysInput, setMaxAgeDaysInput] = useState<string>('5');

  useEffect(() => {
    if (!candidateProfile) return;
    setTargetTitlesText((candidateProfile.target_titles || []).join(', '));
    setSkillsText((candidateProfile.skills || []).join(', '));
    setKeywordsText((candidateProfile.keywords || []).join(', '));
    setExcludedText((candidateProfile.excluded_keywords || []).join(', '));
    setCitiesText((candidateProfile.preferred_locations || []).join(', '));
    setCountriesText((candidateProfile.preferred_countries || []).join(', '));
    setSeniorityLevels(candidateProfile.seniority_levels || []);
    setWorkplaceTypes(candidateProfile.workplace_types || []);
    setFiltersDirty(false);
  }, [candidateProfile]);

  const persistFiltersIfNeeded = async (force = false): Promise<boolean> => {
    if (!force && !filtersDirty) return true;
    setSavingFilters(true);
    try {
      const payload: Partial<CandidateProfile> = {
        target_titles: parseCsvList(targetTitlesText),
        skills: parseCsvList(skillsText),
        keywords: parseCsvList(keywordsText),
        excluded_keywords: parseCsvList(excludedText),
        preferred_locations: parseCsvList(citiesText),
        preferred_countries: parseCsvList(countriesText).map((c) => c.toUpperCase()),
        seniority_levels: seniorityLevels,
        workplace_types: workplaceTypes,
      };
      if (onSaveCandidateProfile) {
        await onSaveCandidateProfile(payload);
      } else {
        await api.updateCandidateProfile(payload);
      }
      const clampedMaxAge = parseClampedInt(maxAgeDaysInput, 1, 30, config?.max_age_days || 5);
      setMaxAgeDaysInput(String(clampedMaxAge));
      if (config && clampedMaxAge !== config.max_age_days) {
        const updatedCfg = await api.updateTheirStackConfig({ max_age_days: clampedMaxAge });
        setConfig(updatedCfg);
      }
      setFiltersDirty(false);
      if (force) {
        toast.success('Search Filters Saved', 'Your updated preferences will be used for job searches.');
      }
      return true;
    } catch (err) {
      toast.error('Failed to Save Filters', err instanceof Error ? err.message : 'Unknown error');
      return false;
    } finally {
      setSavingFilters(false);
    }
  };

  const loadJobs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listDiscoveredJobs({
        status: statusFilter,
        search,
        limit: 150,
      });
      setJobs(res.jobs);
      setCounts(res.counts);
      setConfig(res.config);
      setMaxAgeDaysInput(String(res.config.max_age_days || 5));
      setFetchCountInput((prev) =>
        prev === '10' && res.config.daily_credit_limit ? String(res.config.daily_credit_limit) : prev,
      );
      onCountsChanged?.(res.counts.new);
    } catch (err) {
      toast.error('Failed to Load Jobs', err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, search, onCountsChanged, toast]);

  useEffect(() => {
    loadJobs();
  }, [loadJobs]);

  const handleSyncBalance = async () => {
    setSyncingBalance(true);
    try {
      const res = await api.syncTheirStackBalance();
      setConfig(res.config);
      toast.success(
        'Credit Balance Updated',
        res.credits_remaining !== null
          ? `${res.credits_remaining} credits remaining (0 credits used).`
          : 'Credit balance synced.',
      );
    } catch (err) {
      toast.error('Balance Check Failed', err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setSyncingBalance(false);
    }
  };

  const handleResetCursor = async () => {
    setResettingCursor(true);
    try {
      const updated = await api.resetTheirStackCursor();
      setConfig(updated);
      setPreview(null);
      toast.success(
        'Freshness Filter Reset',
        'Older unseen jobs can now appear when you widen your filters.',
      );
    } catch (err) {
      toast.error('Reset Failed', err instanceof Error ? err.message : 'Could not reset freshness filter.');
    } finally {
      setResettingCursor(false);
    }
  };

  const handlePreviewCount = async () => {
    const saved = await persistFiltersIfNeeded(false);
    if (!saved) return;
    setPreviewing(true);
    try {
      const res = await api.previewTheirStackCount();
      setPreview(res);
      if (res.matching_count === 0) {
        toast.info(
          'No Matching Jobs Found',
          'Try widening your Search Filters (cities, experience, or skills) or increasing Posted Within (Days).',
        );
      } else {
        toast.success(
          'Matches Ready',
          `${res.matching_count} matching jobs found (no credits used).`,
        );
      }
    } catch (err) {
      toast.error('Check Failed', err instanceof Error ? err.message : 'Could not check matching jobs.');
    } finally {
      setPreviewing(false);
    }
  };

  const handleFetchJobs = async () => {
    const saved = await persistFiltersIfNeeded(false);
    if (!saved) return;
    const requested = parseClampedInt(
      fetchCountInput,
      1,
      config?.daily_credit_limit ?? 200,
      config?.daily_credit_limit ?? 10,
    );
    setFetchCountInput(String(requested));
    setFetching(true);
    try {
      const res = await api.fetchTheirStackJobs(requested);
      setConfig(res.config);
      if (res.skipped) {
        toast.info('Job Search Paused', res.reason || 'Enable TheirStack in Settings to fetch jobs.');
      } else if (res.fetched === 0) {
        toast.info(
          'No New Matches (0 credits used)',
          'Try widening your Search Filters or increasing Posted Within (Days) to see more jobs.',
        );
        setPreview(null);
      } else {
        toast.success(
          'Jobs Fetched',
          `Added ${res.inserted} new job(s) (${res.duplicates_skipped} duplicate(s) skipped, ${res.credits_charged ?? 0} credit(s) used).`,
        );
        setPreview(null);
      }
      await loadJobs();
    } catch (err) {
      toast.error('Fetch Failed', err instanceof Error ? err.message : 'Could not fetch jobs.');
    } finally {
      setFetching(false);
    }
  };

  const handleUpdateStatus = async (job: DiscoveredJob, nextStatus: DiscoveredJobStatus) => {
    setBusyJobId(job.id);
    try {
      await api.updateDiscoveredJobStatus(job.id, nextStatus);
      toast.success(
        nextStatus === 'saved'
          ? 'Job Saved'
          : nextStatus === 'dismissed'
            ? 'Job Dismissed'
            : 'Status Updated',
        `${job.job_title} at ${job.company}`,
      );
      await loadJobs();
    } catch (err) {
      toast.error('Update Failed', err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setBusyJobId(null);
    }
  };

  const handleConvert = async (job: DiscoveredJob) => {
    setBusyJobId(job.id);
    try {
      const res = await api.convertDiscoveredJob(job.id, 'applied');
      toast.success(
        res.already_tracked ? 'Already in Applications' : 'Added to Applications',
        `${job.job_title} at ${job.company} is tracked in your pipeline.`,
      );
      await loadJobs();
      await onApplicationCreated?.();
    } catch (err) {
      toast.error('Conversion Failed', err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setBusyJobId(null);
    }
  };

  const handleDelete = async (job: DiscoveredJob) => {
    setBusyJobId(job.id);
    try {
      await api.deleteDiscoveredJob(job.id);
      toast.success('Job Removed', `${job.job_title} removed from discovered jobs.`);
      await loadJobs();
    } catch (err) {
      toast.error('Delete Failed', err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setBusyJobId(null);
    }
  };

  const isConfigured = Boolean(config?.is_enabled && config?.has_api_key);

  return (
    <div className="space-y-5">
      {/* Header & Quota Bar */}
      <div className="studio-card rounded-2xl border border-[#e5e3dc] dark:border-slate-800 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="p-2.5 rounded-xl bg-[#234aff]/10 text-[#234aff] shrink-0">
              <Compass className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-stone-900 dark:text-slate-100">
                Find Jobs
              </h2>
              <p className="text-xs text-stone-500 dark:text-slate-400 mt-0.5">
                Fresh openings matched to your preferences, with built-in duplicate and credit protection.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="px-3 py-1.5 rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-[#f9f8f6] dark:bg-slate-900 text-xs flex items-center gap-2">
              <span className="text-stone-500 dark:text-slate-400">Credits Remaining:</span>
              <span className="font-mono-tabular font-semibold text-stone-900 dark:text-slate-100">
                {config?.credits_remaining !== null && config?.credits_remaining !== undefined
                  ? config.credits_remaining
                  : 'N/A'}
              </span>
              {config?.has_api_key && (
                <button
                  type="button"
                  onClick={handleSyncBalance}
                  disabled={syncingBalance}
                  title="Sync credit balance (0 credits)"
                  className="text-[#234aff] hover:underline disabled:opacity-50"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${syncingBalance ? 'animate-spin' : ''}`} />
                </button>
              )}
            </div>

            <button
              type="button"
              onClick={() => setShowFilters((prev) => !prev)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl border transition-colors ${
                showFilters || filtersDirty
                  ? 'border-[#234aff] bg-[#234aff]/10 text-[#234aff]'
                  : 'border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-700 dark:text-slate-200 hover:bg-[#f9f8f6] dark:hover:bg-slate-800'
              }`}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              Search Filters{filtersDirty ? ' *' : ''}
            </button>
          </div>
        </div>

        {/* Fetch Controls */}
        {isConfigured && (
          <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-[#e5e3dc] dark:border-slate-800">
            <div className="flex flex-wrap items-center gap-2.5 text-xs text-stone-600 dark:text-slate-400">
              <span className="font-mono-tabular">
                Limit: {config?.daily_credit_limit ?? 10} per search
              </span>
              <span>·</span>
              <span className="font-mono-tabular">
                Last updated: {config?.last_sync_at ? formatLocalDateTime(config.last_sync_at) : 'Never'}
              </span>
              {config?.last_discovered_at && (
                <>
                  <span>·</span>
                  <button
                    type="button"
                    onClick={handleResetCursor}
                    disabled={resettingCursor || fetching}
                    title="Clear the last-checked date so older unseen jobs can appear when you widen your filters"
                    className="text-stone-600 dark:text-slate-400 hover:text-stone-900 dark:hover:text-slate-200 hover:underline underline-offset-2 font-medium disabled:opacity-50"
                  >
                    {resettingCursor ? 'Resetting...' : 'Reset Freshness'}
                  </button>
                </>
              )}
              {preview && (
                <>
                  <span>·</span>
                  <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold font-mono-tabular bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300 border border-emerald-200/70 dark:border-emerald-800/60">
                    {preview.matching_count} matches ready
                  </span>
                </>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handlePreviewCount}
                disabled={previewing || fetching}
                title="Check how many matching jobs are available without using any credits"
                className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-700 dark:text-slate-200 hover:bg-[#f9f8f6] dark:hover:bg-slate-800 disabled:opacity-60"
              >
                <Eye className={`w-3.5 h-3.5 ${previewing ? 'animate-pulse' : ''}`} />
                {previewing ? 'Checking...' : 'Check Matches (Free)'}
              </button>

              <div className="inline-flex items-center rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 overflow-hidden">
                <span className="px-2.5 text-[11px] font-semibold text-stone-500 dark:text-slate-400">
                  Count
                </span>
                <input
                  type="text"
                  inputMode="numeric"
                  value={fetchCountInput}
                  onChange={(e) => setFetchCountInput(e.target.value.replace(/[^\d]/g, ''))}
                  onBlur={() =>
                    setFetchCountInput(
                      String(
                        parseClampedInt(
                          fetchCountInput,
                          1,
                          config?.daily_credit_limit ?? 200,
                          config?.daily_credit_limit ?? 10,
                        ),
                      ),
                    )
                  }
                  aria-label="Number of jobs to fetch"
                  className="w-14 py-1.5 px-2 text-xs font-mono-tabular bg-transparent text-stone-900 dark:text-slate-100 focus:outline-none border-l border-[#e5e3dc] dark:border-slate-700"
                />
              </div>

              <button
                type="button"
                onClick={handleFetchJobs}
                disabled={fetching}
                className="btn-cobalt inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white rounded-xl shadow-xs disabled:opacity-60"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${fetching ? 'animate-spin' : ''}`} />
                {fetching
                  ? 'Fetching...'
                  : `Fetch ${parseClampedInt(fetchCountInput, 1, config?.daily_credit_limit ?? 200, config?.daily_credit_limit ?? 10)} Jobs`}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Toggleable Editable Search Filters */}
      {showFilters && (
        <div className="studio-card rounded-2xl border border-[#e5e3dc] dark:border-slate-800 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#e5e3dc] dark:border-slate-800">
            <div>
              <h3 className="text-sm font-semibold text-stone-900 dark:text-slate-100">
                Search Filters
              </h3>
              <p className="text-xs text-stone-500 dark:text-slate-400 mt-0.5">
                Adjust what roles and skills to look for. Changes save automatically when you check or fetch.
              </p>
            </div>
            <button
              type="button"
              onClick={() => persistFiltersIfNeeded(true)}
              disabled={savingFilters || !filtersDirty}
              className="btn-cobalt inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-white rounded-xl disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {savingFilters ? 'Saving...' : 'Save Filters'}
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            <div>
              <label className="block text-[11px] font-semibold text-stone-700 dark:text-slate-300 mb-1">
                Target Roles
              </label>
              <input
                type="text"
                value={targetTitlesText}
                onChange={(e) => {
                  setTargetTitlesText(e.target.value);
                  setFiltersDirty(true);
                }}
                placeholder="Backend Engineer, Python Developer"
                className="w-full px-3 py-1.5 text-xs rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-stone-700 dark:text-slate-300 mb-1">
                Words to Skip
              </label>
              <input
                type="text"
                value={excludedText}
                onChange={(e) => {
                  setExcludedText(e.target.value);
                  setFiltersDirty(true);
                }}
                placeholder="Intern, Unpaid, PHP"
                className="w-full px-3 py-1.5 text-xs rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-stone-700 dark:text-slate-300 mb-1">
                Skills &amp; Tech Stack
              </label>
              <input
                type="text"
                value={skillsText}
                onChange={(e) => {
                  setSkillsText(e.target.value);
                  setFiltersDirty(true);
                }}
                placeholder="Python, FastAPI, PostgreSQL"
                className="w-full px-3 py-1.5 text-xs rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-stone-700 dark:text-slate-300 mb-1">
                Extra Keywords
              </label>
              <input
                type="text"
                value={keywordsText}
                onChange={(e) => {
                  setKeywordsText(e.target.value);
                  setFiltersDirty(true);
                }}
                placeholder="Microservices, Distributed Systems"
                className="w-full px-3 py-1.5 text-xs rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-stone-700 dark:text-slate-300 mb-1">
                Cities / Locations
              </label>
              <input
                type="text"
                value={citiesText}
                onChange={(e) => {
                  setCitiesText(e.target.value);
                  setFiltersDirty(true);
                }}
                placeholder="Bengaluru, Hyderabad, San Francisco"
                className="w-full px-3 py-1.5 text-xs rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-stone-700 dark:text-slate-300 mb-1">
                Countries (e.g. IN, US)
              </label>
              <input
                type="text"
                value={countriesText}
                onChange={(e) => {
                  setCountriesText(e.target.value);
                  setFiltersDirty(true);
                }}
                placeholder="IN, US, GB"
                className="w-full px-3 py-1.5 text-xs font-mono-tabular uppercase rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-stone-700 dark:text-slate-300 mb-1">
                Posted Within (Days)
              </label>
              <input
                type="text"
                inputMode="numeric"
                value={maxAgeDaysInput}
                onChange={(e) => {
                  setMaxAgeDaysInput(e.target.value.replace(/[^\d]/g, ''));
                  setFiltersDirty(true);
                }}
                onBlur={() =>
                  setMaxAgeDaysInput(
                    String(parseClampedInt(maxAgeDaysInput, 1, 30, config?.max_age_days || 5)),
                  )
                }
                className="w-full px-3 py-1.5 text-xs font-mono-tabular rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5 pt-1">
            <div>
              <div className="text-[11px] font-semibold text-stone-700 dark:text-slate-300 mb-1.5">
                Experience Level
              </div>
              <div className="flex flex-wrap gap-1.5">
                {SENIORITY_OPTIONS.map((opt) => {
                  const active = seniorityLevels.includes(opt.value);
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => {
                        setSeniorityLevels((prev) =>
                          prev.includes(opt.value)
                            ? prev.filter((item) => item !== opt.value)
                            : [...prev, opt.value],
                        );
                        setFiltersDirty(true);
                      }}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition-colors ${
                        active
                          ? 'bg-[#234aff] text-white border-[#234aff]'
                          : 'bg-[#f9f8f6] dark:bg-slate-800 text-stone-700 dark:text-slate-300 border-[#e5e3dc] dark:border-slate-700'
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <div className="text-[11px] font-semibold text-stone-700 dark:text-slate-300 mb-1.5">
                Workplace Type (workplace_types_or)
              </div>
              <div className="flex flex-wrap gap-1.5">
                {WORKPLACE_OPTIONS.map((opt) => {
                  const active = workplaceTypes.includes(opt.value);
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => {
                        setWorkplaceTypes((prev) =>
                          prev.includes(opt.value)
                            ? prev.filter((item) => item !== opt.value)
                            : [...prev, opt.value],
                        );
                        setFiltersDirty(true);
                      }}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition-colors ${
                        active
                          ? 'bg-[#234aff] text-white border-[#234aff]'
                          : 'bg-[#f9f8f6] dark:bg-slate-800 text-stone-700 dark:text-slate-300 border-[#e5e3dc] dark:border-slate-700'
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Setup Callout when disabled or missing API key */}
      {!isConfigured && (
        <div className="studio-card rounded-2xl border border-[#e5e3dc] dark:border-slate-800 p-6 flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <h3 className="text-sm font-semibold text-stone-900 dark:text-slate-100">
              TheirStack Jobs is not enabled yet
            </h3>
            <p className="text-xs text-stone-500 dark:text-slate-400">
              Add your encrypted TheirStack API key and enable the integration in Settings -&gt; TheirStack Jobs.
            </p>
          </div>
          {onOpenSettings && (
            <button
              type="button"
              onClick={onOpenSettings}
              className="btn-cobalt inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white rounded-xl shadow-xs"
            >
              Configure in Settings
            </button>
          )}
        </div>
      )}

      {/* Filter Tabs + Search */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {STATUS_TABS.map((tab) => {
            const active = statusFilter === tab.key;
            const count = counts[tab.key] ?? 0;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setStatusFilter(tab.key)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl transition-all ${
                  active
                    ? 'bg-[#234aff] text-white shadow-xs'
                    : 'bg-white dark:bg-slate-900 border border-[#e5e3dc] dark:border-slate-800 text-stone-600 dark:text-slate-300 hover:bg-[#f9f8f6] dark:hover:bg-slate-800'
                }`}
              >
                <span>{tab.label}</span>
                <span
                  className={`font-mono-tabular text-[11px] px-1.5 py-0.2 rounded-full ${
                    active ? 'bg-white/20 text-white' : 'bg-[#f4f2ec] dark:bg-slate-800 text-stone-500 dark:text-slate-400'
                  }`}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="w-3.5 h-3.5 text-stone-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter title, company, tech..."
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-xl border border-[#e5e3dc] dark:border-slate-800 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-[#234aff]/30"
          />
        </div>
      </div>

      {/* Discovered Jobs Feed */}
      {loading ? (
        <div className="studio-card rounded-2xl border border-[#e5e3dc] dark:border-slate-800 p-8 text-center text-xs text-stone-500 dark:text-slate-400">
          Loading discovered jobs...
        </div>
      ) : jobs.length === 0 ? (
        <div className="studio-card rounded-2xl border border-[#e5e3dc] dark:border-slate-800 p-10 text-center space-y-2">
          <Briefcase className="w-7 h-7 text-stone-400 mx-auto" />
          <div className="text-sm font-semibold text-stone-800 dark:text-slate-200">
            No {statusFilter === 'all' ? '' : statusFilter} jobs yet
          </div>
          <p className="text-xs text-stone-500 dark:text-slate-400 max-w-md mx-auto">
            {isConfigured
              ? 'Use "Check Matches (Free)" to see how many openings match. If you see 0 matches, widen your Search Filters or increase Posted Within (Days).'
              : 'Turn on TheirStack in Settings to start finding matching jobs.'}
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {jobs.map((job) => {
            const busy = busyJobId === job.id;
            const link = job.job_url || job.source_url;
            return (
              <div
                key={job.id}
                className="studio-card rounded-2xl border border-[#e5e3dc] dark:border-slate-800 p-4 flex flex-col md:flex-row md:items-center justify-between gap-4"
              >
                <div className="space-y-2 min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-stone-900 dark:text-slate-100 truncate">
                      {job.job_title}
                    </h3>
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-mono-tabular font-semibold bg-[#234aff]/10 text-[#234aff]">
                      {job.relevance_score}% match
                    </span>
                    {job.workplace_type && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-[#f4f2ec] dark:bg-slate-800 text-stone-700 dark:text-slate-300 capitalize">
                        {job.workplace_type.replace('_', '-')}
                      </span>
                    )}
                    {job.seniority && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-[#f4f2ec] dark:bg-slate-800 text-stone-700 dark:text-slate-300 capitalize">
                        {job.seniority.replace('_', ' ')}
                      </span>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-stone-600 dark:text-slate-400">
                    <span className="font-semibold text-stone-800 dark:text-slate-200">{job.company}</span>
                    {(job.short_location || job.location) && (
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="w-3 h-3" />
                        {job.short_location || job.location}
                      </span>
                    )}
                    {job.date_posted && (
                      <span className="font-mono-tabular">Posted {job.date_posted}</span>
                    )}
                  </div>

                  {job.relevance_reason && (
                    <p className="text-[11px] text-stone-500 dark:text-slate-400">{job.relevance_reason}</p>
                  )}

                  {job.technologies.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-0.5">
                      {job.technologies.slice(0, 8).map((tech) => (
                        <span
                          key={tech}
                          className="px-2 py-0.5 rounded-md text-[11px] font-mono-tabular bg-[#f9f8f6] dark:bg-slate-800/80 border border-[#e5e3dc] dark:border-slate-700 text-stone-700 dark:text-slate-300"
                        >
                          {tech}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  {link && (
                    <a
                      href={link}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl border border-[#e5e3dc] dark:border-slate-700 text-stone-700 dark:text-slate-200 hover:bg-[#f9f8f6] dark:hover:bg-slate-800"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                      Open
                    </a>
                  )}

                  {job.status !== 'saved' && job.status !== 'applied' && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleUpdateStatus(job, 'saved')}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl border border-[#e5e3dc] dark:border-slate-700 text-stone-700 dark:text-slate-200 hover:bg-[#f9f8f6] dark:hover:bg-slate-800 disabled:opacity-50"
                    >
                      <Bookmark className="w-3.5 h-3.5" />
                      Save
                    </button>
                  )}

                  {job.status !== 'applied' ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleConvert(job)}
                      className="btn-cobalt inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white rounded-xl disabled:opacity-50"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Track in Applications
                    </button>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Tracked
                    </span>
                  )}

                  {job.status !== 'dismissed' && job.status !== 'applied' && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleUpdateStatus(job, 'dismissed')}
                      title="Dismiss job"
                      className="p-1.5 rounded-xl border border-[#e5e3dc] dark:border-slate-700 text-stone-500 hover:text-stone-800 dark:hover:text-slate-200 disabled:opacity-50"
                    >
                      <EyeOff className="w-3.5 h-3.5" />
                    </button>
                  )}

                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleDelete(job)}
                    title="Delete job"
                    className="p-1.5 rounded-xl border border-[#e5e3dc] dark:border-slate-700 text-stone-400 hover:text-rose-600 dark:hover:text-rose-400 disabled:opacity-50"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
