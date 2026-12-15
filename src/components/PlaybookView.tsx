import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowLeft, ArrowRight, BookOpen, Pin, Search } from 'lucide-react';
import { api } from '../api';
import { useToast } from '../context/ToastContext';
import { openExternalUrl } from '../utils/externalLink';
import type { PlaybookArticle } from '../types';
import type { NavTab } from './AppNavigation';

interface PlaybookViewProps {
  onNavigate: (tab: NavTab) => void;
}

const PRESET_CATEGORIES = [
  'Workflow',
  'Job Alerts',
  'Job Search',
  'Updates',
];

function renderInlineMarkdown(
  text: string,
  onOpenLink: (url: string) => void
): React.ReactNode[] {
  const parts = text.split(/(\[[^\]]+\]\(https:\/\/[^)]+\)|\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    const linkMatch = part.match(/^\[([^\]]+)\]\((https:\/\/[^)]+)\)$/);
    if (linkMatch) {
      const [, label, url] = linkMatch;
      return (
        <button
          key={idx}
          type="button"
          onClick={() => onOpenLink(url)}
          className="font-semibold text-[#234aff] dark:text-blue-400 hover:underline cursor-pointer"
        >
          {label}
        </button>
      );
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-stone-900 dark:text-slate-100">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={idx}
          className="px-1.5 py-0.5 rounded bg-[#f1efe9] dark:bg-slate-800 text-[#234aff] dark:text-blue-300 font-mono-tabular text-[12px]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function MarkdownContent({
  content,
  onOpenLink,
}: {
  content: string;
  onOpenLink: (url: string) => void;
}) {
  const blocks = useMemo(() => {
    const lines = content.replace(/\r\n/g, '\n').split('\n');
    const nodes: React.ReactNode[] = [];
    let listItems: { ordered: boolean; text: string }[] = [];
    let paragraphLines: string[] = [];

    const flushParagraph = (keyPrefix: number) => {
      if (paragraphLines.length === 0) return;
      nodes.push(
        <p key={`p-${keyPrefix}`} className="text-[14px] leading-relaxed text-stone-700 dark:text-slate-300">
          {renderInlineMarkdown(paragraphLines.join(' '), onOpenLink)}
        </p>
      );
      paragraphLines = [];
    };

    const flushList = (keyPrefix: number) => {
      if (listItems.length === 0) return;
      const isOrdered = listItems[0].ordered;
      const Tag = isOrdered ? 'ol' : 'ul';
      nodes.push(
        <Tag
          key={`list-${keyPrefix}`}
          className={`space-y-1.5 pl-5 text-[14px] leading-relaxed text-stone-700 dark:text-slate-300 ${
            isOrdered ? 'list-decimal' : 'list-disc'
          }`}
        >
          {listItems.map((item, idx) => (
            <li key={idx}>{renderInlineMarkdown(item.text, onOpenLink)}</li>
          ))}
        </Tag>
      );
      listItems = [];
    };

    lines.forEach((rawLine, index) => {
      const line = rawLine.trim();
      if (!line) {
        flushParagraph(index);
        flushList(index);
        return;
      }
      if (line.startsWith('### ')) {
        flushParagraph(index);
        flushList(index);
        nodes.push(
          <h3
            key={`h3-${index}`}
            className="text-sm font-semibold text-stone-900 dark:text-slate-100 pt-2"
          >
            {line.slice(4)}
          </h3>
        );
        return;
      }
      if (line.startsWith('## ')) {
        flushParagraph(index);
        flushList(index);
        nodes.push(
          <h2
            key={`h2-${index}`}
            className="text-base font-bold text-stone-900 dark:text-slate-100 pt-3 border-t border-[#e5e3dc] dark:border-slate-800/80 first:border-t-0 first:pt-0"
          >
            {line.slice(3)}
          </h2>
        );
        return;
      }
      const orderedMatch = line.match(/^\d+\.\s+(.*)$/);
      if (orderedMatch) {
        flushParagraph(index);
        if (listItems.length > 0 && !listItems[0].ordered) flushList(index);
        listItems.push({ ordered: true, text: orderedMatch[1] });
        return;
      }
      if (line.startsWith('- ') || line.startsWith('* ')) {
        flushParagraph(index);
        if (listItems.length > 0 && listItems[0].ordered) flushList(index);
        listItems.push({ ordered: false, text: line.slice(2) });
        return;
      }
      flushList(index);
      paragraphLines.push(line);
    });

    flushParagraph(lines.length + 1);
    flushList(lines.length + 2);
    return nodes;
  }, [content, onOpenLink]);

  return <div className="space-y-3">{blocks}</div>;
}

export const PlaybookView: React.FC<PlaybookViewProps> = ({ onNavigate }) => {
  const { addToast } = useToast();
  const [articles, setArticles] = useState<PlaybookArticle[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('All');
  const [activeSlug, setActiveSlug] = useState<string | null>(null);

  const loadArticles = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listPlaybookArticles();
      setArticles(res.articles);
    } catch (err) {
      addToast('error', err instanceof Error ? err.message : 'Failed to load Playbook');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    void loadArticles();
  }, [loadArticles]);

  const categories = useMemo(() => {
    const seen = new Set<string>(PRESET_CATEGORIES);
    articles.forEach((a) => {
      if (a.category?.trim()) seen.add(a.category.trim());
    });
    return ['All', ...Array.from(seen).filter((cat) => articles.some((a) => a.category === cat))];
  }, [articles]);

  const filteredArticles = useMemo(() => {
    const q = search.trim().toLowerCase();
    return articles.filter((a) => {
      if (selectedCategory !== 'All' && a.category !== selectedCategory) return false;
      if (!q) return true;
      return (
        a.title.toLowerCase().includes(q) ||
        a.subtitle.toLowerCase().includes(q) ||
        a.content.toLowerCase().includes(q) ||
        a.category.toLowerCase().includes(q)
      );
    });
  }, [articles, search, selectedCategory]);

  const activeArticle = useMemo(
    () => articles.find((a) => a.slug === activeSlug) || null,
    [articles, activeSlug]
  );

  if (activeArticle) {
    const currentIdx = filteredArticles.findIndex((a) => a.slug === activeArticle.slug);
    const prevArticle = currentIdx > 0 ? filteredArticles[currentIdx - 1] : null;
    const nextArticle =
      currentIdx >= 0 && currentIdx < filteredArticles.length - 1
        ? filteredArticles[currentIdx + 1]
        : null;

    return (
      <div className="max-w-3xl mx-auto space-y-5">
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => setActiveSlug(null)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-stone-600 dark:text-slate-300 hover:text-stone-900 dark:hover:text-white cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" />
            All Playbook Guides
          </button>
        </div>

        <article className="studio-card p-7 rounded-2xl space-y-6">
          <header className="space-y-3 border-b border-[#e5e3dc] dark:border-slate-800/80 pb-5">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="px-2.5 py-0.5 rounded-full font-semibold bg-[#234aff]/10 dark:bg-blue-950/50 text-[#234aff] dark:text-blue-300">
                {activeArticle.category}
              </span>
              {activeArticle.is_pinned && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-semibold bg-amber-500/10 text-amber-700 dark:text-amber-300">
                  <Pin className="w-3 h-3" />
                  Featured
                </span>
              )}
              <span className="font-mono-tabular text-stone-500 dark:text-slate-400">
                {activeArticle.read_minutes} min read
              </span>
            </div>

            <h1 className="text-xl font-bold text-stone-900 dark:text-slate-100 leading-snug">
              {activeArticle.title}
            </h1>
            {activeArticle.subtitle && (
              <p className="text-sm text-stone-600 dark:text-slate-400 leading-relaxed">
                {activeArticle.subtitle}
              </p>
            )}

            {activeArticle.action_tab && (
              <div className="pt-1">
                <button
                  type="button"
                  onClick={() => onNavigate(activeArticle.action_tab as NavTab)}
                  className="btn-cobalt inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-white rounded-lg shadow-xs cursor-pointer"
                >
                  {activeArticle.action_label || `Open ${activeArticle.action_tab}`}
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </header>

          <MarkdownContent
            content={activeArticle.content}
            onOpenLink={(url) => void openExternalUrl(url, { showToast: addToast })}
          />
        </article>

        {(prevArticle || nextArticle) && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {prevArticle ? (
              <button
                type="button"
                onClick={() => setActiveSlug(prevArticle.slug)}
                className="studio-card p-4 rounded-xl text-left hover:border-[#234aff]/50 transition-colors cursor-pointer"
              >
                <div className="text-[11px] font-semibold text-stone-400 dark:text-slate-500">
                  Previous
                </div>
                <div className="text-xs font-semibold text-stone-900 dark:text-slate-100 mt-1 line-clamp-1">
                  {prevArticle.title}
                </div>
              </button>
            ) : (
              <div />
            )}
            {nextArticle && (
              <button
                type="button"
                onClick={() => setActiveSlug(nextArticle.slug)}
                className="studio-card p-4 rounded-xl text-right hover:border-[#234aff]/50 transition-colors cursor-pointer"
              >
                <div className="text-[11px] font-semibold text-stone-400 dark:text-slate-500">
                  Next
                </div>
                <div className="text-xs font-semibold text-stone-900 dark:text-slate-100 mt-1 line-clamp-1">
                  {nextArticle.title}
                </div>
              </button>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div>
        <h1 className="text-lg font-bold text-stone-900 dark:text-slate-100 flex items-center gap-2">
          <BookOpen className="w-5 h-5 text-[#234aff]" />
          JobHQ Playbook
        </h1>
        <p className="text-xs text-stone-500 dark:text-slate-400 mt-0.5">
          Official guides for calibrating your profile, tuning LinkedIn email alerts, and running TheirStack discovery efficiently.
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {categories.map((cat) => {
            const active = selectedCategory === cat;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setSelectedCategory(cat)}
                className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors cursor-pointer ${
                  active
                    ? 'bg-[#234aff] text-white'
                    : 'bg-white dark:bg-slate-900 border border-[#e5e3dc] dark:border-slate-800 text-stone-600 dark:text-slate-300 hover:bg-[#eeece6]/60 dark:hover:bg-slate-800'
                }`}
              >
                {cat}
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
            placeholder="Search Playbook..."
            className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-[#e5e3dc] dark:border-slate-800 bg-white dark:bg-slate-900 text-stone-900 dark:text-slate-100"
          />
        </div>
      </div>

      {loading ? (
        <div className="studio-card p-8 rounded-2xl text-center text-xs text-stone-500 dark:text-slate-400">
          Loading Playbook guides...
        </div>
      ) : filteredArticles.length === 0 ? (
        <div className="studio-card p-8 rounded-2xl text-center space-y-2">
          <p className="text-sm font-semibold text-stone-800 dark:text-slate-200">
            No matching Playbook guides found
          </p>
          <p className="text-xs text-stone-500 dark:text-slate-400">
            Try clearing your search filter or switching categories.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredArticles.map((article) => (
            <article
              key={article.slug}
              className="studio-card p-5 rounded-2xl flex flex-col justify-between gap-4 hover:border-[#234aff]/50 transition-colors"
            >
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded-full font-semibold bg-[#234aff]/10 dark:bg-blue-950/50 text-[#234aff] dark:text-blue-300">
                      {article.category}
                    </span>
                    {article.is_pinned && (
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-amber-600 dark:text-amber-400">
                        <Pin className="w-3 h-3" />
                        Featured
                      </span>
                    )}
                  </div>
                  <span className="font-mono-tabular text-[11px] text-stone-400 dark:text-slate-500">
                    {article.read_minutes} min read
                  </span>
                </div>

                <button
                  type="button"
                  onClick={() => setActiveSlug(article.slug)}
                  className="text-left block w-full cursor-pointer group"
                >
                  <h2 className="text-sm font-bold text-stone-900 dark:text-slate-100 group-hover:text-[#234aff] dark:group-hover:text-blue-400 transition-colors">
                    {article.title}
                  </h2>
                  {article.subtitle && (
                    <p className="text-xs text-stone-600 dark:text-slate-400 mt-1 line-clamp-2 leading-relaxed">
                      {article.subtitle}
                    </p>
                  )}
                </button>
              </div>

              <div className="flex items-center justify-between gap-2 pt-3 border-t border-[#e5e3dc] dark:border-slate-800/80">
                <button
                  type="button"
                  onClick={() => setActiveSlug(article.slug)}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#234aff] dark:text-blue-400 hover:underline cursor-pointer"
                >
                  Read Guide
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
                {article.action_tab && (
                  <button
                    type="button"
                    onClick={() => onNavigate(article.action_tab as NavTab)}
                    className="text-[11px] font-medium text-stone-500 dark:text-slate-400 hover:text-stone-800 dark:hover:text-slate-200 cursor-pointer"
                  >
                    {article.action_label || `Open ${article.action_tab}`}
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
};
