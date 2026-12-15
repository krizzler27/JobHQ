import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  FileText,
  RefreshCw,
  Sparkles,
  Upload,
  X,
} from 'lucide-react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';
import type { ResumeExtractJobStatus, ResumeExtractResult } from '../types';

interface ResumeImportPanelProps {
  aiAvailable: boolean;
  resumeFilename: string;
  resumeExtractedAt: string;
  compact?: boolean;
  onApplyDraft: (result: ResumeExtractResult, mode: 'merge' | 'replace') => void;
}

export const ResumeImportPanel: React.FC<ResumeImportPanelProps> = ({
  aiAvailable,
  resumeFilename,
  resumeExtractedAt,
  compact = false,
  onApplyDraft,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [useAi, setUseAi] = useState<boolean>(aiAvailable);
  const [aiTouched, setAiTouched] = useState(false);
  const [extractJob, setExtractJob] = useState<ResumeExtractJobStatus | null>(null);
  const [extractError, setExtractError] = useState('');
  const [extractDraft, setExtractDraft] = useState<ResumeExtractResult | null>(null);
  const [draftAppliedNotice, setDraftAppliedNotice] = useState('');
  const lastHandledFinishRef = useRef<string>('');
  const { toast } = useToast();

  const extracting = extractJob?.status === 'running';

  useEffect(() => {
    if (!aiTouched) {
      setUseAi(aiAvailable);
    }
  }, [aiAvailable, aiTouched]);

  useEffect(() => {
    let active = true;
    api
      .getResumeExtractStatus()
      .then((status) => {
        if (!active) return;
        if (status.status === 'running') {
          setExtractJob(status);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (extractJob?.status !== 'running') return;
    let active = true;
    const timer = window.setInterval(() => {
      api
        .getResumeExtractStatus()
        .then((next) => {
          if (!active) return;
          setExtractJob(next);
          if (next.status === 'completed' && next.result) {
            const stamp = next.finished_at || next.result.extracted_at;
            if (lastHandledFinishRef.current !== stamp) {
              lastHandledFinishRef.current = stamp;
              setExtractDraft(next.result);
              toast.success(
                'Resume parsed',
                `Extracted profile draft from ${next.result.filename} (${next.result.ai_used ? 'Local AI + rules' : 'built-in parser'}).`,
              );
            }
          } else if (next.status === 'error') {
            const stamp = next.finished_at || next.error;
            if (lastHandledFinishRef.current !== stamp) {
              lastHandledFinishRef.current = stamp;
              const msg = next.error || 'Failed to extract resume.';
              setExtractError(msg);
              toast.error('Resume extraction failed', msg);
            }
          }
        })
        .catch((err) => {
          if (!active) return;
          const msg = err instanceof Error ? err.message : 'Lost connection while extracting resume.';
          setExtractError(msg);
          setExtractJob(null);
          toast.error('Resume extraction failed', msg);
        });
    }, 400);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [extractJob?.status, toast]);

  const handleFileSelected = async (file: File | undefined | null) => {
    if (!file) return;
    setExtractError('');
    setDraftAppliedNotice('');
    setExtractDraft(null);
    lastHandledFinishRef.current = '';
    try {
      const started = await api.extractResume(file, useAi);
      setExtractJob(started);
      if (started.status === 'completed' && started.result) {
        setExtractDraft(started.result);
        toast.success(
          'Resume parsed',
          `Extracted profile draft from ${started.result.filename} (${started.result.ai_used ? 'Local AI + rules' : 'built-in parser'}).`,
        );
      } else if (started.status === 'error') {
        const msg = started.error || 'Failed to extract resume.';
        setExtractError(msg);
        toast.error('Resume extraction failed', msg);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to start resume extraction.';
      setExtractError(msg);
      toast.error('Resume extraction failed', msg);
    } finally {
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  const handleApply = (mode: 'merge' | 'replace') => {
    if (!extractDraft) return;
    onApplyDraft(extractDraft, mode);
    setExtractDraft(null);
    setDraftAppliedNotice(
      `Applied (${mode === 'merge' ? 'merged' : 'replaced'}) - save to keep these fields.`,
    );
    toast.info('Draft applied to form', 'Review the fields below and save your preferences.');
  };

  return (
    <div
      className={`studio-card rounded-2xl border border-[#e5e3dc] dark:border-slate-800 ${
        compact ? 'p-4 space-y-3' : 'p-6 space-y-4'
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="p-2 rounded-xl bg-[#eeece6] dark:bg-slate-800 text-[#234aff] shrink-0">
            <FileText className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold tracking-tight text-stone-900 dark:text-slate-100 font-display">
              Import Resume to Pre-Fill Profile
            </h2>
            <p className="text-xs text-stone-500 dark:text-slate-400 mt-0.5">
              Upload <span className="font-mono-tabular">.pdf</span>,{' '}
              <span className="font-mono-tabular">.docx</span>, or{' '}
              <span className="font-mono-tabular">.txt</span> to auto-fill titles, skills,
              experience, and location.
            </p>
            {resumeFilename && (
              <p className="text-[11px] text-stone-500 dark:text-slate-400 mt-1 font-mono-tabular">
                Last imported:{' '}
                <span className="font-semibold text-stone-700 dark:text-slate-300">
                  {resumeFilename}
                </span>
                {resumeExtractedAt
                  ? ` · ${new Date(resumeExtractedAt).toLocaleDateString()}`
                  : ''}
              </p>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.txt,.md"
            className="hidden"
            onChange={(e) => handleFileSelected(e.target.files?.[0])}
          />
          <button
            type="button"
            disabled={extracting}
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold text-stone-800 dark:text-slate-200 bg-white dark:bg-[#182030] border border-[#e5e3dc] dark:border-slate-700 hover:bg-stone-50 dark:hover:bg-slate-800 rounded-xl shadow-2xs disabled:opacity-60 transition-colors"
          >
            <Upload className="w-3.5 h-3.5 text-[#234aff]" />
            {extracting ? 'Extracting...' : 'Upload Resume'}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#e5e3dc] dark:border-slate-800">
        <label className="inline-flex items-center gap-2 text-xs text-stone-700 dark:text-slate-300 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={useAi}
            onChange={(e) => {
              setAiTouched(true);
              setUseAi(e.target.checked);
            }}
            className="rounded border-[#e5e3dc] dark:border-slate-600 bg-white dark:bg-slate-800 text-[#234aff] focus:ring-[#234aff]"
          />
          <Sparkles className="w-3.5 h-3.5 text-[#234aff]" />
          <span className="font-medium">Enhance extraction with Local AI</span>
        </label>
        <span className="text-[11px] text-stone-500 dark:text-slate-400">
          {aiAvailable
            ? 'Local AI model ready (improves role titles, skills, and summary).'
            : 'Optional: configure a local model in Scan Filters & AI.'}
        </span>
      </div>

      {extracting && extractJob && (
        <div className="rounded-xl border border-[#e5e3dc] dark:border-slate-800 bg-[#f9f8f6] dark:bg-[#0e1420]/70 p-3.5 space-y-2.5 border-l-4 border-l-[#234aff]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <RefreshCw className="w-3.5 h-3.5 text-[#234aff] animate-spin shrink-0" />
              <span className="text-xs font-semibold text-stone-900 dark:text-slate-100 truncate">
                {extractJob.message || 'Processing resume...'}
              </span>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <span className="text-[11px] text-stone-500 dark:text-slate-400 font-mono-tabular">
                {extractJob.use_ai ? 'Local AI + Rules' : 'Built-in Parser'}
              </span>
              <span className="text-[11px] font-mono-tabular font-bold text-[#234aff] bg-[#234aff]/10 px-2 py-0.5 rounded-md">
                {Math.max(5, Math.min(100, extractJob.percent))}%
              </span>
              <button
                type="button"
                disabled={extractJob.phase === 'cancelling'}
                onClick={() => {
                  api
                    .cancelResumeExtract()
                    .then((next) => setExtractJob(next))
                    .catch(() => {});
                }}
                className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold text-stone-700 dark:text-slate-300 bg-white dark:bg-[#182030] border border-[#e5e3dc] dark:border-slate-700 hover:bg-stone-100 dark:hover:bg-slate-800 rounded-md disabled:opacity-50"
              >
                <X className="w-3 h-3" />
                {extractJob.phase === 'cancelling' ? 'Stopping...' : 'Stop AI'}
              </button>
            </div>
          </div>
          <div className="h-2 w-full rounded-full bg-[#eeece6] dark:bg-slate-800 overflow-hidden">
            <div
              className="h-full bg-[#234aff] rounded-full transition-all duration-300"
              style={{ width: `${Math.max(5, Math.min(100, extractJob.percent))}%` }}
            />
          </div>
        </div>
      )}

      {extractError && (
        <div className="flex items-center gap-2 text-xs font-medium text-rose-700 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900/60 rounded-xl px-3.5 py-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{extractError}</span>
        </div>
      )}

      {draftAppliedNotice && (
        <div className="flex items-center gap-2 text-xs font-medium text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-900/60 rounded-xl px-3.5 py-2">
          <Check className="w-4 h-4 shrink-0" />
          <span>{draftAppliedNotice}</span>
        </div>
      )}

      {extractDraft && (
        <div className="rounded-xl border border-[#234aff]/30 bg-[#f6f8ff] dark:bg-[#11192e] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-bold text-stone-900 dark:text-slate-100">
                Review Extracted Draft · {extractDraft.filename}
              </div>
              <div className="text-[11px] text-stone-500 dark:text-slate-400 font-mono-tabular">
                Parser: {extractDraft.ai_used ? 'Local AI + Rules' : 'Built-in Rules'} ·{' '}
                {extractDraft.char_count.toLocaleString()} chars read
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => handleApply('merge')}
                className="btn-cobalt inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold text-white rounded-lg"
              >
                <Check className="w-3.5 h-3.5" />
                Merge with Current
              </button>
              <button
                type="button"
                onClick={() => handleApply('replace')}
                className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold text-stone-700 dark:text-slate-200 bg-white dark:bg-[#182030] border border-[#e5e3dc] dark:border-slate-700 hover:bg-stone-50 dark:hover:bg-slate-800 rounded-lg"
              >
                Replace Fields
              </button>
              <button
                type="button"
                onClick={() => setExtractDraft(null)}
                aria-label="Discard extracted draft"
                className="p-1.5 text-stone-400 hover:text-stone-700 dark:hover:text-slate-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {extractDraft.warnings.length > 0 && (
            <div className="text-[11px] text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/50 rounded-lg px-3 py-1.5">
              {extractDraft.warnings.join(' ')}
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs text-stone-700 dark:text-slate-300">
            <div>
              <span className="font-semibold text-stone-900 dark:text-slate-100">Titles: </span>
              {extractDraft.draft.target_titles.join(', ') || 'None detected'}
            </div>
            <div>
              <span className="font-semibold text-stone-900 dark:text-slate-100">Experience: </span>
              {extractDraft.draft.years_experience !== null
                ? `${extractDraft.draft.years_experience} yrs`
                : 'Not specified'}
              {extractDraft.draft.seniority_levels.length > 0
                ? ` (${extractDraft.draft.seniority_levels.join(', ')})`
                : ''}
            </div>
            <div className="md:col-span-2">
              <span className="font-semibold text-stone-900 dark:text-slate-100">Skills: </span>
              {extractDraft.draft.skills.join(', ') || 'None detected'}
            </div>
            <div>
              <span className="font-semibold text-stone-900 dark:text-slate-100">Locations: </span>
              {extractDraft.draft.preferred_locations.join(', ') || 'None detected'}
            </div>
            <div>
              <span className="font-semibold text-stone-900 dark:text-slate-100">Countries: </span>
              {extractDraft.draft.preferred_countries.join(', ') || 'None detected'}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
