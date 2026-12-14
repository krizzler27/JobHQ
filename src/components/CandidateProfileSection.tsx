import React from 'react';
import { Save } from 'lucide-react';
import type {
  CandidateProfile,
  ResumeExtractResult,
  SeniorityLevel,
  WorkplaceType,
} from '../types';
import { ResumeImportPanel } from './ResumeImportPanel';

export const SENIORITY_OPTIONS: { id: SeniorityLevel; label: string }[] = [
  { id: 'intern', label: 'Intern' },
  { id: 'junior', label: 'Junior' },
  { id: 'mid_level', label: 'Mid-Level' },
  { id: 'senior', label: 'Senior' },
  { id: 'staff', label: 'Staff' },
  { id: 'lead', label: 'Lead' },
  { id: 'manager', label: 'Manager' },
  { id: 'executive', label: 'Executive' },
];

export const WORKPLACE_OPTIONS: { id: WorkplaceType; label: string }[] = [
  { id: 'remote', label: 'Remote' },
  { id: 'hybrid', label: 'Hybrid' },
  { id: 'on_site', label: 'On-site' },
];

const COUNTRY_PRESETS = ['IN', 'US', 'GB', 'CA', 'DE', 'SG', 'AU'];

const parseCsvList = (raw: string): string[] =>
  raw
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);

export const mergeUniqueStrings = (existing: string[], incoming: string[]): string[] => {
  const seen = new Set(existing.map((x) => x.toLowerCase()));
  const out = [...existing];
  for (const item of incoming) {
    const clean = item.trim();
    if (clean && !seen.has(clean.toLowerCase())) {
      seen.add(clean.toLowerCase());
      out.push(clean);
    }
  }
  return out;
};

interface CandidateProfileSectionProps {
  targetTitles: string;
  onChangeTargetTitles: (val: string) => void;
  skills: string;
  onChangeSkills: (val: string) => void;
  keywords: string;
  onChangeKeywords: (val: string) => void;
  excluded: string;
  onChangeExcluded: (val: string) => void;
  locations: string;
  onChangeLocations: (val: string) => void;
  countries: string;
  onChangeCountries: (val: string) => void;
  seniorityLevels: SeniorityLevel[];
  onChangeSeniorityLevels: (val: SeniorityLevel[]) => void;
  workplaceTypes: WorkplaceType[];
  onChangeWorkplaceTypes: (val: WorkplaceType[]) => void;
  yearsExperience: string;
  onChangeYearsExperience: (val: string) => void;
  resumeSummary: string;
  onChangeResumeSummary: (val: string) => void;
  resumeFilename: string;
  onChangeResumeFilename: (val: string) => void;
  resumeExtractedAt: string;
  onChangeResumeExtractedAt: (val: string) => void;
  ghostThresholdDays: string;
  onChangeGhostThresholdDays: (val: string) => void;
  candidateProfile: CandidateProfile | null;
  saving: boolean;
  onSubmit: (e: React.FormEvent) => Promise<void>;
}

export const CandidateProfileSection: React.FC<CandidateProfileSectionProps> = ({
  targetTitles,
  onChangeTargetTitles,
  skills,
  onChangeSkills,
  keywords,
  onChangeKeywords,
  excluded,
  onChangeExcluded,
  locations,
  onChangeLocations,
  countries,
  onChangeCountries,
  seniorityLevels,
  onChangeSeniorityLevels,
  workplaceTypes,
  onChangeWorkplaceTypes,
  yearsExperience,
  onChangeYearsExperience,
  resumeSummary,
  onChangeResumeSummary,
  resumeFilename,
  onChangeResumeFilename,
  resumeExtractedAt,
  onChangeResumeExtractedAt,
  ghostThresholdDays,
  onChangeGhostThresholdDays,
  candidateProfile,
  saving,
  onSubmit,
}) => {
  const aiAvailable = Boolean(candidateProfile?.ai_available);

  const applyDraft = (extractDraft: ResumeExtractResult, mode: 'merge' | 'replace') => {
    const d = extractDraft.draft;
    if (mode === 'replace') {
      onChangeTargetTitles(d.target_titles.join(', '));
      onChangeSkills(d.skills.join(', '));
      onChangeKeywords(d.keywords.join(', '));
      onChangeLocations(d.preferred_locations.join(', '));
      onChangeCountries(d.preferred_countries.join(', '));
      onChangeSeniorityLevels(d.seniority_levels);
      onChangeWorkplaceTypes(d.workplace_types);
      onChangeYearsExperience(d.years_experience !== null ? String(d.years_experience) : '');
      onChangeResumeSummary(d.resume_summary || '');
    } else {
      onChangeTargetTitles(mergeUniqueStrings(parseCsvList(targetTitles), d.target_titles).join(', '));
      onChangeSkills(mergeUniqueStrings(parseCsvList(skills), d.skills).join(', '));
      onChangeKeywords(mergeUniqueStrings(parseCsvList(keywords), d.keywords).join(', '));
      onChangeLocations(mergeUniqueStrings(parseCsvList(locations), d.preferred_locations).join(', '));
      onChangeCountries(
        mergeUniqueStrings(
          parseCsvList(countries).map((c) => c.toUpperCase()),
          d.preferred_countries,
        ).join(', '),
      );
      onChangeSeniorityLevels(
        Array.from(new Set([...seniorityLevels, ...d.seniority_levels])) as SeniorityLevel[],
      );
      onChangeWorkplaceTypes(
        Array.from(new Set([...workplaceTypes, ...d.workplace_types])) as WorkplaceType[],
      );
      if (!yearsExperience.trim() && d.years_experience !== null) {
        onChangeYearsExperience(String(d.years_experience));
      }
      if (!resumeSummary.trim() && d.resume_summary) {
        onChangeResumeSummary(d.resume_summary);
      }
    }
    onChangeResumeFilename(extractDraft.filename);
    onChangeResumeExtractedAt(extractDraft.extracted_at);
  };

  const toggleSeniority = (lvl: SeniorityLevel) => {
    if (seniorityLevels.includes(lvl)) {
      onChangeSeniorityLevels(seniorityLevels.filter((x) => x !== lvl));
    } else {
      onChangeSeniorityLevels([...seniorityLevels, lvl]);
    }
  };

  const toggleWorkplace = (wt: WorkplaceType) => {
    if (workplaceTypes.includes(wt)) {
      onChangeWorkplaceTypes(workplaceTypes.filter((x) => x !== wt));
    } else {
      onChangeWorkplaceTypes([...workplaceTypes, wt]);
    }
  };

  const toggleCountryPreset = (code: string) => {
    const current = parseCsvList(countries).map((c) => c.toUpperCase());
    if (current.includes(code)) {
      onChangeCountries(current.filter((c) => c !== code).join(', '));
    } else {
      onChangeCountries([...current, code].join(', '));
    }
  };

  const activeCountryCodes = new Set(parseCsvList(countries).map((c) => c.toUpperCase()));

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <ResumeImportPanel
        aiAvailable={aiAvailable}
        resumeFilename={resumeFilename}
        resumeExtractedAt={resumeExtractedAt}
        onApplyDraft={applyDraft}
      />

      {/* Candidate Matching Profile Card */}
      <div className="studio-card rounded-2xl border border-[#e5e3dc] dark:border-slate-800 p-6 space-y-5">
        <div>
          <h2 className="text-sm font-bold tracking-tight text-stone-900 dark:text-slate-100 font-display">
            Candidate Matching Profile & Preferences
          </h2>
          <p className="text-xs text-stone-500 dark:text-slate-400 mt-0.5">
            Structured criteria used to score alerts and match relevant external job postings without wasting API quotas.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-stone-700 dark:text-slate-300 mb-1">
              Target Job Titles (comma separated)
            </label>
            <input
              type="text"
              value={targetTitles}
              onChange={(e) => onChangeTargetTitles(e.target.value)}
              placeholder="Backend Engineer, Python Developer, API Developer"
              className="w-full rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-[#182030] text-stone-800 dark:text-slate-200 px-3.5 py-2 text-xs focus:border-[#234aff] focus:ring-1 focus:ring-[#234aff] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-stone-700 dark:text-slate-300 mb-1">
              Skills & Tech Stack (comma separated)
            </label>
            <input
              type="text"
              value={skills}
              onChange={(e) => onChangeSkills(e.target.value)}
              placeholder="Python, FastAPI, PostgreSQL, Docker, React"
              className="w-full rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-[#182030] text-stone-800 dark:text-slate-200 px-3.5 py-2 text-xs focus:border-[#234aff] focus:ring-1 focus:ring-[#234aff] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-stone-700 dark:text-slate-300 mb-1">
              Extra Keywords (description & alert matching)
            </label>
            <input
              type="text"
              value={keywords}
              onChange={(e) => onChangeKeywords(e.target.value)}
              placeholder="REST API, Microservices, Distributed Systems"
              className="w-full rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-[#182030] text-stone-800 dark:text-slate-200 px-3.5 py-2 text-xs focus:border-[#234aff] focus:ring-1 focus:ring-[#234aff] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-stone-700 dark:text-slate-300 mb-1">
              Words to Skip / Exclude
            </label>
            <input
              type="text"
              value={excluded}
              onChange={(e) => onChangeExcluded(e.target.value)}
              placeholder="Intern, Unpaid, Staff, Principal, Manager"
              className="w-full rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-[#182030] text-stone-800 dark:text-slate-200 px-3.5 py-2 text-xs focus:border-[#234aff] focus:ring-1 focus:ring-[#234aff] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-stone-700 dark:text-slate-300 mb-1">
              Preferred Cities / Regions
            </label>
            <input
              type="text"
              value={locations}
              onChange={(e) => onChangeLocations(e.target.value)}
              placeholder="Bengaluru, Hyderabad, Remote, New York"
              className="w-full rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-[#182030] text-stone-800 dark:text-slate-200 px-3.5 py-2 text-xs focus:border-[#234aff] focus:ring-1 focus:ring-[#234aff] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-stone-700 dark:text-slate-300 mb-1">
              Preferred Country Codes (ISO-2, e.g. IN, US)
            </label>
            <input
              type="text"
              value={countries}
              onChange={(e) => onChangeCountries(e.target.value)}
              placeholder="IN, US, GB"
              className="w-full font-mono-tabular rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-[#182030] text-stone-800 dark:text-slate-200 px-3.5 py-2 text-xs focus:border-[#234aff] focus:ring-1 focus:ring-[#234aff] focus:outline-none"
            />
            <div className="flex flex-wrap gap-1.5 mt-1.5">
              {COUNTRY_PRESETS.map((code) => {
                const active = activeCountryCodes.has(code);
                return (
                  <button
                    key={code}
                    type="button"
                    onClick={() => toggleCountryPreset(code)}
                    className={`px-2 py-0.5 text-[11px] font-mono-tabular rounded-md border transition-colors ${
                      active
                        ? 'bg-[#234aff] border-[#234aff] text-white font-semibold'
                        : 'bg-white dark:bg-[#182030] border-[#e5e3dc] dark:border-slate-700 text-stone-600 dark:text-slate-300 hover:bg-stone-50 dark:hover:bg-slate-800'
                    }`}
                  >
                    {code}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Seniority & Workplace Pills */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-1">
          <div>
            <div className="text-xs font-medium text-stone-700 dark:text-slate-300 mb-1.5">
              Target Seniority Levels
            </div>
            <div className="flex flex-wrap gap-1.5">
              {SENIORITY_OPTIONS.map((opt) => {
                const active = seniorityLevels.includes(opt.id);
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => toggleSeniority(opt.id)}
                    className={`px-2.5 py-1 text-xs rounded-lg border transition-all ${
                      active
                        ? 'bg-[#234aff] border-[#234aff] text-white font-semibold shadow-2xs'
                        : 'bg-white dark:bg-[#182030] border-[#e5e3dc] dark:border-slate-700 text-stone-700 dark:text-slate-300 hover:bg-stone-50 dark:hover:bg-slate-800'
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <div className="text-xs font-medium text-stone-700 dark:text-slate-300 mb-1.5">
              Workplace Type
            </div>
            <div className="flex flex-wrap gap-1.5">
              {WORKPLACE_OPTIONS.map((opt) => {
                const active = workplaceTypes.includes(opt.id);
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => toggleWorkplace(opt.id)}
                    className={`px-2.5 py-1 text-xs rounded-lg border transition-all ${
                      active
                        ? 'bg-[#234aff] border-[#234aff] text-white font-semibold shadow-2xs'
                        : 'bg-white dark:bg-[#182030] border-[#e5e3dc] dark:border-slate-700 text-stone-700 dark:text-slate-300 hover:bg-stone-50 dark:hover:bg-slate-800'
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1">
          <div>
            <label className="block text-xs font-medium text-stone-700 dark:text-slate-300 mb-1">
              Years of Experience
            </label>
            <input
              type="number"
              min={0}
              max={60}
              step={1}
              value={yearsExperience}
              onChange={(e) => onChangeYearsExperience(e.target.value)}
              placeholder="e.g. 4"
              className="w-full font-mono-tabular rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-[#182030] text-stone-800 dark:text-slate-200 px-3.5 py-2 text-xs focus:border-[#234aff] focus:ring-1 focus:ring-[#234aff] focus:outline-none"
            />
          </div>

          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-stone-700 dark:text-slate-300 mb-1">
              Ghost / Stale Threshold (days)
            </label>
            <div className="flex items-center gap-2">
              <input
                type="number"
                min={1}
                max={365}
                step={1}
                value={ghostThresholdDays}
                onChange={(e) => onChangeGhostThresholdDays(e.target.value)}
                className="w-28 font-mono-tabular rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-[#182030] text-stone-800 dark:text-slate-200 px-3.5 py-2 text-xs focus:border-[#234aff] focus:ring-1 focus:ring-[#234aff] focus:outline-none"
              />
              <span className="text-xs text-stone-500 dark:text-slate-400">
                days without reply before marking stale / ghosted
              </span>
            </div>
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-stone-700 dark:text-slate-300 mb-1">
            Candidate Summary (optional)
          </label>
          <textarea
            rows={2}
            value={resumeSummary}
            onChange={(e) => onChangeResumeSummary(e.target.value)}
            placeholder="Brief summary of your core backend/full-stack experience and preferred domain..."
            className="w-full rounded-xl border border-[#e5e3dc] dark:border-slate-700 bg-white dark:bg-[#182030] text-stone-800 dark:text-slate-200 px-3.5 py-2 text-xs focus:border-[#234aff] focus:ring-1 focus:ring-[#234aff] focus:outline-none"
          />
        </div>

        <div className="pt-4 border-t border-[#e5e3dc] dark:border-slate-800 flex items-center justify-end">
          <button
            type="submit"
            disabled={saving}
            className="btn-cobalt inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white rounded-xl shadow-xs disabled:opacity-60 transition-all"
          >
            <Save className="w-3.5 h-3.5" />
            {saving ? 'Saving...' : 'Save Preferences'}
          </button>
        </div>
      </div>
    </form>
  );
};
