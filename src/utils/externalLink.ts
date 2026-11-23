import { isTauriEnvironment } from './desktopNotification.ts';

export interface ExternalLinkOptions {
  onCopied?: () => void;
  onError?: (err: Error) => void;
  showToast?: (type: 'success' | 'error' | 'info' | 'warning', title: string, options?: { message?: string }) => void;
}

/**
 * Copies the specified text to clipboard with fallback.
 */
export async function copyTextToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator?.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (err) {
    console.warn('[ExternalLink] navigator.clipboard failed:', err);
  }

  try {
    const textArea = document.createElement('textarea');
    textArea.value = text;
    textArea.style.position = 'fixed';
    textArea.style.left = '-9999px';
    textArea.style.top = '-9999px';
    document.body.appendChild(textArea);
    textArea.focus();
    textArea.select();
    const successful = document.execCommand('copy');
    document.body.removeChild(textArea);
    return successful;
  } catch (err) {
    console.warn('[ExternalLink] fallback execCommand copy failed:', err);
    return false;
  }
}

/**
 * Universal safe external URL opener.
 * - Enforces HTTPS scheme.
 * - In Tauri desktop mode: invokes the native `open_external` IPC command.
 * - In Web mode: opens in a new tab with `noopener,noreferrer`.
 * - If opening fails: copies link to clipboard and notifies user.
 */
export async function openExternalUrl(url: string, options?: ExternalLinkOptions): Promise<boolean> {
  const trimmed = url.trim();

  // Enforce HTTPS
  if (!trimmed.startsWith('https://')) {
    console.warn('[ExternalLink] Blocked non-HTTPS scheme:', trimmed);
    options?.showToast?.('warning', 'Insecure Link Blocked', {
      message: 'Only secure HTTPS links can be opened.',
    });
    return false;
  }

  // Handle Tauri Desktop environment
  if (isTauriEnvironment()) {
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      await invoke('open_external', { url: trimmed });
      return true;
    } catch (err) {
      console.warn('[ExternalLink] Desktop open_external failed, falling back to clipboard:', err);
      const copied = await copyTextToClipboard(trimmed);
      if (copied) {
        options?.onCopied?.();
        options?.showToast?.('info', 'Link copied to clipboard', {
          message: 'Unable to launch external browser. Link copied.',
        });
      } else {
        options?.onError?.(new Error('Failed to open link or copy to clipboard'));
        options?.showToast?.('error', 'Unable to open link', {
          message: 'Failed to launch browser or copy to clipboard.',
        });
      }
      return false;
    }
  }

  // Handle Standard Web environment
  try {
    const win = window.open(trimmed, '_blank', 'noopener,noreferrer');
    if (win) {
      return true;
    }
    throw new Error('Popup blocked');
  } catch (err) {
    console.warn('[ExternalLink] window.open failed, falling back to clipboard:', err);
    const copied = await copyTextToClipboard(trimmed);
    if (copied) {
      options?.onCopied?.();
      options?.showToast?.('info', 'Link copied to clipboard', {
        message: 'Popup blocked. Link copied to clipboard.',
      });
    } else {
      options?.onError?.(new Error('Popup blocked and clipboard write failed'));
      options?.showToast?.('error', 'Popup blocked', {
        message: 'Could not open new tab or copy link.',
      });
    }
    return false;
  }
}
