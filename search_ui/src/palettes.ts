import type { CSSProperties } from 'react';
import { isLightTheme } from './modes';
import type { PaletteId, Policy, ThemeId } from './types';

export const PALETTE_SWATCH: Record<PaletteId, string> = {
  default: 'var(--aura-calm)',
  ocean: '#0284c7',
  emerald: '#059669',
  amber: '#d97706',
  violet: '#7c3aed',
  rose: '#e11d48',
  mono: '#52525b',
};

const FULL_PALETTES: Record<
  Exclude<PaletteId, 'default'>,
  { light: Record<string, string>; dark: Record<string, string> }
> = {
  ocean: {
    light: {
      '--aura-bg': '#f0f7ff',
      '--aura-surface': '#ffffff',
      '--aura-surface-elev': '#e2f0fe',
      '--aura-border': '#bae6fd',
      '--aura-border-interactive': '#38bdf8',
      '--aura-text': '#0c243b',
      '--aura-muted': '#35587a',
      '--aura-subtle': '#597b9c',
      '--aura-track': '#d6e9fc',
      '--aura-calm': '#0284c7',
      '--aura-accent-soft': 'rgba(2, 132, 199, 0.12)',
    },
    dark: {
      '--aura-bg': '#091826',
      '--aura-surface': '#0f2538',
      '--aura-surface-elev': '#16344d',
      '--aura-border': '#1f496b',
      '--aura-border-interactive': '#38bdf8',
      '--aura-text': '#e8f4ff',
      '--aura-muted': '#9bc4e6',
      '--aura-subtle': '#749fc4',
      '--aura-track': '#163550',
      '--aura-calm': '#38bdf8',
      '--aura-accent-soft': 'rgba(56, 189, 248, 0.16)',
    },
  },
  emerald: {
    light: {
      '--aura-bg': '#effaf4',
      '--aura-surface': '#ffffff',
      '--aura-surface-elev': '#dcf5e7',
      '--aura-border': '#a7f3d0',
      '--aura-border-interactive': '#34d399',
      '--aura-text': '#062c1f',
      '--aura-muted': '#245c47',
      '--aura-subtle': '#487d68',
      '--aura-track': '#d1f2e0',
      '--aura-calm': '#059669',
      '--aura-accent-soft': 'rgba(5, 150, 105, 0.12)',
    },
    dark: {
      '--aura-bg': '#071a14',
      '--aura-surface': '#0d2920',
      '--aura-surface-elev': '#14382c',
      '--aura-border': '#1c4d3c',
      '--aura-border-interactive': '#34d399',
      '--aura-text': '#e7f9f1',
      '--aura-muted': '#96d6bc',
      '--aura-subtle': '#6eb398',
      '--aura-track': '#133a2d',
      '--aura-calm': '#34d399',
      '--aura-accent-soft': 'rgba(52, 211, 153, 0.16)',
    },
  },
  amber: {
    light: {
      '--aura-bg': '#fff9ed',
      '--aura-surface': '#ffffff',
      '--aura-surface-elev': '#fef0d1',
      '--aura-border': '#fcd34d',
      '--aura-border-interactive': '#f59e0b',
      '--aura-text': '#332005',
      '--aura-muted': '#6b4914',
      '--aura-subtle': '#8c6a32',
      '--aura-track': '#fae6bc',
      '--aura-calm': '#b45309',
      '--aura-accent-soft': 'rgba(217, 119, 6, 0.13)',
    },
    dark: {
      '--aura-bg': '#1b1307',
      '--aura-surface': '#291d0b',
      '--aura-surface-elev': '#382810',
      '--aura-border': '#5c4116',
      '--aura-border-interactive': '#f59e0b',
      '--aura-text': '#fef6e7',
      '--aura-muted': '#e5c48c',
      '--aura-subtle': '#bfa069',
      '--aura-track': '#3b2b11',
      '--aura-calm': '#fbbf24',
      '--aura-accent-soft': 'rgba(251, 191, 36, 0.16)',
    },
  },
  violet: {
    light: {
      '--aura-bg': '#f6f3ff',
      '--aura-surface': '#ffffff',
      '--aura-surface-elev': '#ebe4ff',
      '--aura-border': '#ddd6fe',
      '--aura-border-interactive': '#a78bfa',
      '--aura-text': '#1f123d',
      '--aura-muted': '#4c387a',
      '--aura-subtle': '#6f5c9c',
      '--aura-track': '#e2d9fc',
      '--aura-calm': '#6d28d9',
      '--aura-accent-soft': 'rgba(109, 40, 217, 0.11)',
    },
    dark: {
      '--aura-bg': '#130d24',
      '--aura-surface': '#1e1538',
      '--aura-surface-elev': '#2a1f4d',
      '--aura-border': '#3d2e6b',
      '--aura-border-interactive': '#a78bfa',
      '--aura-text': '#f3efff',
      '--aura-muted': '#c0b2e8',
      '--aura-subtle': '#9989c7',
      '--aura-track': '#291f4a',
      '--aura-calm': '#a78bfa',
      '--aura-accent-soft': 'rgba(167, 139, 250, 0.17)',
    },
  },
  rose: {
    light: {
      '--aura-bg': '#fff3f6',
      '--aura-surface': '#ffffff',
      '--aura-surface-elev': '#ffe1e8',
      '--aura-border': '#fecdd3',
      '--aura-border-interactive': '#fb7185',
      '--aura-text': '#380b18',
      '--aura-muted': '#753044',
      '--aura-subtle': '#965467',
      '--aura-track': '#fbd6df',
      '--aura-calm': '#be123c',
      '--aura-accent-soft': 'rgba(225, 29, 72, 0.11)',
    },
    dark: {
      '--aura-bg': '#1f0b12',
      '--aura-surface': '#2e111b',
      '--aura-surface-elev': '#3f1826',
      '--aura-border': '#5e2337',
      '--aura-border-interactive': '#fb7185',
      '--aura-text': '#ffeef2',
      '--aura-muted': '#e5a8b8',
      '--aura-subtle': '#bf8091',
      '--aura-track': '#3d1725',
      '--aura-calm': '#fb7185',
      '--aura-accent-soft': 'rgba(251, 113, 133, 0.16)',
    },
  },
  mono: {
    light: {
      '--aura-bg': '#f5f5f5',
      '--aura-surface': '#ffffff',
      '--aura-surface-elev': '#e8e8e8',
      '--aura-border': '#d4d4d8',
      '--aura-border-interactive': '#71717a',
      '--aura-text': '#141417',
      '--aura-muted': '#52525b',
      '--aura-subtle': '#71717a',
      '--aura-track': '#e4e4e7',
      '--aura-calm': '#18181b',
      '--aura-accent-soft': 'rgba(24, 24, 27, 0.08)',
    },
    dark: {
      '--aura-bg': '#0e0e10',
      '--aura-surface': '#18181b',
      '--aura-surface-elev': '#242429',
      '--aura-border': '#38383f',
      '--aura-border-interactive': '#a1a1aa',
      '--aura-text': '#f4f4f5',
      '--aura-muted': '#a1a1aa',
      '--aura-subtle': '#71717a',
      '--aura-track': '#27272a',
      '--aura-calm': '#e4e4e7',
      '--aura-accent-soft': 'rgba(228, 228, 231, 0.12)',
    },
  },
};

export function getLayoutTokenStyle(
  tokens: Policy['tokens'] | undefined,
  theme: ThemeId,
): CSSProperties {
  const t: Policy['tokens'] = tokens ?? {
    targetScale: 1,
    typographyScale: 1,
    lineHeight: 1.55,
    accent: 'calm',
  };
  const light = isLightTheme(theme);
  const style: Record<string, string> = {
    '--aura-target-scale': String(t.targetScale),
    '--aura-type-scale': String(t.typographyScale),
    '--aura-line-height': String(t.lineHeight),
  };
  if (t.palette && t.palette !== 'default' && FULL_PALETTES[t.palette]) {
    Object.assign(style, light ? FULL_PALETTES[t.palette].light : FULL_PALETTES[t.palette].dark);
  }
  if (t.cardStyle === 'minimal') {
    style['--aura-surface'] = 'transparent';
    style['--aura-surface-elev'] = light ? 'rgba(0, 0, 0, 0.025)' : 'rgba(255, 255, 255, 0.035)';
  } else if (t.cardStyle === 'bordered') {
    style['--aura-border'] = style['--aura-border-interactive'] ?? 'var(--aura-border-interactive)';
  }
  if (t.fontFamily === 'serif') {
    style.fontFamily = "Georgia, 'Iowan Old Style', Cambria, 'Times New Roman', serif";
  } else if (t.fontFamily === 'mono') {
    style.fontFamily = 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace';
  }
  return style as CSSProperties;
}

export const PALETTE_VAR_KEYS = [
  '--aura-bg',
  '--aura-surface',
  '--aura-surface-elev',
  '--aura-border',
  '--aura-border-interactive',
  '--aura-text',
  '--aura-muted',
  '--aura-subtle',
  '--aura-track',
  '--aura-calm',
  '--aura-accent-soft',
] as const;

export function applyPagePalette(
  tokens: Policy['tokens'] | undefined,
  theme: ThemeId,
): void {
  const root = document.documentElement.style;
  for (const key of PALETTE_VAR_KEYS) {
    root.removeProperty(key);
  }
  root.fontFamily = '';
  if (!tokens) return;
  const style = getLayoutTokenStyle(tokens, theme) as Record<string, string>;
  for (const key of PALETTE_VAR_KEYS) {
    if (style[key]) {
      root.setProperty(key, style[key]);
    }
  }
  if (style.fontFamily) {
    root.fontFamily = style.fontFamily;
  }
}
