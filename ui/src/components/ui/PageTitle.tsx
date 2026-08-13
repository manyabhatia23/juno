import type { ReactNode } from 'react';
import { cn } from '../../lib/cn';

type HeadingTag = 'h1' | 'h2' | 'h3';

interface PageTitleProps {
  /** Semantic heading level; visual style is identical. Defaults to h1. */
  as?: HeadingTag;
  className?: string;
  children: ReactNode;
}

/**
 * The serif 36px display heading. One primitive so the display face, size, and
 * tracking stay identical across every page and empty/error state.
 */
export function PageTitle({ as: Tag = 'h1', className, children }: PageTitleProps) {
  return (
    <Tag
      className={cn(
        'font-display text-heading leading-heading tracking-heading text-ink-black',
        className,
      )}
    >
      {children}
    </Tag>
  );
}
