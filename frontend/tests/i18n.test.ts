import { render, type TemplateResult } from 'lit';
import { describe, expect, it, vi } from 'vitest';

import { BabyMonitorApp } from '../src/baby-monitor-app';
import { formatClock, formatDateTime, formatDuration, formatRelative, preferredLanguage, sleepDuration, translate, translationKeys } from '../src/i18n';
import { zhCN } from '../src/zh-CN';

describe('translations', () => {
  it('interpolates Spanish interface copy', () => {
    expect(translate('es', 'selectedCount', { count: 3 })).toBe('3 seleccionadas');
    expect(translate('es', 'cloudConsent', { provider: 'OpenAI' })).toContain('OpenAI');
    expect(translate('es', 'localCompatible')).toBe('Endpoint compatible con OpenAI');
    expect(translate('es', 'historyShowing', { shown: 30, total: 82 })).toBe('Mostrando 30 de 82');
    expect(translate('es', 'homeAssistantTokenHint')).toContain('Solo escritura');
    expect(translate('en', 'requiredApiKeyAgain')).toContain('Re-enter');
  });

  it('provides all Chinese entries with the same interpolation placeholders', () => {
    expect(Object.keys(zhCN).sort()).toEqual([...translationKeys].sort());
    for (const key of translationKeys) {
      const placeholders = (text: string) => [...text.matchAll(/\{[^}]+\}/g)].map((match) => match[0]).sort();
      expect(zhCN[key], key).not.toBe('');
      expect(placeholders(zhCN[key]), key).toEqual(placeholders(translate('en', key)));
    }
    expect(translate('zh-CN', 'selectedCount', { count: 3 })).toBe('已选择 3 项');
    expect(translate('zh-CN', 'cloudConsent', { provider: '本地服务' })).toContain('本地服务');
  });

  it('defaults Chinese browsers to Simplified Chinese and respects a saved choice', () => {
    vi.spyOn(navigator, 'language', 'get').mockReturnValue('zh-Hans-CN');
    expect(preferredLanguage()).toBe('zh-CN');
    localStorage.setItem('baby-monitor-language', 'es');
    expect(preferredLanguage()).toBe('es');
    localStorage.setItem('baby-monitor-language', 'en');
    expect(preferredLanguage()).toBe('en');
    localStorage.setItem('baby-monitor-language', 'zh-CN');
    expect(preferredLanguage()).toBe('zh-CN');
    localStorage.setItem('baby-monitor-language', 'invalid');
    expect(preferredLanguage()).toBe('zh-CN');
  });

  it('switches and persists the language and updates the document language', () => {
    const app = new BabyMonitorApp() as unknown as { renderLanguageToggle(): TemplateResult; language: string };
    const container = document.createElement('div');
    document.body.append(container);
    render(app.renderLanguageToggle(), container);
    (container.querySelector('[aria-label="简体中文"]') as HTMLButtonElement).click();
    expect(app.language).toBe('zh-CN');
    expect(localStorage.getItem('baby-monitor-language')).toBe('zh-CN');
    expect(document.documentElement.lang).toBe('zh-CN');
    expect(document.title).toBe('宝宝监护 适用于 Home Assistant');
    document.documentElement.lang = 'en';
    document.title = '';
  });

  it('provides Chinese error context while retaining the server detail', () => {
    const app = new BabyMonitorApp() as unknown as {
      language: string;
      errorMessage(error: unknown, fallback: 'saveError'): string;
    };
    app.language = 'zh-CN';
    expect(app.errorMessage(new Error('Network failed'), 'saveError')).toBe('无法保存更改。（详情：Network failed）');
    expect(app.errorMessage(null, 'saveError')).toBe('无法保存更改。');
    app.language = 'en';
    expect(app.errorMessage(new Error('Network failed'), 'saveError')).toBe('Network failed');
  });

  it('formats Chinese dates and sleep durations while retaining existing duration defaults', () => {
    expect(formatDuration(59)).toBe('59 min');
    expect(formatDuration(60)).toBe('1 h');
    expect(formatDuration(545)).toBe('9 h 5 min');
    expect(formatDuration(59, 'zh-CN')).toBe('59 分钟');
    expect(formatDuration(545, 'zh-CN')).toBe('9 小时 5 分钟');
    expect(sleepDuration('2026-01-01T00:00:00Z', '2026-01-01T01:05:00Z', 'zh-CN')).toBe('1 小时 5 分钟');
    expect(formatRelative('2026-01-01T00:00:00Z', 'zh-CN', new Date('2026-01-01T00:05:00Z'))).toBe('5分钟前');
    expect(formatDateTime('2026-07-15T12:00:00Z', 'zh-CN')).toMatch(/7月/);
    expect(formatClock(null, 'zh-CN')).toBe('—');
  });
});
