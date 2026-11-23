import { describe, it } from 'node:test';
import assert from 'node:assert';
import { openExternalUrl } from './externalLink.ts';

describe('externalLink utility', () => {
  it('blocks non-https schemes and emits warning toast', async () => {
    let warningTitle = '';
    const result = await openExternalUrl('http://insecure.example.com', {
      showToast: (_type, title) => {
        warningTitle = title;
      },
    });

    assert.strictEqual(result, false);
    assert.strictEqual(warningTitle, 'Insecure Link Blocked');
  });

  it('blocks dangerous schemes like javascript: or file:', async () => {
    let warningTitle = '';
    const jsResult = await openExternalUrl('javascript:alert(1)', {
      showToast: (_type, title) => {
        warningTitle = title;
      },
    });
    assert.strictEqual(jsResult, false);
    assert.strictEqual(warningTitle, 'Insecure Link Blocked');

    const fileResult = await openExternalUrl('file:///C:/secrets.txt', {
      showToast: (_type, title) => {
        warningTitle = title;
      },
    });
    assert.strictEqual(fileResult, false);
    assert.strictEqual(warningTitle, 'Insecure Link Blocked');
  });
});
